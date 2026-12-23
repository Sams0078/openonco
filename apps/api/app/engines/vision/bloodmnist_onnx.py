"""Pure preprocessing and temperature-calibrated softmax for BloodMNIST ONNX single-cell inference.

Pure domain module: must never import `torch`, `torchvision`, `app.db`, `sqlalchemy`, or `research`.
"""

from typing import Final

import numpy as np
from PIL import Image

BLOODMNIST_MODEL_KEY: Final[str] = "vision-bloodmnist-resnet18"
BLOODMNIST_DEFAULT_VERSION: Final[str] = "0.1.0"
BLOODMNIST_MODEL_ID: Final[str] = f"{BLOODMNIST_MODEL_KEY}-v{BLOODMNIST_DEFAULT_VERSION}"

BLOODMNIST_INPUT_SIZE_PX: Final[tuple[int, int]] = (64, 64)
BLOODMNIST_DEFAULT_TEMPERATURE: Final[float] = 0.96592

# Training-split RGB statistics embedded inside the exported v0.1.0 ONNX graph buffers.
BLOODMNIST_TRAIN_CHANNEL_MEAN: Final[tuple[float, float, float]] = (
    0.796054,
    0.659597,
    0.696349,
)
BLOODMNIST_TRAIN_CHANNEL_STD: Final[tuple[float, float, float]] = (
    0.223283,
    0.254630,
    0.094736,
)

# Canonical 0..7 class ordering matching MedMNIST v2 BloodMNIST & v0.1.0.manifest.json.
BLOODMNIST_CLASSES: Final[tuple[tuple[str, str], ...]] = (
    ("basophil", "Basophil"),
    ("eosinophil", "Eosinophil"),
    ("erythroblast", "Erythroblast"),
    ("ig", "Immature Granulocyte (IG)"),
    ("lymphocyte", "Lymphocyte"),
    ("monocyte", "Monocyte"),
    ("neutrophil", "Neutrophil"),
    ("platelet", "Platelet"),
)

BLOODMNIST_NUM_CLASSES: Final[int] = len(BLOODMNIST_CLASSES)

BLOODMNIST_SINGLE_CELL_OOD_WARNING: Final[str] = (
    "Single-cell patch research benchmark only (MedMNIST BloodMNIST, 64x64 crops of 8 normal "
    "peripheral blood cell classes). Out-of-distribution on whole-slide or multi-cell blood "
    "smears, external stain protocols, and blast/malignancy screening; not for clinical diagnosis."
)


def prepare_bloodmnist_input(
    clean_rgb: Image.Image,
    target_size: tuple[int, int] = BLOODMNIST_INPUT_SIZE_PX,
    *,
    normalize_channels: bool = False,
) -> np.ndarray:
    """Resize EXIF-stripped RGB PIL image to `(1, 3, H, W)` float32 matching training evaluation.

    Matches `BloodMnistSplitDataset` (`Image.Resampling.BILINEAR` + `[0.0, 1.0]` scaling).
    `vision-bloodmnist-resnet18-v0.1.0` embeds `(x - channel_mean) / channel_std` inside the ONNX
    graph buffers, so `normalize_channels` defaults to `False` to prevent double-normalization.
    """
    rgb_img = clean_rgb if clean_rgb.mode == "RGB" else clean_rgb.convert("RGB")
    if rgb_img.size != target_size:
        resized = rgb_img.resize(target_size, resample=Image.Resampling.BILINEAR)
    else:
        resized = rgb_img

    hwc = np.asarray(resized, dtype=np.float32) / 255.0
    chw = np.transpose(hwc, (2, 0, 1))

    if normalize_channels:
        mean = np.asarray(BLOODMNIST_TRAIN_CHANNEL_MEAN, dtype=np.float32).reshape(3, 1, 1)
        std = np.asarray(BLOODMNIST_TRAIN_CHANNEL_STD, dtype=np.float32).reshape(3, 1, 1)
        chw = (chw - mean) / std

    batch = np.expand_dims(chw, axis=0)
    return np.ascontiguousarray(batch, dtype=np.float32)


def calibrated_softmax(
    logits: np.ndarray,
    *,
    temperature: float = BLOODMNIST_DEFAULT_TEMPERATURE,
    already_temperature_scaled: bool = False,
) -> np.ndarray:
    """Apply post-hoc temperature scaling `T` (if not already in ONNX graph) and stable softmax."""
    if temperature <= 0.0 or not np.isfinite(temperature):
        raise ValueError(f"Temperature must be finite and strictly positive, got {temperature}.")

    arr = np.asarray(logits, dtype=np.float64)
    if arr.ndim == 2 and arr.shape[0] == 1:
        arr = arr[0]
    if arr.shape != (BLOODMNIST_NUM_CLASSES,):
        raise ValueError(
            f"Expected ({BLOODMNIST_NUM_CLASSES},) class logits, got shape {arr.shape}."
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("Model returned non-finite logits.")

    scaled = arr if already_temperature_scaled else (arr / float(temperature))
    shifted = scaled - float(np.max(scaled))
    exps = np.exp(shifted)
    denom = float(np.sum(exps))
    if denom <= 0.0 or not np.isfinite(denom):
        raise ValueError("Invalid softmax normalization denominator.")
    return exps / denom
