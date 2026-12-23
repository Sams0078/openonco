"""Deterministic Image Quality Assessment (`iqa_baseline_v0`) and compute device readiness.

Pure domain module: must never import `app.db`, `sqlalchemy`, or `research`.
"""

from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
from PIL import Image

from app.engines.vision.preprocess import (
    PreprocessedImage,
    PreprocessMetadata,
    preprocess_and_strip_exif,
)
from app.engines.vision.validation import ImageFormat, validate_image_bytes
from app.inference.base import select_device

IQA_BASELINE_ID: Final[str] = "iqa_baseline_v0"
QualityFlag = Literal["pass", "warning", "reject"]

BASE_VISION_LIMITATIONS: Final[tuple[str, ...]] = (
    (
        "Deterministic image quality and preprocessing baseline only (iqa_baseline_v0); "
        "no trained blood-smear or blast classification CNN model is active yet."
    ),
    (
        "Heuristic sharpness, luminance, and contrast thresholds do not verify staining "
        "protocol (e.g., Wright-Giemsa), optical magnification, or clinical smear adequacy."
    ),
    (
        "Raw uploaded image bytes are discarded after in-memory processing; only SHA-256 "
        "digest, dimensions, and deterministic IQA metadata are persisted."
    ),
)


@dataclass(frozen=True)
class DeviceReadiness:
    selected_device: Literal["cuda", "cpu"]
    cuda_available: bool


@dataclass(frozen=True)
class IqaMetrics:
    width_px: int
    height_px: int
    aspect_ratio: float
    channels: int
    blur_score: float
    brightness_mean: float
    contrast_std: float
    dark_clipped_ratio: float
    bright_clipped_ratio: float
    quality_flag: QualityFlag
    issue_codes: tuple[str, ...]
    issues: tuple[str, ...]


@dataclass(frozen=True)
class VisionAnalysisOutput:
    baseline_id: str
    clean_rgb: Image.Image
    image_sha256: str
    image_format: ImageFormat
    source_mode: str
    byte_length: int
    exif_stripped: bool
    had_embedded_metadata: bool
    iqa: IqaMetrics
    preprocess: PreprocessMetadata
    device_ready: DeviceReadiness
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]


def check_device_readiness() -> DeviceReadiness:
    """Inspect active compute device (`cuda` or `cpu`) lazily without loading model weights."""
    device = select_device()
    selected: Literal["cuda", "cpu"] = "cuda" if device == "cuda" else "cpu"
    return DeviceReadiness(selected_device=selected, cuda_available=(selected == "cuda"))


