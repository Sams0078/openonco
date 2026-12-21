"""Integration tests for POST /api/v1/cbc/analyze (envelope, validation, Postgres persistence)."""

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.models import AnalysisRun, CbcRecord
from app.db.session import get_db

ClientFactory = Callable[..., TestClient]
API_ROOT = Path(__file__).resolve().parents[2]
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


class _RecordingSession:
    """In-memory SQLAlchemy session stub (no SQLite) capturing persisted ORM objects."""

    def __init__(self, fail_on_commit: bool = False) -> None:
        self.added: list[object] = []
        self.flushed = False
        self.committed = False
        self.rolled_back = False
        self._fail_on_commit = fail_on_commit

    def add(self, instance: object) -> None:
        self.added.append(instance)

    def flush(self) -> None:
        self.flushed = True

    def commit(self) -> None:
        if self._fail_on_commit:
            raise OperationalError("INSERT INTO analysis_runs", {}, Exception("db down"))
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def _synthetic_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "wbc": {"value": 13.4, "unit": "10^9/L"},
        "neutrophils": {"value": 9.8, "unit": "10^9/L"},
        "lymphocytes": {"value": 1.1, "unit": "10^9/L"},
        "hemoglobin": {"value": 108.0, "unit": "g/L"},
        "platelets": {"value": 142000.0, "unit": "/µL"},
        "rbc": {"value": 3.7, "unit": "10^12/L"},
        "mcv": {"value": 88.0, "unit": "fL"},
        "age_bucket": "50-59",
        "sex_bucket": "female",
        "subject_ref": "SYNTHETIC_DEMO_001",
    }
    base.update(overrides)
    return base


