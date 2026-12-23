"""Integration tests for POST /api/v1/imaging/analyze (validation, EXIF strip, and Postgres)."""

import io
import json
import os
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.models import AnalysisRun, ImagingRecord
from app.db.session import get_db
from app.engines.vision.bloodmnist_onnx import calibrated_softmax
from app.inference.vision_onnx import BloodMnistOnnxEngine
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


@dataclass(frozen=True)
class _MockNodeArg:
    name: str
    shape: tuple[Any, ...]


class _MockRawLogitsOnnxSession:
    """Synthetic ONNX session returning unscaled raw `logits` to test T=0.96592 calibration."""

    def __init__(self, raw_logits: list[float]) -> None:
        self._raw_logits = np.asarray([raw_logits], dtype=np.float32)

    def get_inputs(self) -> Sequence[_MockNodeArg]:
        return (_MockNodeArg(name="images", shape=("batch", 3, 64, 64)),)

    def get_outputs(self) -> Sequence[_MockNodeArg]:
        return (_MockNodeArg(name="logits", shape=("batch", 8)),)

    def run(
        self,
        output_names: Sequence[str] | None,
        input_feed: Mapping[str, np.ndarray],
    ) -> Sequence[Any]:
        assert input_feed["images"].shape == (1, 3, 64, 64)
        return (self._raw_logits,)


def test_imaging_analyze_with_bloodmnist_onnx_returns_calibrated_probs_and_zero_raw_bytes(
    app: FastAPI,
    client: ClientFactory,
    write_model: Any,
) -> None:
    raw_logits = [-1.5, -0.8, 0.2, 0.6, 3.2, -0.4, 1.0, -2.1]
    manifest = write_model(
        "bloodmnist-resnet18",
        "vision",
        content=b"synthetic-verified-onnx-binary",
        evaluation_metrics={
            "research_only": True,
            "baseline_reference": "iqa_baseline_v0",
            "metrics": {"temperature": 0.96592},
        },
        limitations=[
            "Research-only benchmark classifier trained on MedMNIST BloodMNIST (8 normal classes).",
            "Single-cell crops only; out-of-distribution on full peripheral blood smears.",
        ],
    )
    app.state.bloodmnist_engine = BloodMnistOnnxEngine(
        session_factory=lambda _: _MockRawLogitsOnnxSession(raw_logits)
    )
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session
    png_bytes = _synthetic_png_bytes()

    with client() as c:
        response = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("single_cell.png", png_bytes, "image/png")},
            data={"subject_ref": "SYNTHETIC_CELL_007", "run_bloodmnist": "true"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["research_only"] is True
    assert body["baseline"]["classification_active"] is True

    cls = body["result"]["classification"]
    assert cls is not None
    assert cls["status"] == "completed"
    assert cls["research_only"] is True
    assert cls["model_id"] == "vision-bloodmnist-resnet18-v0.1.0"
    assert cls["model_key"] == "vision-bloodmnist-resnet18"
    assert cls["model_version"] == "0.1.0"
    assert cls["sha256_verified"] is True
    assert cls["artifact_sha256"] == manifest["artifact_sha256"]
    assert cls["execution_provider"] == "CPUExecutionProvider"
    assert cls["input_resolution_px"] == [64, 64]
    assert cls["temperature"] == pytest.approx(0.96592)
    assert cls["predicted_class"] == "lymphocyte"
    assert cls["predicted_label"] == "Lymphocyte"
    assert "Single-cell patch" in cls["ood_warning"]

    expected_probs = calibrated_softmax(
        np.asarray(raw_logits, dtype=np.float64),
        temperature=0.96592,
        already_temperature_scaled=False,
    )
    assert len(cls["classes"]) == 8
    assert sum(cls["probabilities"].values()) == pytest.approx(1.0, abs=1e-4)
    assert cls["top_probability"] == pytest.approx(float(expected_probs[4]), abs=1e-5)

    # Verify zero raw image bytes in persisted SQLAlchemy rows.
    assert session.committed is True
    run_row, img_row = session.added
    assert isinstance(run_row, AnalysisRun)
    assert isinstance(img_row, ImagingRecord)
    assert not hasattr(img_row, "raw_bytes")
    assert run_row.summary is not None
    assert run_row.summary["classification"]["predicted_class"] == "lymphocyte"
    assert img_row.iqa is not None
    assert img_row.iqa["classification"]["model_id"] == "vision-bloodmnist-resnet18-v0.1.0"
    serialized = json.dumps({"summary": run_row.summary, "iqa": img_row.iqa})
    assert "PNG" in serialized  # format string metadata only
    assert png_bytes[:16].decode("latin1") not in serialized


def test_imaging_analyze_with_bloodmnist_falls_back_cleanly_when_missing_or_tampered(
    app: FastAPI,
    client: ClientFactory,
    dirs: tuple[Path, Path],
    write_model: Any,
) -> None:
    _, artifacts = dirs
    session = _RecordingSession()
    app.dependency_overrides[get_db] = lambda: session
    png_bytes = _synthetic_png_bytes()

    # 1. Fresh clone / CI state: manifest exists, local .onnx binary missing -> model_unavailable.
    write_model("bloodmnist-resnet18", "vision", content=b"onnx-weights")
    (artifacts / "vision" / "bloodmnist-resnet18.bin").unlink()

    with client() as c:
        missing_resp = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("cell.png", png_bytes, "image/png")},
            data={"run_bloodmnist": "true"},
        )
    assert missing_resp.status_code == 200
    missing_body = missing_resp.json()
    assert missing_body["baseline"]["classification_active"] is False
    assert missing_body["result"]["classification"]["status"] == "model_unavailable"
    assert missing_body["result"]["classification"]["unavailable_reason"] == "artifact_missing"
    assert missing_body["result"]["classification"]["sha256_verified"] is False
    assert missing_body["result"]["classification"]["probabilities"] is None

    # 2. Tampered .onnx binary: SHA-256 mismatch -> fail-closed model_unavailable.
    write_model("bloodmnist-resnet18", "vision", content=b"onnx-weights-original")
    (artifacts / "vision" / "bloodmnist-resnet18.bin").write_bytes(b"onnx-weights-TAMPERED")

    with client() as c:
        tamper_resp = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("cell.png", png_bytes, "image/png")},
            data={"run_bloodmnist": "true"},
        )
    assert tamper_resp.status_code == 200
    tamper_body = tamper_resp.json()
    assert tamper_body["baseline"]["classification_active"] is False
    assert tamper_body["result"]["classification"]["status"] == "model_unavailable"
    assert (
        tamper_body["result"]["classification"]["unavailable_reason"]
        == "artifact_checksum_mismatch"
    )
    assert tamper_body["result"]["classification"]["sha256_verified"] is False


