import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_db_ping

ClientFactory = Callable[..., TestClient]


def test_health_ok(client: ClientFactory) -> None:
    with client() as c:
        r = c.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] == {"status": "ok"}
    assert body["registry"] == {"loaded_models": 0, "invalid_manifests": 0}


def test_health_503_when_db_down(app: FastAPI, client: ClientFactory) -> None:
    app.dependency_overrides[get_db_ping] = lambda: lambda: False
    with client() as c:
        r = c.get("/api/v1/health")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "database_unavailable"


def test_models_empty(client: ClientFactory) -> None:
    with client() as c:
        r = c.get("/api/v1/models")
    assert r.status_code == 200
    assert r.json()["models"] == []


def test_models_filter_and_detail(client: ClientFactory, write_model) -> None:  # type: ignore[no-untyped-def]
    heme = write_model("a", "hematology")
    write_model("b", "vision")
    with client() as c:
        assert len(c.get("/api/v1/models").json()["models"]) == 2
        only_vision = c.get("/api/v1/models", params={"engine": "vision"}).json()["models"]
        assert [m["engine"] for m in only_vision] == ["vision"]
        detail = c.get(f"/api/v1/models/{heme['model_id']}")
    assert detail.status_code == 200
    model = detail.json()["model"]
    assert model["model_id"] == heme["model_id"]
    assert model["verified"] is True
    assert "artifact_path" not in model  # server-local paths are never exposed


def test_invalid_engine_filter_is_422(client: ClientFactory) -> None:
    with client() as c:
        r = c.get("/api/v1/models", params={"engine": "oncology"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_unknown_model_404(client: ClientFactory) -> None:
    with client() as c:
        r = c.get("/api/v1/models/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "model_not_found"


# -- PostgreSQL migration round-trip (dedicated *test* database only) -------------------------
API_ROOT = Path(__file__).resolve().parents[2]
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def pg_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Skips unless TEST_DATABASE_URL points at a reachable PostgreSQL database."""
    if not TEST_DB_URL:
        pytest.skip("SKIPPED — Postgres not configured (TEST_DATABASE_URL unset)")
    from sqlalchemy import create_engine, text

    try:
        with create_engine(TEST_DB_URL, connect_args={"connect_timeout": 3}).connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        pytest.skip("SKIPPED — Postgres not reachable with TEST_DATABASE_URL")
    from app.core.config import get_settings

    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    get_settings.cache_clear()
    yield TEST_DB_URL
    get_settings.cache_clear()


@pytest.mark.postgres
def test_alembic_upgrade_downgrade_upgrade(pg_url: str) -> None:
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from alembic import command

    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    expected = {"model_registry", "analysis_runs", "cbc_records", "imaging_records", "audit_events"}

    command.upgrade(cfg, "head")
    assert expected <= set(inspect(create_engine(pg_url)).get_table_names())
    command.downgrade(cfg, "base")
    assert not expected & set(inspect(create_engine(pg_url)).get_table_names())
    command.upgrade(cfg, "head")
    assert expected <= set(inspect(create_engine(pg_url)).get_table_names())
    command.downgrade(cfg, "base")
