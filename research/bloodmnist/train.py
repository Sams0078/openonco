"""Reproducible BloodMNIST PyTorch trainer selecting checkpoints strictly by validation macro-F1.

Never loads or touches the held-out `test` split during training.
"""

import argparse
import hashlib
import json
import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
from sklearn.metrics import f1_score
from torch import nn

from bloodmnist import DEFAULT_DATA_DIR, NUM_CLASSES, REPO_ROOT
from bloodmnist.dataset import (
    BloodMnistSplitDataset,
    compute_class_weights,
    compute_train_channel_stats,
    load_raw_splits,
    make_dataloader,
    seed_everything,
)
from bloodmnist.model import SUPPORTED_ARCHS, BloodMnistClassifier, SupportedArch


@dataclass(frozen=True)
class TrainConfig:
    arch: SupportedArch = "resnet18"
    epochs: int = 15
    batch_size: int = 128
    lr: float = 1e-3
    weight_decay: float = 1e-4
    seed: int = 42
    img_size: int = 64
    pretrained: bool = False
    num_workers: int = 0
    fast_dev_run: bool = False
    synthetic: bool = False
    data_dir: str = str(DEFAULT_DATA_DIR)
    output_dir: str = str(REPO_ROOT / "research" / "bloodmnist" / "runs" / "default")


def detect_git_commit_sha() -> str:
    try:
        completed = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        sha = completed.stdout.strip()
        if len(sha) >= 7:
            return sha
    except Exception:
        return "0000000"
    return "0000000"


def _evaluate_split(
    model: BloodMnistClassifier,
    loader: torch.utils.data.DataLoader[tuple[torch.Tensor, int]],
    criterion: nn.Module,
    device: torch.device,
    max_batches: int | None = None,
) -> tuple[float, float, float]:
    model.eval()
    total_loss = 0.0
    total_count = 0
    all_preds: list[np.ndarray] = []
    all_targets: list[np.ndarray] = []

    with torch.no_grad():
        for batch_idx, (images, targets) in enumerate(loader):
            if max_batches is not None and batch_idx >= max_batches:
                break
            images_dev = images.to(device, non_blocking=True)
            targets_dev = targets.to(device, non_blocking=True)
            logits = model.forward_unscaled(images_dev)
            loss = criterion(logits, targets_dev)

            bs = int(targets_dev.size(0))
            total_loss += float(loss.item()) * bs
            total_count += bs
            preds = torch.argmax(logits, dim=1).cpu().numpy()
            all_preds.append(preds)
            all_targets.append(targets_dev.cpu().numpy())

    y_pred = np.concatenate(all_preds)
    y_true = np.concatenate(all_targets)
    avg_loss = total_loss / max(total_count, 1)
    acc = float(np.mean(y_pred == y_true))
    macro_f1 = float(
        f1_score(y_true, y_pred, labels=list(range(NUM_CLASSES)), average="macro", zero_division=0)
    )
    return avg_loss, acc, macro_f1


