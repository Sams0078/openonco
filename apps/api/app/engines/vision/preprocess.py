"""In-memory EXIF/metadata stripping, SHA-256 hashing, and deterministic 224x224 tensor prep.

Pure domain module: must never import `app.db`, `sqlalchemy`, or `research`.
"""

import hashlib
from dataclasses import dataclass
from typing import Final

import numpy as np
from PIL import Image

from app.engines.vision.validation import ImageFormat, ValidatedImage

TARGET_SIZE_PX: Final[tuple[int, int]] = (224, 224)


@dataclass(frozen=True)
class PreprocessMetadata:
    target_width_px: int
    target_height_px: int
    channels: int
    color_space: str
    value_range: tuple[float, float]
    tensor_shape_chw: tuple[int, int, int]
    resized_mean_rgb: tuple[float, float, float]


@dataclass(frozen=True)
class PreprocessedImage:
    clean_rgb: Image.Image
    rgb_array: np.ndarray
    resized_chw: np.ndarray
    image_sha256: str
    image_format: ImageFormat
    source_mode: str
    width_px: int
    height_px: int
    byte_length: int
    exif_stripped: bool
    had_embedded_metadata: bool
    preprocess_metadata: PreprocessMetadata


def _to_clean_rgb(source: Image.Image) -> Image.Image:
    """Copy pixel values into a brand-new RGB buffer with zero EXIF, XMP, ICC, or info tags."""
    if source.mode in ("RGBA", "LA") or (source.mode == "P" and "transparency" in source.info):
        rgba = source.convert("RGBA")
        # Composite onto neutral white background so alpha transparency is deterministic.
        white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        rgb_converted = Image.alpha_composite(white_bg, rgba).convert("RGB")
    else:
        rgb_converted = source.convert("RGB")

    # Re-instantiate strictly from raw packed RGB bytes so `.info` and `.getexif()` are empty.
    return Image.frombytes("RGB", rgb_converted.size, rgb_converted.tobytes())


def preprocess_and_strip_exif(
    validated: ValidatedImage, raw_bytes: bytes, target_size: tuple[int, int] = TARGET_SIZE_PX
) -> PreprocessedImage:
    """Strip all metadata into a fresh RGB buffer, hash raw bytes, and build 224x224 CHW array."""
    image_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    clean_rgb = _to_clean_rgb(validated.image)
    rgb_array = np.asarray(clean_rgb, dtype=np.uint8)

    resized_img = clean_rgb.resize(target_size, resample=Image.Resampling.BILINEAR)
    resized_hwc = np.asarray(resized_img, dtype=np.float32) / 255.0
    resized_chw = np.transpose(resized_hwc, (2, 0, 1))

    channel_means = resized_chw.mean(axis=(1, 2))
    mean_rgb = (
        round(float(channel_means[0]), 4),
        round(float(channel_means[1]), 4),
        round(float(channel_means[2]), 4),
    )

    meta = PreprocessMetadata(
        target_width_px=target_size[0],
        target_height_px=target_size[1],
        channels=3,
        color_space="RGB",
        value_range=(0.0, 1.0),
        tensor_shape_chw=(3, target_size[1], target_size[0]),
        resized_mean_rgb=mean_rgb,
    )

    return PreprocessedImage(
        clean_rgb=clean_rgb,
        rgb_array=rgb_array,
        resized_chw=resized_chw,
        image_sha256=image_sha256,
        image_format=validated.image_format,
        source_mode=validated.source_mode,
        width_px=validated.width_px,
        height_px=validated.height_px,
        byte_length=validated.byte_length,
        exif_stripped=True,
        had_embedded_metadata=validated.had_metadata,
        preprocess_metadata=meta,
    )
