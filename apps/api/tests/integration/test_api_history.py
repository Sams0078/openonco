"""Integration and live PostgreSQL tests for /api/v1/runs history endpoints."""

import io
import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, delete, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.models import AnalysisRun, CbcRecord, ImagingRecord
from app.db.session import get_db

ClientFactory = Callable[..., TestClient]
API_ROOT = Path(__file__).resolve().parents[2]
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


class _FailingHistorySession:
    """Stub session simulating database outage (no SQLite) to verify 503 error envelopes."""

    def scalar(self, *_args: object, **_kwargs: object) -> object:
        raise OperationalError("SELECT count(*)", {}, Exception("db down"))

    def execute(self, *_args: object, **_kwargs: object) -> object:
        raise OperationalError("SELECT analysis_runs", {}, Exception("db down"))

    def get(self, *_args: object, **_kwargs: object) -> object:
        raise OperationalError("SELECT analysis_runs", {}, Exception("db down"))

    def rollback(self) -> None:
        return None


def _cbc_payload(subject_ref: str = "SYNTHETIC_HISTORY_CBC") -> dict[str, Any]:
    return {
        "wbc": {"value": 12.6, "unit": "10^9/L"},
        "neutrophils": {"value": 8.9, "unit": "10^9/L"},
        "lymphocytes": {"value": 1.4, "unit": "10^9/L"},
        "hemoglobin": {"value": 11.2, "unit": "g/dL"},
        "platelets": {"value": 185.0, "unit": "10^9/L"},
        "rbc": {"value": 3.9, "unit": "10^12/L"},
        "mcv": {"value": 87.0, "unit": "fL"},
        "age_bucket": "50-59",
        "sex_bucket": "female",
        "subject_ref": subject_ref,
    }


def _synthetic_png_bytes() -> bytes:
    yy, xx = np.mgrid[0:256, 0:256]
    arr = np.full((256, 256, 3), 202, dtype=np.uint8)
    dist2 = (yy - 128) ** 2 + (xx - 128) ** 2
    arr[dist2 <= 60**2] = np.array([145, 110, 175], dtype=np.uint8)
    nuc = dist2 <= 30**2
    checker = (((xx + yy) % 2) * 48).astype(np.uint8)
    arr[nuc, 0] = 52 + checker[nuc]
    arr[nuc, 1] = 35 + checker[nuc]
    arr[nuc, 2] = 95 + checker[nuc]
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def test_history_query_validation_and_cors_delete(app: FastAPI, client: ClientFactory) -> None:
    app.dependency_overrides[get_db] = lambda: _FailingHistorySession()
    with client() as c:
        bad_engine = c.get("/api/v1/runs", params={"engine": "invalid_engine"})
        bad_limit = c.get("/api/v1/runs", params={"limit": 101})
        bad_offset = c.get("/api/v1/runs", params={"offset": -1})
        bad_uuid = c.get("/api/v1/runs/not-a-uuid")
        preflight = c.options(
            f"/api/v1/runs/{uuid.uuid4()}",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "DELETE",
            },
        )

    for resp in (bad_engine, bad_limit, bad_offset, bad_uuid):
        assert resp.status_code == 422
        body = resp.json()
        assert body["research_only"] is True
        assert body["error"]["code"] == "validation_error"

    assert preflight.status_code == 200
    assert "DELETE" in preflight.headers.get("access-control-allow-methods", "")


def test_history_db_outage_returns_503_without_leaking_sql(
    app: FastAPI, client: ClientFactory
) -> None:
    app.dependency_overrides[get_db] = lambda: _FailingHistorySession()
    unknown_id = uuid.uuid4()
    with client() as c:
        r_list = c.get("/api/v1/runs")
        r_detail = c.get(f"/api/v1/runs/{unknown_id}")
        r_del = c.delete(f"/api/v1/runs/{unknown_id}")

    for resp in (r_list, r_detail, r_del):
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "database_unavailable"
        assert "analysis_runs" not in resp.text


@pytest.fixture
def clean_pg_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    if not TEST_DB_URL:
        pytest.skip("SKIPPED — Postgres not configured (TEST_DATABASE_URL unset)")
    from alembic.config import Config
    from sqlalchemy import text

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

    engine = create_engine(TEST_DB_URL)
    with Session(engine) as db:
        db.execute(delete(AnalysisRun))
        db.commit()

    try:
        yield TEST_DB_URL
    finally:
        with Session(engine) as db:
            db.execute(delete(AnalysisRun))
            db.commit()
        engine.dispose()
        get_settings.cache_clear()
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()