def run_training(cfg: TrainConfig) -> dict[str, Any]:
    """Execute training and save `best_checkpoint.pt`, `train_config.json`, `train_history.json`."""
    seed_everything(cfg.seed, deterministic=True)

    output_dir = Path(cfg.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = Path(cfg.data_dir).resolve()

    max_samples = max(cfg.batch_size * 2, 32) if cfg.fast_dev_run else None
    max_batches = 2 if cfg.fast_dev_run else None
    effective_epochs = 1 if cfg.fast_dev_run else cfg.epochs

    # Strictly load ONLY `train` and `val` — held-out `test` is never loaded in train.py.
    splits, meta = load_raw_splits(
        splits=("train", "val"),
        data_dir=data_dir,
        img_size=cfg.img_size,
        download=not cfg.synthetic,
        synthetic=cfg.synthetic,
        seed=cfg.seed,
        max_samples_per_split=max_samples,
    )

    train_raw = splits["train"]
    val_raw = splits["val"]

    train_mean, train_std = compute_train_channel_stats(train_raw.images)
    class_weights = compute_class_weights(train_raw.labels, num_classes=NUM_CLASSES)

    train_ds = BloodMnistSplitDataset(
        train_raw.images, train_raw.labels, img_size=cfg.img_size, is_train=True
    )
    val_ds = BloodMnistSplitDataset(
        val_raw.images, val_raw.labels, img_size=cfg.img_size, is_train=False
    )

    use_cuda = torch.cuda.is_available()
    device = torch.device("cuda" if use_cuda else "cpu")

    train_loader = make_dataloader(
        train_ds,
        batch_size=cfg.batch_size,
        shuffle=True,
        seed=cfg.seed,
        num_workers=cfg.num_workers,
        pin_memory=use_cuda,
    )
    val_loader = make_dataloader(
        val_ds,
        batch_size=cfg.batch_size,
        shuffle=False,
        seed=cfg.seed,
        num_workers=cfg.num_workers,
        pin_memory=use_cuda,
    )

    model = BloodMnistClassifier(
        arch=cfg.arch,
        num_classes=NUM_CLASSES,
        img_size=cfg.img_size,
        pretrained=cfg.pretrained,
        channel_mean=train_mean,
        channel_std=train_std,
        temperature=1.0,
    ).to(device)

    criterion = nn.CrossEntropyLoss(weight=class_weights.to(device))
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=max(effective_epochs, 1)
    )
    scaler = torch.amp.GradScaler("cuda", enabled=use_cuda)  # type: ignore[attr-defined]

    best_val_macro_f1 = -1.0
    best_epoch = 0
    history: list[dict[str, float | int]] = []
    checkpoint_path = output_dir / "best_checkpoint.pt"

    git_sha = detect_git_commit_sha()

    for epoch in range(1, effective_epochs + 1):
        t0 = time.perf_counter()
        model.train()
        running_loss = 0.0
        seen = 0

        for batch_idx, (images, targets) in enumerate(train_loader):
            if max_batches is not None and batch_idx >= max_batches:
                break
            images_dev = images.to(device, non_blocking=True)
            targets_dev = targets.to(device, non_blocking=True)

            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=use_cuda):  # type: ignore[attr-defined]
                logits = model.forward_unscaled(images_dev)
                loss = criterion(logits, targets_dev)

            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()

            bs = int(targets_dev.size(0))
            running_loss += float(loss.item()) * bs
            seen += bs

        scheduler.step()
        train_loss = running_loss / max(seen, 1)
        val_loss, val_acc, val_macro_f1 = _evaluate_split(
            model, val_loader, criterion, device, max_batches=max_batches
        )
        elapsed_s = round(time.perf_counter() - t0, 3)

        row: dict[str, float | int] = {
            "epoch": epoch,
            "train_loss": round(train_loss, 6),
            "val_loss": round(val_loss, 6),
            "val_accuracy": round(val_acc, 6),
            "val_macro_f1": round(val_macro_f1, 6),
            "elapsed_sec": elapsed_s,
        }
        history.append(row)
        print(
            f"[Epoch {epoch:02d}/{effective_epochs:02d}] "
            f"train_loss={train_loss:.4f} val_loss={val_loss:.4f} "
            f"val_acc={val_acc:.4f} val_macro_f1={val_macro_f1:.4f} ({elapsed_s:.2f}s)"
        )

        if val_macro_f1 > best_val_macro_f1:
            best_val_macro_f1 = val_macro_f1
            best_epoch = epoch
            torch.save(
                {
                    "arch": cfg.arch,
                    "num_classes": NUM_CLASSES,
                    "img_size": cfg.img_size,
                    "channel_mean": list(train_mean),
                    "channel_std": list(train_std),
                    "temperature": 1.0,
                    "best_epoch": best_epoch,
                    "best_val_macro_f1": round(best_val_macro_f1, 6),
                    "state_dict": model.state_dict(),
                },
                checkpoint_path,
            )

    config_payload: dict[str, Any] = {
        "research_only": True,
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "git_commit_sha": git_sha,
        "device": str(device),
        "amp_enabled": use_cuda,
        "cli_config": asdict(cfg),
        "effective_epochs": effective_epochs,
        "dataset": asdict(meta),
        "split_counts": {
            "train": len(train_ds),
            "val": len(val_ds),
        },
        "normalization": {
            "fitted_on_split": "train",
            "channel_mean": list(train_mean),
            "channel_std": list(train_std),
        },
        "class_weights": [round(float(w), 6) for w in class_weights.tolist()],
        "best_epoch": best_epoch,
        "best_val_macro_f1": round(best_val_macro_f1, 6),
        "checkpoint_file": checkpoint_path.name,
    }

    config_path = output_dir / "train_config.json"
    config_bytes = json.dumps(config_payload, indent=2, sort_keys=True).encode("utf-8")
    config_sha256 = hashlib.sha256(config_bytes).hexdigest()
    config_payload["config_sha256"] = config_sha256
    config_path.write_text(json.dumps(config_payload, indent=2), encoding="utf-8")

    history_path = output_dir / "train_history.json"
    history_path.write_text(json.dumps(history, indent=2), encoding="utf-8")

    return config_payload


def _parse_args(argv: list[str] | None = None) -> TrainConfig:
    parser = argparse.ArgumentParser(
        description="Train an 8-class BloodMNIST PyTorch baseline (research-only)."
    )
    parser.add_argument("--arch", choices=list(SUPPORTED_ARCHS), default="resnet18")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--img-size", type=int, default=64, choices=[28, 64, 128, 224])
    parser.add_argument("--pretrained", action="store_true")
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--data-dir", type=str, default=str(DEFAULT_DATA_DIR))
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(REPO_ROOT / "research" / "bloodmnist" / "runs" / "default"),
    )
    parser.add_argument(
        "--fast-dev-run",
        action="store_true",
        help="Run 1 quick epoch over 2 mini-batches to verify end-to-end execution.",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Use deterministic offline synthetic tensors instead of downloading MedMNIST.",
    )
    ns = parser.parse_args(argv)
    return TrainConfig(
        arch=ns.arch,
        epochs=ns.epochs,
        batch_size=ns.batch_size,
        lr=ns.lr,
        weight_decay=ns.weight_decay,
        seed=ns.seed,
        img_size=ns.img_size,
        pretrained=bool(ns.pretrained),
        num_workers=ns.num_workers,
        fast_dev_run=bool(ns.fast_dev_run),
        synthetic=bool(ns.synthetic),
        data_dir=ns.data_dir,
        output_dir=ns.output_dir,
    )


def main(argv: list[str] | None = None) -> None:
    cfg = _parse_args(argv)
    summary = run_training(cfg)
    print(
        f"Saved best checkpoint (epoch {summary['best_epoch']}, "
        f"val_macro_f1={summary['best_val_macro_f1']:.4f}) to {cfg.output_dir}"
    )


if __name__ == "__main__":
    main()
