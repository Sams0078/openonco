"""Offline synthetic tests for BloodMNIST model, calibration, training, evaluation, and ONNX export.

Requires zero internet access: exercises synthetic tensors and temporary directories (`tmp_path`).
"""

import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
import pytest
import torch
from jsonschema import Draft202012Validator

from bloodmnist import BLOODMNIST_CLASS_NAMES, NUM_CLASSES, SCHEMA_PATH
from bloodmnist.calibration import (
    compute_ece,
    compute_nll,
    fit_temperature,
    softmax_with_temperature,
)
from bloodmnist.dataset import (
    BloodMnistSplitDataset,
    compute_class_weights,
    compute_train_channel_stats,
    load_raw_splits,
)
from bloodmnist.evaluate import evaluate_run
from bloodmnist.export import export_onnx_and_manifest
from bloodmnist.model import BloodMnistClassifier, SupportedArch
from bloodmnist.train import TrainConfig, run_training


@pytest.mark.parametrize("arch", ["resnet18", "mobilenet_v3_small"])
@pytest.mark.parametrize("img_size", [28, 64])
def test_classifier_forward_shape_and_temperature_buffer(
    arch: SupportedArch, img_size: int
) -> None:
    model = BloodMnistClassifier(
        arch=arch,
        num_classes=NUM_CLASSES,
        img_size=img_size,
        pretrained=False,
        channel_mean=(0.6, 0.5, 0.7),
        channel_std=(0.2, 0.2, 0.2),
        temperature=2.0,
    ).eval()

    batch = torch.rand((4, 3, img_size, img_size), dtype=torch.float32)
    with torch.no_grad():
        raw_logits = model.forward_unscaled(batch)
        scaled_logits = model(batch)

    assert raw_logits.shape == (4, NUM_CLASSES)
    assert scaled_logits.shape == (4, NUM_CLASSES)
    assert torch.allclose(scaled_logits, raw_logits / 2.0, atol=1e-5)


def test_train_channel_stats_and_class_weights_are_deterministic() -> None:
    splits, meta = load_raw_splits(
        splits=("train", "val"),
        data_dir=Path("."),
        img_size=32,
        download=False,
        synthetic=True,
        seed=123,
        max_samples_per_split=40,
    )
    assert meta.dataset_mode == "synthetic_smoke"
    mean_rgb, std_rgb = compute_train_channel_stats(splits["train"].images)
    assert len(mean_rgb) == 3 and all(0.0 < m < 1.0 for m in mean_rgb)
    assert len(std_rgb) == 3 and all(s > 0.0 for s in std_rgb)

    imbalanced_labels = np.array([0] * 20 + [1, 2, 3, 4, 5, 6, 7], dtype=np.int64)
    weights = compute_class_weights(imbalanced_labels, num_classes=NUM_CLASSES)
    assert weights.shape == (NUM_CLASSES,)
    assert float(weights.mean().item()) == pytest.approx(1.0, rel=1e-5)
    # Majority class 0 receives strictly smaller loss weight than minority classes.
    assert float(weights[0].item()) < float(weights[1].item())

    val_ds = BloodMnistSplitDataset(
        splits["val"].images, splits["val"].labels, img_size=32, is_train=False
    )
    x1, y1 = val_ds[0]
    x2, y2 = val_ds[0]
    assert y1 == y2
    assert x1.shape == (3, 32, 32)
    assert torch.equal(x1, x2)


def test_temperature_scaling_reduces_nll_and_ece_while_preserving_accuracy() -> None:
    rng = np.random.default_rng(7)
    n_samples = 240
    labels = rng.integers(0, NUM_CLASSES, size=n_samples)

    # Construct moderately accurate (~70%) but severely overconfident logits (scaled by 5x).
    well_scaled = rng.normal(0.0, 0.8, size=(n_samples, NUM_CLASSES))
    for i in range(n_samples):
        if rng.random() < 0.70:
            well_scaled[i, labels[i]] += 2.2
        else:
            wrong_cls = (int(labels[i]) + 1) % NUM_CLASSES
            well_scaled[i, wrong_cls] += 2.2
    overconfident_logits = well_scaled * 5.0

    val_logits, test_logits = overconfident_logits[:120], overconfident_logits[120:]
    val_labels, test_labels = labels[:120], labels[120:]

    temp = fit_temperature(val_logits, val_labels)
    assert temp > 1.5

    raw_probs = softmax_with_temperature(test_logits, temperature=1.0)
    cal_probs = softmax_with_temperature(test_logits, temperature=temp)

    # Temperature scaling > 0 never alters argmax top-1 predictions.
    assert np.array_equal(np.argmax(raw_probs, axis=1), np.argmax(cal_probs, axis=1))

    raw_nll = compute_nll(test_logits, test_labels, temperature=1.0)
    cal_nll = compute_nll(test_logits, test_labels, temperature=temp)
    raw_ece = compute_ece(raw_probs, test_labels, n_bins=15)
    cal_ece = compute_ece(cal_probs, test_labels, n_bins=15)

    assert 0.0 <= cal_ece < raw_ece <= 1.0
    assert cal_nll < raw_nll

    # Perfectly confident & 100% accurate predictions have ECE == 0.
    perfect_probs = np.eye(NUM_CLASSES, dtype=np.float64)
    perfect_labels = np.arange(NUM_CLASSES, dtype=np.int64)
    assert compute_ece(perfect_probs, perfect_labels, n_bins=10) == pytest.approx(0.0)


