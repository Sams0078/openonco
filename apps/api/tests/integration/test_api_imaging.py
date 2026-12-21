"""Integration tests for POST /api/v1/imaging/analyze (validation, EXIF strip, and Postgres)."""

import io
import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.models import AnalysisRun, ImagingRecord
from app.db.session import get_db
from app.main import create_app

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
            raise OperationalError("INSERT INTO imaging_records", {}, Exception("db down"))
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def _synthetic_png_bytes(width: int = 256, height: int = 256) -> bytes:
    yy, xx = np.mgrid[0:height, 0:width]
    arr = np.full((height, width, 3), 200, dtype=np.uint8)
    dist2 = (yy - height // 2) ** 2 + (xx - width // 2) ** 2
    arr[dist2 <= 60**2] = np.array([145, 110, 175], dtype=np.uint8)
    nuc = dist2 <= 30**2
    checker = (((xx + yy) % 2) * 50).astype(np.uint8)
    arr[nuc, 0] = 50 + checker[nuc]
    arr[nuc, 1] = 35 + checker[nuc]
    arr[nuc, 2] = 95 + checker[nuc]
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def test_imaging_analyze_valid_png_returns_200_and_persists_metadata_only(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session
    png_bytes = _synthetic_png_bytes()

    with client() as c:
        response = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("synthetic_cell.png", png_bytes, "image/png")},
            data={"subject_ref": "SYNTHETIC_SMEAR_001"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["research_only"] is True
    assert body["engine"] == "vision"
    assert body["status"] == "completed"
    assert body["baseline"]["baseline_id"] == "iqa_baseline_v0"
    assert body["baseline"]["classification_active"] is False
    assert response.headers["X-Request-ID"] == body["request_id"]
    run_uuid = uuid.UUID(body["run_id"])

    meta = body["result"]["metadata"]
    assert meta["exif_stripped"] is True
    assert meta["image_format"] == "PNG"
    assert len(meta["image_sha256"]) == 64

    iqa = body["result"]["iqa"]
    assert (iqa["width_px"], iqa["height_px"]) == (256, 256)
    assert iqa["quality_flag"] == "pass"
    assert body["result"]["preprocess"]["tensor_shape_chw"] == [3, 224, 224]
    assert body["result"]["device_ready"]["selected_device"] in ("cuda", "cpu")
    assert len(body["limitations"]) >= 3

    assert session.committed is True
    assert len(session.added) == 2
    run_row, img_row = session.added
    assert isinstance(run_row, AnalysisRun)
    assert isinstance(img_row, ImagingRecord)
    assert run_row.id == run_uuid
    assert run_row.engine == "vision"
    assert img_row.run_id == run_uuid
    assert img_row.image_format == "PNG"
    assert (img_row.width_px, img_row.height_px) == (256, 256)
    assert not hasattr(img_row, "raw_bytes")


def test_imaging_analyze_disguised_png_returns_415_envelope(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session

    with client() as c:
        response = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("disguised.png", b"#!/bin/sh\necho not-an-image", "image/png")},
        )

    assert response.status_code == 415
    body = response.json()
    assert body["research_only"] is True
    assert body["error"]["code"] == "unsupported_media_type"
    assert session.committed is False


def test_imaging_analyze_oversize_upload_returns_413_envelope(dirs: tuple[Path, Path]) -> None:
    registry, artifacts = dirs
    small_limit_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        model_registry_dir=registry,
        model_artifacts_dir=artifacts,
        max_image_upload_mb=1,
    )
    custom_app = create_app(small_limit_settings)
    session = _RecordingSession()
    custom_app.dependency_overrides[get_db] = lambda: session

    oversize_payload = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (1024 * 1024 + 32))
    with TestClient(custom_app, raise_server_exceptions=False) as c:
        response = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("oversize.png", oversize_payload, "image/png")},
        )

    assert response.status_code == 413
    body = response.json()
    assert body["research_only"] is True
    assert body["error"]["code"] == "payload_too_large"
    assert session.committed is False


def test_imaging_analyze_corrupt_image_returns_400_envelope(
    app: FastAPI, client: ClientFactory
) -> None:
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session

    with client() as c:
        response = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("broken.png", b"\x89PNG\r\n\x1a\ncorrupted-chunk", "image/png")},
        )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "corrupted_image"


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
def test_imaging_analyze_persists_to_postgres(
    migrated_pg_url: str, app: FastAPI, client: ClientFactory
) -> None:
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    png_bytes = _synthetic_png_bytes()
    with client() as c:
        response = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("pg_test.png", png_bytes, "image/png")},
            data={"subject_ref": "SYNTHETIC_PG_SMEAR"},
        )
    assert response.status_code == 200
    run_uuid = uuid.UUID(response.json()["run_id"])

    engine = create_engine(migrated_pg_url)
    try:
        with Session(engine) as db:
            saved_run = db.get(AnalysisRun, run_uuid)
            saved_img = db.scalar(select(ImagingRecord).where(ImagingRecord.run_id == run_uuid))
            assert saved_run is not None
            assert saved_run.engine == "vision"
            assert saved_run.research_only is True
            assert saved_run.summary is not None
            assert saved_run.summary["baseline_id"] == "iqa_baseline_v0"
            assert saved_img is not None
            assert saved_img.image_format == "PNG"
            assert (saved_img.width_px, saved_img.height_px) == (256, 256)
            assert saved_img.iqa is not None
            assert saved_img.iqa["exif_stripped"] is True
            db.delete(saved_run)
            db.commit()
    finally:
        engine.dispose()
