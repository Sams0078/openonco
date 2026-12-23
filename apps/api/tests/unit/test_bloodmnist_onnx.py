"""Unit tests for BloodMNIST ONNX preprocessing, calibration, and fail-closed registry loading."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from app.core.config import SCHEMA_PATH
from app.engines.vision.bloodmnist_onnx import (
    BLOODMNIST_CLASSES,
    BLOODMNIST_DEFAULT_TEMPERATURE,
    BLOODMNIST_MODEL_ID,
    calibrated_softmax,
    prepare_bloodmnist_input,
)
from app.inference.vision_onnx import BloodMnistOnnxEngine, OnnxSessionProtocol
from app.registry import ModelRegistry


@dataclass(frozen=True)
class _FakeNodeArg:
    name: str
    shape: tuple[Any, ...]


class _SyntheticOnnxSession:
    def __init__(
        self,
        logits: list[float],
        *,
        output_name: str = "calibrated_logits",
        input_shape: tuple[Any, ...] = ("batch", 3, 64, 64),
    ) -> None:
        self._logits = np.asarray([logits], dtype=np.float32)
        self._output_name = output_name
        self._input_shape = input_shape
        self.calls: int = 0
        self.last_input_shape: tuple[int, ...] | None = None

    def get_inputs(self) -> Sequence[_FakeNodeArg]:
        return (_FakeNodeArg(name="images", shape=self._input_shape),)

    def get_outputs(self) -> Sequence[_FakeNodeArg]:
        return (_FakeNodeArg(name=self._output_name, shape=("batch", 8)),)

    def run(
        self,
        output_names: Sequence[str] | None,
        input_feed: Mapping[str, np.ndarray],
    ) -> Sequence[Any]:
        self.calls += 1
        arr = input_feed["images"]
        self.last_input_shape = tuple(int(x) for x in arr.shape)
        return (self._logits,)


def _rgb_image(width: int = 128, height: int = 96) -> Image.Image:
    arr = np.full((height, width, 3), 180, dtype=np.uint8)
    arr[16:48, 20:60] = np.array([65, 45, 110], dtype=np.uint8)
    return Image.fromarray(arr, mode="RGB")


def test_prepare_bloodmnist_input_shape_range_and_optional_normalization() -> None:
    img = _rgb_image(160, 120)
    batch = prepare_bloodmnist_input(img)
    assert batch.shape == (1, 3, 64, 64)
    assert batch.dtype == np.float32
    assert 0.0 <= float(batch.min()) <= float(batch.max()) <= 1.0

    norm_batch = prepare_bloodmnist_input(img, normalize_channels=True)
    assert norm_batch.shape == (1, 3, 64, 64)
    assert norm_batch.dtype == np.float32
    # Channel mean is ~0.70, so dark nuclear pixels become negative after standardization.
    assert float(norm_batch.min()) < 0.0


def test_calibrated_softmax_applies_temperature_and_matches_graph_scaled_logits() -> None:
    raw_logits = np.array([-1.2, -0.4, 0.3, 0.8, 3.4, -0.9, 1.1, -2.0], dtype=np.float64)
    temp = BLOODMNIST_DEFAULT_TEMPERATURE  # 0.96592 (< 1.0 sharpens peak slightly)

    probs_cal = calibrated_softmax(raw_logits, temperature=temp, already_temperature_scaled=False)
    probs_unscaled = calibrated_softmax(
        raw_logits, temperature=1.0, already_temperature_scaled=True
    )
    probs_predivided = calibrated_softmax(
        raw_logits / temp, temperature=temp, already_temperature_scaled=True
    )

    assert probs_cal.shape == (8,)
    assert float(np.sum(probs_cal)) == pytest.approx(1.0, abs=1e-9)
    assert np.allclose(probs_cal, probs_predivided, atol=1e-12)
    # T = 0.96592 < 1.0 increases top-class probability relative to T = 1.0.
    assert float(probs_cal[4]) > float(probs_unscaled[4])

    with pytest.raises(ValueError):
        calibrated_softmax(raw_logits, temperature=0.0)
    with pytest.raises(ValueError):
        calibrated_softmax(np.zeros((7,)), temperature=temp)


def test_onnx_engine_fail_closed_on_missing_and_post_startup_tampered_artifacts(
    dirs: tuple[Path, Path],
    write_model: Any,
) -> None:
    registry_dir, artifacts_dir = dirs
    factory_calls: list[bytes] = []
    fake_session = _SyntheticOnnxSession([-1.0, -0.5, 0.1, 0.2, 4.0, -0.2, 0.5, -1.5])

    def _factory(raw: bytes) -> OnnxSessionProtocol:
        factory_calls.append(raw)
        return fake_session

    engine = BloodMnistOnnxEngine(session_factory=_factory)

    # 1. Missing artifact on disk -> fails closed (`artifact_missing`), factory never invoked.
    write_model(
        "bloodmnist-resnet18",
        "vision",
        content=b"valid-onnx-bytes-v1",
        evaluation_metrics={
            "baseline_reference": "iqa_baseline_v0",
            "metrics": {"temperature": 0.96592},
        },
    )
    artifact_file = artifacts_dir / "vision" / "bloodmnist-resnet18.bin"
    artifact_file.unlink()

    reg_missing = ModelRegistry(registry_dir, artifacts_dir, SCHEMA_PATH)
    reg_missing.reload()

    res_missing = engine.predict_single_cell(
        _rgb_image(), registry=reg_missing, iqa_quality_flag="pass"
    )
    assert res_missing.status == "model_unavailable"
    assert res_missing.unavailable_reason == "artifact_missing"
    assert res_missing.sha256_verified is False
    assert res_missing.probabilities is None
    assert factory_calls == []

    # 2. Valid artifact -> loads once, verifies SHA-256, returns 8-class calibrated prediction.
    write_model(
        "bloodmnist-resnet18",
        "vision",
        content=b"valid-onnx-bytes-v1",
        evaluation_metrics={
            "baseline_reference": "iqa_baseline_v0",
            "metrics": {"temperature": 0.96592},
        },
    )
    reg_valid = ModelRegistry(registry_dir, artifacts_dir, SCHEMA_PATH)
    reg_valid.reload()

    res_ok = engine.predict_single_cell(_rgb_image(), registry=reg_valid, iqa_quality_flag="pass")
    assert res_ok.status == "completed"
    assert res_ok.sha256_verified is True
    assert res_ok.model_id == BLOODMNIST_MODEL_ID
    assert res_ok.predicted_class == "lymphocyte"
    assert res_ok.predicted_label == "Lymphocyte"
    assert res_ok.probabilities is not None
    assert set(res_ok.probabilities.keys()) == {k for k, _ in BLOODMNIST_CLASSES}
    assert sum(res_ok.probabilities.values()) == pytest.approx(1.0, abs=1e-4)
    assert len(factory_calls) == 1
    assert fake_session.last_input_shape == (1, 3, 64, 64)

    # 3. Runtime 1-byte tamper AFTER session was cached -> fails closed & purges cached session!
    artifact_file.write_bytes(b"valid-onnx-bytes-v2")
    res_tampered = engine.predict_single_cell(
        _rgb_image(), registry=reg_valid, iqa_quality_flag="pass"
    )
    assert res_tampered.status == "model_unavailable"
    assert res_tampered.unavailable_reason == "artifact_checksum_mismatch"
    assert res_tampered.sha256_verified is False
    assert res_tampered.probabilities is None


def test_onnx_engine_abstains_when_iqa_quality_flag_is_reject(
    dirs: tuple[Path, Path],
    write_model: Any,
) -> None:
    registry_dir, artifacts_dir = dirs
    fake_session = _SyntheticOnnxSession([0.0, 0.0, 0.0, 0.0, 5.0, 0.0, 0.0, 0.0])
    write_model(
        "bloodmnist-resnet18",
        "vision",
        content=b"verified-onnx-bytes",
        evaluation_metrics={
            "baseline_reference": "iqa_baseline_v0",
            "metrics": {"temperature": 0.96592},
        },
    )
    reg = ModelRegistry(registry_dir, artifacts_dir, SCHEMA_PATH)
    reg.reload()

    engine = BloodMnistOnnxEngine(session_factory=lambda _: fake_session)
    res = engine.predict_single_cell(_rgb_image(), registry=reg, iqa_quality_flag="reject")
    assert res.status == "abstained"
    assert res.unavailable_reason == "iqa_rejected"
    assert res.sha256_verified is True
    assert res.probabilities is None
    assert fake_session.calls == 0
