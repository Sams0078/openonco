"""Export calibrated BloodMNIST model to single-file ONNX + SHA-256 verified registry manifest."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

import onnx
import torch
from jsonschema import Draft202012Validator

from bloodmnist import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_REGISTRY_DIR,
    REPO_ROOT,
    SCHEMA_PATH,
)
from bloodmnist.dataset import sha256_file
from bloodmnist.model import BloodMnistClassifier, SupportedArch

ManifestStatus = Literal["experimental", "candidate", "active", "deprecated"]

BLOODMNIST_LIMITATIONS: tuple[str, ...] = (
    (
        "Research-only benchmark classifier trained on MedMNIST BloodMNIST (8 normal peripheral "
        "blood cell classes); NOT a cancer-vs-healthy or leukemia/lymphoma/myeloma model."
    ),
    (
        "Single-institution microscopy cohort (Hospital Clinic of Barcelona, Acevedo et al. 2020); "
        "performance degrades under external stain protocols, illuminations, and magnifications."
    ),
    (
        "Operates on pre-cropped single-cell images only and cannot evaluate full peripheral "
        "blood smears, overlapping cells, or blast morphology."
    ),
)


def _relative_or_str(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def export_onnx_and_manifest(
    run_dir: Path,
    *,
    registry_dir: Path = DEFAULT_REGISTRY_DIR,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    schema_path: Path = SCHEMA_PATH,
    version: str = "0.1.0",
    status: ManifestStatus = "experimental",
    allow_synthetic_export: bool = False,
) -> tuple[Path, Path, dict[str, Any]]:
    """Export calibrated checkpoint to single-file ONNX and write a schema-validated manifest."""
    resolved_run = run_dir.resolve()
    metrics_path = resolved_run / "metrics.json"
    train_cfg_path = resolved_run / "train_config.json"
    cal_ckpt_path = resolved_run / "calibrated_checkpoint.pt"
    raw_ckpt_path = resolved_run / "best_checkpoint.pt"

    if not metrics_path.is_file():
        raise FileNotFoundError(
            f"Missing metrics.json in {resolved_run}; run `python -m bloodmnist.evaluate` first."
        )
    if not train_cfg_path.is_file():
        raise FileNotFoundError(f"Missing train_config.json in {resolved_run}.")

    ckpt_to_use = cal_ckpt_path if cal_ckpt_path.is_file() else raw_ckpt_path
    if not ckpt_to_use.is_file():
        raise FileNotFoundError(f"Missing checkpoint file in {resolved_run}.")

    metrics_data: dict[str, Any] = json.loads(metrics_path.read_text(encoding="utf-8"))
    dataset_info: dict[str, Any] = metrics_data["dataset"]

    if dataset_info.get("dataset_mode") == "synthetic_smoke" and not allow_synthetic_export:
        raise ValueError(
            "Refusing to export a synthetic smoke run to the model registry without "
            "--allow-synthetic-export."
        )
    if (
        dataset_info.get("dataset_mode") == "synthetic_smoke"
        and registry_dir.resolve() == DEFAULT_REGISTRY_DIR.resolve()
    ):
        raise ValueError(
            "Synthetic smoke runs must never be written into the repository's "
            "real models/registry/."
        )

    ckpt: dict[str, Any] = torch.load(ckpt_to_use, map_location="cpu", weights_only=True)
    arch = cast(SupportedArch, ckpt["arch"])
    img_size = int(ckpt["img_size"])
    mean_tuple = (
        float(ckpt["channel_mean"][0]),
        float(ckpt["channel_mean"][1]),
        float(ckpt["channel_mean"][2]),
    )
    std_tuple = (
        float(ckpt["channel_std"][0]),
        float(ckpt["channel_std"][1]),
        float(ckpt["channel_std"][2]),
    )
    temperature = float(ckpt.get("temperature", 1.0))

    model = BloodMnistClassifier(
        arch=arch,
        num_classes=int(ckpt["num_classes"]),
        img_size=img_size,
        pretrained=False,
        channel_mean=mean_tuple,
        channel_std=std_tuple,
        temperature=temperature,
    )
    model.load_state_dict(ckpt["state_dict"])
    model.cpu().eval()

    arch_slug = arch.replace("_", "-")
    model_key = f"vision-bloodmnist-{arch_slug}"
    model_id = f"{model_key}-v{version}"

    artifact_rel_posix = f"vision/{model_key}/v{version}/model.onnx"
    onnx_path = artifacts_dir.resolve() / artifact_rel_posix
    onnx_path.parent.mkdir(parents=True, exist_ok=True)

    dummy_input = torch.zeros((1, 3, img_size, img_size), dtype=torch.float32)
    batch_dim = torch.export.Dim("batch", min=1, max=256)
    torch.onnx.export(
        model,
        (dummy_input,),
        str(onnx_path),
        input_names=["images"],
        output_names=["calibrated_logits"],
        opset_version=18,
        dynamo=True,
        external_data=False,
        dynamic_shapes={"x": {0: batch_dim}},
    )

    onnx_model = onnx.load(str(onnx_path))
    onnx.checker.check_model(onnx_model)

    artifact_sha256 = sha256_file(onnx_path)

    tm = metrics_data["test_metrics"]
    cal = metrics_data["calibration"]
    ts = metrics_data["training_summary"]

    flat_metrics: dict[str, float | str | None] = {
        "test_accuracy": tm["accuracy"],
        "test_macro_f1": tm["macro_f1"],
        "test_weighted_f1": tm["weighted_f1"],
        "test_macro_auroc_ovr": tm["macro_auroc_ovr"],
        "val_macro_f1_best": ts["best_val_macro_f1"],
        "temperature": cal["temperature"],
        "test_ece_raw": cal["test_ece_raw"],
        "test_ece_calibrated": cal["test_ece_calibrated"],
    }

    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "model_id": model_id,
        "model_key": model_key,
        "engine": "vision",
        "version": version,
        "status": status,
        "artifact_path": artifact_rel_posix,
        "artifact_sha256": artifact_sha256,
        "framework": f"torch=={torch.__version__} (onnx=={onnx.__version__})",
        "dataset_reference": {
            "name": str(dataset_info["name"]),
            "source_url": str(dataset_info["source_url"]),
            "license": str(dataset_info["license"]),
            "license_verified": dataset_info.get("dataset_mode") == "official_medmnist",
            "split_id": str(dataset_info["split_id"]),
            "dataset_sha256": str(dataset_info["dataset_sha256"]),
        },
        "training_configuration": {
            "config_path": _relative_or_str(train_cfg_path),
            "config_sha256": str(ts["config_sha256"]),
            "seed": int(ts["seed"]),
            "git_commit_sha": str(ts["git_commit_sha"]),
        },
        "evaluation_metrics": {
            "research_only": True,
            "baseline_reference": (
                "uniform_random_8class (expected macro_f1=0.125) / iqa_baseline_v0"
            ),
            "report_path": _relative_or_str(metrics_path),
            "metrics": flat_metrics,
            "split_counts": dataset_info["split_counts"],
            "per_class_f1": {
                cls_name: cls_vals["f1"] for cls_name, cls_vals in tm["per_class"].items()
            },
        },
        "intended_use": (
            "Research-only benchmark classification of 8 normal peripheral blood cell classes "
            "on MedMNIST BloodMNIST crops; strictly prohibited for clinical diagnosis or triage."
        ),
        "limitations": list(BLOODMNIST_LIMITATIONS),
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "model_card_path": "research/bloodmnist/MODEL_CARD.md",
        "notes": (
            f"Exported single-file ONNX ({img_size}x{img_size} RGB [0,1] input -> 8 temperature-"
            f"calibrated logits, T={cal['temperature']})."
        ),
    }

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(manifest)

    manifest_path = registry_dir.resolve() / "vision" / model_key / f"v{version}.manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    return onnx_path, manifest_path, manifest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Export calibrated BloodMNIST model to ONNX and generate verified manifest."
    )
    parser.add_argument("--run-dir", type=str, required=True)
    parser.add_argument("--version", type=str, default="0.1.0")
    parser.add_argument(
        "--status",
        choices=["experimental", "candidate", "active", "deprecated"],
        default="experimental",
    )
    parser.add_argument("--registry-dir", type=str, default=str(DEFAULT_REGISTRY_DIR))
    parser.add_argument("--artifacts-dir", type=str, default=str(DEFAULT_ARTIFACTS_DIR))
    parser.add_argument("--allow-synthetic-export", action="store_true")
    ns = parser.parse_args(argv)

    onnx_path, manifest_path, manifest = export_onnx_and_manifest(
        Path(ns.run_dir),
        registry_dir=Path(ns.registry_dir),
        artifacts_dir=Path(ns.artifacts_dir),
        version=ns.version,
        status=cast(ManifestStatus, ns.status),
        allow_synthetic_export=bool(ns.allow_synthetic_export),
    )
    print(f"Exported ONNX artifact: {onnx_path} (sha256={manifest['artifact_sha256']})")
    print(f"Wrote schema-validated manifest: {manifest_path}")


if __name__ == "__main__":
    main()