@pytest.mark.postgres
def test_imaging_bloodmnist_persists_structured_prediction_to_postgres_and_history(
    migrated_pg_url: str,
    app: FastAPI,
    client: ClientFactory,
    write_model: Any,
) -> None:
    write_model(
        "bloodmnist-resnet18",
        "vision",
        content=b"pg-verified-onnx",
        evaluation_metrics={
            "research_only": True,
            "baseline_reference": "iqa_baseline_v0",
            "metrics": {"temperature": 0.96592},
        },
    )
    app.state.bloodmnist_engine = BloodMnistOnnxEngine(
        session_factory=lambda _: _MockRawLogitsOnnxSession(
            [-1.0, 2.8, -0.5, 0.0, 0.3, -0.2, 0.4, -1.5]
        )
    )

    png_bytes = _synthetic_png_bytes()
    with client() as c:
        analyze_resp = c.post(
            "/api/v1/imaging/analyze",
            files={"file": ("pg_cell.png", png_bytes, "image/png")},
            data={"subject_ref": "SYNTHETIC_PG_ONNX", "run_bloodmnist": "true"},
        )
        assert analyze_resp.status_code == 200
        run_id = analyze_resp.json()["run_id"]

        detail_resp = c.get(f"/api/v1/runs/{run_id}")
        assert detail_resp.status_code == 200
        detail_json = detail_resp.json()["run"]
        assert detail_json["summary"]["classification"]["predicted_class"] == "eosinophil"
        assert detail_json["imaging_record"]["classification"]["status"] == "completed"
        assert detail_json["imaging_record"]["classification"]["predicted_label"] == "Eosinophil"

        del_resp = c.delete(f"/api/v1/runs/{run_id}")
        assert del_resp.status_code == 200