def _laplacian_variance(gray: np.ndarray) -> float:
    """Variance of the discrete 2D Laplacian operator on luminance array in [0, 255]."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    laplacian = (
        gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:] - 4.0 * gray[1:-1, 1:-1]
    )
    return float(np.var(laplacian))


def assess_image_quality(rgb_array: np.ndarray) -> IqaMetrics:
    """Compute deterministic resolution, focus, exposure, and contrast metrics on HxWx3 RGB."""
    height_px, width_px, channels = (
        int(rgb_array.shape[0]),
        int(rgb_array.shape[1]),
        int(rgb_array.shape[2]),
    )
    aspect_ratio = round(width_px / height_px, 4)

    rgb_f64 = rgb_array.astype(np.float64)
    gray = 0.299 * rgb_f64[:, :, 0] + 0.587 * rgb_f64[:, :, 1] + 0.114 * rgb_f64[:, :, 2]

    blur_score = round(_laplacian_variance(gray), 2)
    brightness_mean = round(float(np.mean(gray)), 2)
    contrast_std = round(float(np.std(gray)), 2)
    dark_clipped_ratio = round(float(np.mean(gray <= 5.0)), 4)
    bright_clipped_ratio = round(float(np.mean(gray >= 250.0)), 4)

    reject_triggered = False
    warning_triggered = False
    codes: list[str] = []
    messages: list[str] = []

    min_dim = min(width_px, height_px)
    if min_dim < 64:
        reject_triggered = True
        codes.append("low_resolution")
        messages.append(
            f"low_resolution: Image dimensions ({width_px}x{height_px} px) are below the "
            "64x64 px minimum required for baseline single-cell preprocessing."
        )
    elif min_dim < 128:
        warning_triggered = True
        codes.append("low_resolution")
        messages.append(
            f"low_resolution: Image dimensions ({width_px}x{height_px} px) are below the "
            "recommended 128x128 px resolution and will require upsampling to 224x224."
        )

    if aspect_ratio > 3.0 or aspect_ratio < (1.0 / 3.0):
        warning_triggered = True
        codes.append("extreme_aspect_ratio")
        messages.append(
            f"extreme_aspect_ratio: Aspect ratio ({aspect_ratio:.2f}) deviates strongly from "
            "square 1:1 microscopy crops and may distort resized 224x224 features."
        )

    if blur_score < 15.0:
        reject_triggered = True
        codes.append("potential_blur")
        messages.append(
            f"potential_blur: Laplacian focus score ({blur_score:.2f}) indicates severe "
            "defocus or uniform featureless content."
        )
    elif blur_score < 60.0:
        warning_triggered = True
        codes.append("potential_blur")
        messages.append(
            f"potential_blur: Laplacian focus score ({blur_score:.2f}) suggests soft focus "
            "or mild motion/optical blur."
        )

    if brightness_mean < 20.0 or dark_clipped_ratio > 0.60:
        reject_triggered = True
        codes.append("underexposed")
        messages.append(
            f"underexposed: Mean luminance ({brightness_mean:.1f}/255, dark clipped "
            f"{dark_clipped_ratio * 100:.1f}%) indicates severe underexposure."
        )
    elif brightness_mean < 45.0 or dark_clipped_ratio > 0.30:
        warning_triggered = True
        codes.append("underexposed")
        messages.append(
            f"underexposed: Mean luminance ({brightness_mean:.1f}/255) is dim for "
            "brightfield blood-smear microscopy."
        )

    if brightness_mean > 240.0 or bright_clipped_ratio > 0.75:
        reject_triggered = True
        codes.append("overexposed")
        messages.append(
            f"overexposed: Mean luminance ({brightness_mean:.1f}/255, bright clipped "
            f"{bright_clipped_ratio * 100:.1f}%) indicates severe saturation."
        )
    elif brightness_mean > 220.0 or bright_clipped_ratio > 0.45:
        warning_triggered = True
        codes.append("overexposed")
        messages.append(
            f"overexposed: High luminance ({brightness_mean:.1f}/255) or bright clipping "
            "may wash out cytoplasmic and nuclear detail."
        )

    if contrast_std < 5.0:
        reject_triggered = True
        codes.append("low_contrast")
        messages.append(
            f"low_contrast: Luminance standard deviation ({contrast_std:.2f}) indicates "
            "near-zero image contrast."
        )
    elif contrast_std < 12.0:
        warning_triggered = True
        codes.append("low_contrast")
        messages.append(
            f"low_contrast: Luminance standard deviation ({contrast_std:.2f}) indicates "
            "low dynamic range."
        )

    if reject_triggered:
        quality_flag: QualityFlag = "reject"
    elif warning_triggered:
        quality_flag = "warning"
    else:
        quality_flag = "pass"

    return IqaMetrics(
        width_px=width_px,
        height_px=height_px,
        aspect_ratio=aspect_ratio,
        channels=channels,
        blur_score=blur_score,
        brightness_mean=brightness_mean,
        contrast_std=contrast_std,
        dark_clipped_ratio=dark_clipped_ratio,
        bright_clipped_ratio=bright_clipped_ratio,
        quality_flag=quality_flag,
        issue_codes=tuple(codes),
        issues=tuple(messages),
    )


def analyze_image_bytes(
    raw_bytes: bytes,
    *,
    max_upload_mb: int = 10,
    filename: str | None = None,
    content_type: str | None = None,
) -> VisionAnalysisOutput:
    """Run full pure vision pipeline: validate -> EXIF strip -> IQA -> device readiness."""
    validated = validate_image_bytes(
        raw_bytes,
        max_upload_mb=max_upload_mb,
        filename=filename,
        content_type=content_type,
    )
    preprocessed: PreprocessedImage = preprocess_and_strip_exif(validated, raw_bytes)
    iqa = assess_image_quality(preprocessed.rgb_array)
    device = check_device_readiness()

    warnings_list: list[str] = []
    if preprocessed.had_embedded_metadata:
        warnings_list.append(
            "Embedded EXIF/ancillary image metadata was detected and stripped in memory."
        )
    if iqa.quality_flag == "reject":
        warnings_list.append(
            "Image quality flag is 'reject'; downstream CNN inference will abstain on this frame."
        )
    elif iqa.quality_flag == "warning":
        warnings_list.append(
            "Image quality flag is 'warning'; review reported IQA issues before downstream use."
        )

    return VisionAnalysisOutput(
        baseline_id=IQA_BASELINE_ID,
        clean_rgb=preprocessed.clean_rgb,
        image_sha256=preprocessed.image_sha256,
        image_format=preprocessed.image_format,
        source_mode=preprocessed.source_mode,
        byte_length=preprocessed.byte_length,
        exif_stripped=preprocessed.exif_stripped,
        had_embedded_metadata=preprocessed.had_embedded_metadata,
        iqa=iqa,
        preprocess=preprocessed.preprocess_metadata,
        device_ready=device,
        warnings=tuple(warnings_list),
        limitations=BASE_VISION_LIMITATIONS,
    )