@pytest.mark.postgres
def test_runs_empty_pagination_filtering_detail_and_cascade_delete(
    clean_pg_url: str, app: FastAPI, client: ClientFactory
) -> None:
    png_bytes = _synthetic_png_bytes()

    with client() as c:
        # 1. Empty list state
        empty_res = c.get("/api/v1/runs")
        assert empty_res.status_code == 200
        empty_body = empty_res.json()
        assert empty_body["research_only"] is True
        assert empty_body["runs"] == []
        assert (empty_body["total"], empty_body["limit"], empty_body["offset"]) == (0, 20, 0)

        # 2. Create 2 CBC runs + 1 Vision run via live endpoints
        r_cbc_1 = c.post("/api/v1/cbc/analyze", json=_cbc_payload("SYNTHETIC_CBC_1"))
        r_img_1 = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("cell.png", png_bytes, "image/png")},
            data={"subject_ref": "SYNTHETIC_IMG_1"},
        )
        r_cbc_2 = c.post("/api/v1/cbc/analyze", json=_cbc_payload("SYNTHETIC_CBC_2"))

        assert r_cbc_1.status_code == 200
        assert r_img_1.status_code == 200
        assert r_cbc_2.status_code == 200

        cbc_1_id = r_cbc_1.json()["run_id"]
        img_1_id = r_img_1.json()["run_id"]
        cbc_2_id = r_cbc_2.json()["run_id"]

        # 3. Unfiltered list ordered by created_at DESC + pagination
        all_res = c.get("/api/v1/runs")
        assert all_res.status_code == 200
        all_body = all_res.json()
        assert all_body["total"] == 3
        assert [item["run_id"] for item in all_body["runs"]] == [cbc_2_id, img_1_id, cbc_1_id]

        page_1 = c.get("/api/v1/runs", params={"limit": 1, "offset": 0}).json()
        page_2 = c.get("/api/v1/runs", params={"limit": 1, "offset": 1}).json()
        assert page_1["total"] == 3 and [r["run_id"] for r in page_1["runs"]] == [cbc_2_id]
        assert page_2["total"] == 3 and [r["run_id"] for r in page_2["runs"]] == [img_1_id]

        # 4. Engine filtering (hematology vs vision)
        heme_only = c.get("/api/v1/runs", params={"engine": "hematology"}).json()
        vision_only = c.get("/api/v1/runs", params={"engine": "vision"}).json()
        assert heme_only["total"] == 2
        assert [r["run_id"] for r in heme_only["runs"]] == [cbc_2_id, cbc_1_id]
        assert vision_only["total"] == 1
        assert [r["run_id"] for r in vision_only["runs"]] == [img_1_id]

        # 5. Detail endpoint joins linked cbc_records and imaging_records accurately
        cbc_detail_res = c.get(f"/api/v1/runs/{cbc_1_id}")
        assert cbc_detail_res.status_code == 200
        cbc_detail = cbc_detail_res.json()["run"]
        assert cbc_detail["engine"] == "hematology"
        assert cbc_detail["subject_ref"] == "SYNTHETIC_CBC_1"
        assert cbc_detail["cbc_record"] is not None
        assert cbc_detail["cbc_record"]["age_bucket"] == "50-59"
        assert cbc_detail["cbc_record"]["sex_bucket"] == "female"
        assert "normalized" in cbc_detail["cbc_record"]["analytes"]
        assert cbc_detail["imaging_record"] is None

        img_detail_res = c.get(f"/api/v1/runs/{img_1_id}")
        assert img_detail_res.status_code == 200
        img_detail = img_detail_res.json()["run"]
        assert img_detail["engine"] == "vision"
        assert img_detail["cbc_record"] is None
        assert img_detail["imaging_record"] is not None
        assert img_detail["imaging_record"]["image_format"] == "PNG"
        assert (
            img_detail["imaging_record"]["width_px"],
            img_detail["imaging_record"]["height_px"],
        ) == (256, 256)
        assert img_detail["imaging_record"]["iqa"]["exif_stripped"] is True

        # 6. Unknown UUID returns 404 standard error envelope
        missing_id = uuid.uuid4()
        not_found_get = c.get(f"/api/v1/runs/{missing_id}")
        assert not_found_get.status_code == 404
        assert not_found_get.json()["research_only"] is True
        assert not_found_get.json()["error"]["code"] == "run_not_found"

        # 7. DELETE removes parent run AND child record, and returns 404 on second delete
        del_cbc = c.delete(f"/api/v1/runs/{cbc_1_id}")
        assert del_cbc.status_code == 200
        assert del_cbc.json()["deleted"] is True
        assert del_cbc.json()["run_id"] == cbc_1_id

        del_cbc_again = c.delete(f"/api/v1/runs/{cbc_1_id}")
        assert del_cbc_again.status_code == 404
        assert del_cbc_again.json()["error"]["code"] == "run_not_found"

        del_img = c.delete(f"/api/v1/runs/{img_1_id}")
        assert del_img.status_code == 200

    # Verify child tables in PostgreSQL have zero orphaned rows for deleted runs
    engine = create_engine(clean_pg_url)
    try:
        with Session(engine) as db:
            assert (
                db.scalar(select(CbcRecord).where(CbcRecord.run_id == uuid.UUID(cbc_1_id))) is None
            )
            assert (
                db.scalar(select(ImagingRecord).where(ImagingRecord.run_id == uuid.UUID(img_1_id)))
                is None
            )
    finally:
        engine.dispose()
