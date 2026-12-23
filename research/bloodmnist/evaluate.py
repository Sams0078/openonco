"""Single-shot held-out test evaluation and validation-fitted post-hoc temperature scaling."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)

from bloodmnist import BLOODMNIST_CLASS_NAMES, BLOODMNIST_OFFICIAL_LABELS, NUM_CLASSES
from bloodmnist.calibration import (
    compute_ece,
    compute_nll,
    fit_temperature,
    softmax_with_temperature,
)
from bloodmnist.dataset import (
    BloodMnistSplitDataset,
    load_raw_splits,
    make_dataloader,
    seed_everything,
)
from bloodmnist.model import BloodMnistClassifier, SupportedArch


def _collect_logits_and_labels(
    model: BloodMnistClassifier,
    loader: torch.utils.data.DataLoader[tuple[torch.Tensor, int]],
    device: torch.device,
) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    logits_batches: list[np.ndarray] = []
    label_batches: list[np.ndarray] = []
    with torch.no_grad():
        for images, targets in loader:
            images_dev = images.to(device, non_blocking=True)
            logits = model.forward_unscaled(images_dev)
            logits_batches.append(logits.cpu().numpy())
            label_batches.append(targets.numpy())
    return np.concatenate(logits_batches, axis=0), np.concatenate(label_batches, axis=0)


def _compute_macro_auroc_ovr(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    present_classes = np.unique(y_true)
    if len(present_classes) < NUM_CLASSES:
        return None
    try:
        score = float(
            roc_auc_score(
                y_true,
                probs,
                multi_class="ovr",
                average="macro",
                labels=list(range(NUM_CLASSES)),
            )
        )
    except ValueError:
        return None
    return round(score, 6) if np.isfinite(score) else None


def evaluate_run(
    run_dir: Path,
    *,
    data_dir: Path | None = None,
    batch_size: int = 128,
    ece_bins: int = 15,
) -> dict[str, Any]:
    """Fit temperature scaling on `val`, evaluate `test` strictly once, and write `metrics.json`."""
    resolved_run = run_dir.resolve()
    config_path = resolved_run / "train_config.json"
    ckpt_path = resolved_run / "best_checkpoint.pt"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing train_config.json in {resolved_run}")
    if not ckpt_path.is_file():
        raise FileNotFoundError(f"Missing best_checkpoint.pt in {resolved_run}")

    train_cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cli_cfg = train_cfg["cli_config"]
    seed = int(cli_cfg["seed"])
    img_size = int(cli_cfg["img_size"])
    synthetic = bool(cli_cfg.get("synthetic", False))
    fast_dev_run = bool(cli_cfg.get("fast_dev_run", False))
    effective_data_dir = (data_dir or Path(cli_cfg["data_dir"])).resolve()

    seed_everything(seed, deterministic=True)

    ckpt: dict[str, Any] = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    arch = cast(SupportedArch, ckpt["arch"])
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

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = BloodMnistClassifier(
        arch=arch,
        num_classes=int(ckpt["num_classes"]),
        img_size=img_size,
        pretrained=False,
        channel_mean=mean_tuple,
        channel_std=std_tuple,
        temperature=1.0,
    )
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)
    model.eval()

    max_samples = max(int(cli_cfg["batch_size"]) * 2, 32) if fast_dev_run else None
    splits, meta = load_raw_splits(
        splits=("val", "test"),
        data_dir=effective_data_dir,
        img_size=img_size,
        download=not synthetic,
        synthetic=synthetic,
        seed=seed,
        max_samples_per_split=max_samples,
    )

    val_ds = BloodMnistSplitDataset(
        splits["val"].images, splits["val"].labels, img_size=img_size, is_train=False
    )
    test_ds = BloodMnistSplitDataset(
        splits["test"].images, splits["test"].labels, img_size=img_size, is_train=False
    )

    val_loader = make_dataloader(val_ds, batch_size=batch_size, shuffle=False, seed=seed)
    test_loader = make_dataloader(test_ds, batch_size=batch_size, shuffle=False, seed=seed)

    # 1. Fit post-hoc temperature scaling strictly on validation logits.
    val_logits, val_labels = _collect_logits_and_labels(model, val_loader, device)
    optimal_temp = fit_temperature(val_logits, val_labels)
    model.set_temperature(optimal_temp)

    val_probs_raw = softmax_with_temperature(val_logits, temperature=1.0)
    val_probs_cal = softmax_with_temperature(val_logits, temperature=optimal_temp)

    # 2. Evaluate held-out test split strictly once.
    test_logits, test_labels = _collect_logits_and_labels(model, test_loader, device)
    test_probs_raw = softmax_with_temperature(test_logits, temperature=1.0)
    test_probs_cal = softmax_with_temperature(test_logits, temperature=optimal_temp)
    test_preds = np.argmax(test_probs_cal, axis=1)

    class_indices = list(range(NUM_CLASSES))
    acc = float(accuracy_score(test_labels, test_preds))
    macro_f1 = float(
        f1_score(test_labels, test_preds, labels=class_indices, average="macro", zero_division=0)
    )
    weighted_f1 = float(
        f1_score(test_labels, test_preds, labels=class_indices, average="weighted", zero_division=0)
    )
    macro_auroc = _compute_macro_auroc_ovr(test_labels, test_probs_cal)

    prec_arr, rec_arr, f1_arr, sup_arr = precision_recall_fscore_support(
        test_labels, test_preds, labels=class_indices, average=None, zero_division=0
    )
    per_class: dict[str, dict[str, float | int | str]] = {}
    for idx, short_name in enumerate(BLOODMNIST_CLASS_NAMES):
        per_class[short_name] = {
            "class_index": idx,
            "official_label": BLOODMNIST_OFFICIAL_LABELS[idx],
            "precision": round(float(prec_arr[idx]), 6),
            "recall": round(float(rec_arr[idx]), 6),
            "f1": round(float(f1_arr[idx]), 6),
            "support": int(sup_arr[idx]),
        }

    cm = confusion_matrix(test_labels, test_preds, labels=class_indices)

    # Save calibrated checkpoint so `export.py` bakes `optimal_temp` into the ONNX graph.
    calibrated_ckpt_path = resolved_run / "calibrated_checkpoint.pt"
    torch.save(
        {
            **ckpt,
            "temperature": optimal_temp,
            "state_dict": model.cpu().state_dict(),
        },
        calibrated_ckpt_path,
    )

    metrics_payload: dict[str, Any] = {
        "research_only": True,
        "evaluated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "dataset": {
            "name": meta.dataset_name,
            "dataset_mode": meta.dataset_mode,
            "source_url": meta.source_url,
            "license": meta.license_name,
            "split_id": meta.split_id,
            "dataset_sha256": meta.dataset_sha256,
            "img_size": img_size,
            "split_counts": {
                "train": int(train_cfg["split_counts"]["train"]),
                "val": len(val_ds),
                "test": len(test_ds),
            },
        },
        "test_metrics": {
            "accuracy": round(acc, 6),
            "macro_f1": round(macro_f1, 6),
            "weighted_f1": round(weighted_f1, 6),
            "macro_auroc_ovr": macro_auroc,
            "per_class": per_class,
            "confusion_matrix_labels": list(BLOODMNIST_CLASS_NAMES),
            "confusion_matrix": cm.astype(int).tolist(),
        },
        "calibration": {
            "method": "temperature_scaling_lbfgs_val_only",
            "fitted_on_split": "val",
            "temperature": optimal_temp,
            "ece_bins": ece_bins,
            "val_nll_raw": round(compute_nll(val_logits, val_labels, 1.0), 6),
            "val_nll_calibrated": round(compute_nll(val_logits, val_labels, optimal_temp), 6),
            "val_ece_raw": round(compute_ece(val_probs_raw, val_labels, ece_bins), 6),
            "val_ece_calibrated": round(compute_ece(val_probs_cal, val_labels, ece_bins), 6),
            "test_nll_raw": round(compute_nll(test_logits, test_labels, 1.0), 6),
            "test_nll_calibrated": round(compute_nll(test_logits, test_labels, optimal_temp), 6),
            "test_ece_raw": round(compute_ece(test_probs_raw, test_labels, ece_bins), 6),
            "test_ece_calibrated": round(compute_ece(test_probs_cal, test_labels, ece_bins), 6),
        },
        "training_summary": {
            "arch": arch,
            "seed": seed,
            "best_epoch": int(ckpt["best_epoch"]),
            "best_val_macro_f1": float(ckpt["best_val_macro_f1"]),
            "config_sha256": train_cfg["config_sha256"],
            "git_commit_sha": train_cfg["git_commit_sha"],
            "cli_config": cli_cfg,
        },
    }

    metrics_path = resolved_run / "metrics.json"
    metrics_path.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    return metrics_payload


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Calibrate on val and evaluate BloodMNIST checkpoint once on held-out test."
    )
    parser.add_argument("--run-dir", type=str, required=True)
    parser.add_argument("--data-dir", type=str, default=None)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--ece-bins", type=int, default=15)
    ns = parser.parse_args(argv)

    result = evaluate_run(
        Path(ns.run_dir),
        data_dir=Path(ns.data_dir) if ns.data_dir else None,
        batch_size=ns.batch_size,
        ece_bins=ns.ece_bins,
    )
    tm = result["test_metrics"]
    cal = result["calibration"]
    print(
        f"Test accuracy={tm['accuracy']:.4f} macro_f1={tm['macro_f1']:.4f} "
        f"T={cal['temperature']:.4f} ECE(raw->cal)="
        f"{cal['test_ece_raw']:.4f}->{cal['test_ece_calibrated']:.4f}"
    )


if __name__ == "__main__":
    main()