def test_end_to_end_synthetic_train_evaluate_and_schema_verified_onnx_export(
    tmp_path: Path,
) -> None:
    run_dir = tmp_path / "run_smoke"
    tmp_registry = tmp_path / "registry"
    tmp_artifacts = tmp_path / "artifacts"

    cfg = TrainConfig(
        arch="resnet18",
        epochs=2,
        batch_size=16,
        lr=1e-3,
        seed=42,
        img_size=28,
        fast_dev_run=True,
        synthetic=True,
        data_dir=str(tmp_path / "data"),
        output_dir=str(run_dir),
    )
    train_summary = run_training(cfg)
    assert (run_dir / "best_checkpoint.pt").is_file()
    assert (run_dir / "train_config.json").is_file()
    assert train_summary["best_epoch"] == 1

    metrics = evaluate_run(run_dir, batch_size=16, ece_bins=10)
    assert (run_dir / "metrics.json").is_file()
    assert (run_dir / "calibrated_checkpoint.pt").is_file()
    assert metrics["research_only"] is True
    assert set(metrics["dataset"]["split_counts"]) == {"train", "val", "test"}
    assert set(metrics["test_metrics"]["per_class"]) == set(BLOODMNIST_CLASS_NAMES)
    assert len(metrics["test_metrics"]["confusion_matrix"]) == NUM_CLASSES
    assert metrics["calibration"]["temperature"] > 0.0
    assert 0.0 <= metrics["calibration"]["test_ece_raw"] <= 1.0
    assert 0.0 <= metrics["calibration"]["test_ece_calibrated"] <= 1.0

    # Exporting a synthetic smoke run without `allow_synthetic_export=True` must fail closed.
    with pytest.raises(ValueError, match="allow-synthetic-export"):
        export_onnx_and_manifest(
            run_dir,
            registry_dir=tmp_registry,
            artifacts_dir=tmp_artifacts,
        )

    onnx_path, manifest_path, manifest = export_onnx_and_manifest(
        run_dir,
        registry_dir=tmp_registry,
        artifacts_dir=tmp_artifacts,
        version="0.1.0",
        status="experimental",
        allow_synthetic_export=True,
    )

    assert onnx_path.is_file()
    assert manifest_path.is_file()
    assert not Path(str(onnx_path) + ".data").exists()  # single self-contained ONNX file

    onnx_model = onnx.load(str(onnx_path))
    onnx.checker.check_model(onnx_model)

    actual_sha = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    assert manifest["artifact_sha256"] == actual_sha
    assert manifest["engine"] == "vision"
    assert manifest["evaluation_metrics"]["research_only"] is True

    # Validate against the repository's locked Draft 2020-12 manifest schema.
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(json.loads(manifest_path.read_text(encoding="utf-8")))

    # Verify compatibility with apps/api's fail-closed manifest & SHA-256 artifact verifier.
    import importlib.util

    api_manifest_py = SCHEMA_PATH.parents[1] / "apps" / "api" / "app" / "registry" / "manifest.py"
    spec = importlib.util.spec_from_file_location("api_registry_manifest", api_manifest_py)
    assert spec is not None and spec.loader is not None
    api_manifest_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api_manifest_mod)

    api_validator = api_manifest_mod.load_validator(SCHEMA_PATH)
    loaded_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert api_manifest_mod.first_schema_error(api_validator, loaded_manifest) is None
    assert api_manifest_mod.verify_artifacts(loaded_manifest, tmp_artifacts) is None

    # 1-byte tamper on the exported ONNX file must fail closed with checksum mismatch.
    raw_onnx = bytearray(onnx_path.read_bytes())
    raw_onnx[-1] ^= 0xFF
    onnx_path.write_bytes(bytes(raw_onnx))
    assert (
        api_manifest_mod.verify_artifacts(loaded_manifest, tmp_artifacts)
        == "artifact_checksum_mismatch"
    )