def test_cbc_analyze_valid_payload_returns_envelope_and_persists_rows(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session

    with client() as c:
        response = c.post("/api/v1/cbc/analyze", json=_synthetic_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["research_only"] is True
    assert body["engine"] == "hematology"
    assert body["status"] == "completed"
    assert body["baseline"]["baseline_id"] == "rule_baseline_v0"
    assert response.headers["X-Request-ID"] == body["request_id"]
    run_uuid = uuid.UUID(body["run_id"])

    assert isinstance(body["warnings"], list) and len(body["warnings"]) >= 1
    assert isinstance(body["limitations"], list) and len(body["limitations"]) >= 3
    assert any("Unit conversion applied" in w for w in body["warnings"])

    analytes = {item["analyte"]: item for item in body["result"]["analytes"]}
    assert analytes["hemoglobin"]["value"] == pytest.approx(10.8)
    assert analytes["hemoglobin"]["canonical_unit"] == "g/dL"
    assert analytes["hemoglobin"]["flag"] == "low"
    assert analytes["platelets"]["value"] == pytest.approx(142.0)
    assert analytes["platelets"]["flag"] == "low"
    assert analytes["wbc"]["flag"] == "high"
    assert "draft — not for clinical diagnosis" in analytes["wbc"]["reference_range_note"]

    ratios = body["result"]["derived_ratios"]
    assert ratios["nlr"] == pytest.approx(9.8 / 1.1, rel=1e-3)
    assert ratios["plr"] == pytest.approx(142.0 / 1.1, rel=1e-3)
    assert ratios["wbc_to_platelet"] == pytest.approx(13.4 / 142.0, rel=1e-3)

    assert session.flushed is True
    assert session.committed is True
    assert len(session.added) == 2
    run_row, cbc_row = session.added
    assert isinstance(run_row, AnalysisRun)
    assert isinstance(cbc_row, CbcRecord)
    assert run_row.id == run_uuid
    assert run_row.engine == "hematology"
    assert run_row.research_only is True
    assert run_row.summary is not None
    assert run_row.summary["baseline_id"] == "rule_baseline_v0"
    assert cbc_row.run_id == run_uuid
    assert "normalized" in cbc_row.analytes
    assert "input_metadata" in cbc_row.analytes
    assert cbc_row.analytes["input_metadata"]["hemoglobin"]["input_unit"] == "g/L"


def test_cbc_analyze_rejects_negative_wbc_with_422_envelope(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session

    with client() as c:
        response = c.post(
            "/api/v1/cbc/analyze",
            json=_synthetic_payload(wbc={"value": -3.2, "unit": "10^9/L"}),
        )

    assert response.status_code == 422
    body = response.json()
    assert body["research_only"] is True
    assert response.headers["X-Request-ID"] == body["request_id"]
    assert body["error"]["code"] == "validation_error"
    assert any(d["loc"] == ["body", "wbc", "value"] for d in body["error"]["details"])
    assert session.committed is False
    assert session.added == []


def test_cbc_analyze_rejects_invalid_unit_and_extra_phi_fields(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session

    with client() as c:
        bad_unit = c.post(
            "/api/v1/cbc/analyze",
            json=_synthetic_payload(hemoglobin={"value": 13.5, "unit": "mmol/L"}),
        )
        extra_field = c.post(
            "/api/v1/cbc/analyze",
            json=_synthetic_payload(patient_name="Jane Doe"),
        )

    assert bad_unit.status_code == 422
    assert bad_unit.json()["error"]["code"] == "validation_error"
    assert extra_field.status_code == 422
    assert extra_field.json()["error"]["code"] == "validation_error"


def test_cbc_analyze_returns_503_on_db_error_without_leaking_details(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession(fail_on_commit=True)
    app.dependency_overrides[get_db] = lambda: session

    with client() as c:
        response = c.post("/api/v1/cbc/analyze", json=_synthetic_payload())

    assert response.status_code == 503
    assert session.rolled_back is True
    assert response.json()["error"]["code"] == "database_unavailable"
    assert "analysis_runs" not in response.text


def test_cors_allows_post_from_configured_origin(app: FastAPI, client: ClientFactory) -> None:
    app.dependency_overrides[get_db] = lambda: _RecordingSession()
    with client() as c:
        preflight = c.options(
            "/api/v1/cbc/analyze",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
    assert preflight.status_code == 200
    assert "POST" in preflight.headers.get("access-control-allow-methods", "")


@pytest.fixture
def migrated_pg_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    if not TEST_DB_URL:
        pytest.skip("SKIPPED — Postgres not configured (TEST_DATABASE_URL unset)")
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    from alembic import command
    from app.core.config import get_settings
    from app.db.session import get_engine, get_sessionmaker

    try:
        with create_engine(TEST_DB_URL, connect_args={"connect_timeout": 3}).connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        pytest.skip("SKIPPED — Postgres not reachable with TEST_DATABASE_URL")

    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()

    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    command.upgrade(cfg, "head")
    yield TEST_DB_URL
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.mark.postgres
def test_cbc_analyze_persists_to_postgres(
    migrated_pg_url: str, app: FastAPI, client: ClientFactory
) -> None:
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    with client() as c:
        response = c.post("/api/v1/cbc/analyze", json=_synthetic_payload())
    assert response.status_code == 200
    run_uuid = uuid.UUID(response.json()["run_id"])

    engine = create_engine(migrated_pg_url)
    try:
        with Session(engine) as db:
            saved_run = db.get(AnalysisRun, run_uuid)
            saved_cbc = db.scalar(select(CbcRecord).where(CbcRecord.run_id == run_uuid))
            assert saved_run is not None
            assert saved_run.engine == "hematology"
            assert saved_run.research_only is True
            assert saved_run.summary is not None
            assert saved_run.summary["baseline_id"] == "rule_baseline_v0"
            assert saved_cbc is not None
            assert saved_cbc.age_bucket == "50-59"
            assert saved_cbc.sex == "female"
            assert saved_cbc.analytes["normalized"]["hemoglobin"]["value"] == pytest.approx(10.8)
            db.delete(saved_run)
            db.commit()
    finally:
        engine.dispose()
