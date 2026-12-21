"""Upload size, magic-byte signature, extension consistency, and safe Pillow decoding.

Pure domain module: must never import `app.db`, `sqlalchemy`, or `research`.
"""

import io
import warnings
from dataclasses import dataclass
from pathlib import PurePath
from typing import Final, Literal

from PIL import Image, UnidentifiedImageError

ImageFormat = Literal["JPEG", "PNG", "WEBP", "BMP"]

ALLOWED_FORMATS: Final[frozenset[str]] = frozenset({"JPEG", "PNG", "WEBP", "BMP"})

# Cap total decoded pixels (~5000x5000) well below Pillow's default decompression-bomb limit.
MAX_IMAGE_PIXELS: Final[int] = 25_000_000

_FORMAT_EXTENSIONS: Final[dict[ImageFormat, frozenset[str]]] = {
    "JPEG": frozenset({".jpg", ".jpeg"}),
    "PNG": frozenset({".png"}),
    "WEBP": frozenset({".webp"}),
    "BMP": frozenset({".bmp"}),
}

_ALL_ALLOWED_EXTENSIONS: Final[frozenset[str]] = frozenset().union(*_FORMAT_EXTENSIONS.values())

_DISALLOWED_DECLARED_MIMES: Final[frozenset[str]] = frozenset(
    {
        "image/svg+xml",
        "application/pdf",
        "text/plain",
        "text/html",
        "application/javascript",
        "application/x-msdownload",
    }
)


class VisionValidationError(ValueError):
    """Typed image validation failure carrying the HTTP status code and safe error code."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ValidatedImage:
    image: Image.Image
    image_format: ImageFormat
    source_mode: str
    width_px: int
    height_px: int
    byte_length: int
    had_metadata: bool


def detect_magic_format(raw_bytes: bytes) -> ImageFormat | None:
    """Inspect leading magic bytes to identify JPEG, PNG, WebP, or BMP."""
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "WEBP"
    if len(raw_bytes) >= 14 and raw_bytes[:2] == b"BM":
        return "BMP"
    return None


def _has_embedded_metadata(img: Image.Image) -> bool:
    try:
        exif = img.getexif()
        if len(exif) > 0:
            return True
    except Exception:
        return True
    # Ancillary info keys (excluding purely structural decode hints like 'jfif', 'dpi', 'gamma')
    structural_keys = {"jfif", "jfif_version", "jfif_unit", "jfif_density", "dpi", "gamma"}
    extra_keys = set(img.info.keys()) - structural_keys
    return len(extra_keys) > 0


def validate_image_bytes(
    raw_bytes: bytes,
    *,
    max_upload_mb: int = 10,
    filename: str | None = None,
    content_type: str | None = None,
) -> ValidatedImage:
    """Validate size, magic bytes, extension match, and raster integrity of uploaded image bytes."""
    if len(raw_bytes) == 0:
        raise VisionValidationError(400, "empty_image_upload", "Uploaded image file is empty.")

    max_bytes = max_upload_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise VisionValidationError(
            413,
            "payload_too_large",
            f"Image upload exceeds maximum allowed size of {max_upload_mb} MB.",
        )

    if content_type:
        normalized_mime = content_type.split(";", 1)[0].strip().lower()
        if normalized_mime in _DISALLOWED_DECLARED_MIMES:
            raise VisionValidationError(
                415,
                "unsupported_media_type",
                "Unsupported media type. Upload a valid JPEG, PNG, WebP, or BMP image.",
            )

    magic_format = detect_magic_format(raw_bytes)
    if magic_format is None:
        raise VisionValidationError(
            415,
            "unsupported_media_type",
            "File signature does not match an allowed image format (JPEG, PNG, WebP, BMP).",
        )

    if filename:
        ext = PurePath(filename).suffix.lower()
        if ext:
            if ext not in _ALL_ALLOWED_EXTENSIONS:
                raise VisionValidationError(
                    415,
                    "unsupported_media_type",
                    f"Unsupported file extension '{ext}'. Allowed: .jpg, .jpeg, .png, .webp, .bmp.",
                )
            if ext not in _FORMAT_EXTENSIONS[magic_format]:
                raise VisionValidationError(
                    415,
                    "unsupported_media_type",
                    f"File extension '{ext}' does not match detected {magic_format} magic bytes.",
                )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            decoded = Image.open(io.BytesIO(raw_bytes))
            width_px, height_px = decoded.size
            if width_px < 1 or height_px < 1:
                raise VisionValidationError(
                    400,
                    "invalid_image_dimensions",
                    "Image has invalid zero or negative dimensions.",
                )
            if width_px * height_px > MAX_IMAGE_PIXELS:
                raise VisionValidationError(
                    422,
                    "image_dimensions_exceeded",
                    (
                        f"Image pixel count ({width_px * height_px}) exceeds "
                        f"safety limit ({MAX_IMAGE_PIXELS})."
                    ),
                )
            pil_format = (decoded.format or "").upper()
            if pil_format != magic_format:
                raise VisionValidationError(
                    415,
                    "unsupported_media_type",
                    "Decoded image container does not match leading magic bytes.",
                )
            had_meta = _has_embedded_metadata(decoded)
            source_mode = decoded.mode
            decoded.load()
    except VisionValidationError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise VisionValidationError(
            422,
            "decompression_bomb_rejected",
            "Image exceeds safe pixel decompression bounds.",
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError) as exc:
        raise VisionValidationError(
            400,
            "corrupted_image",
            "Image file is corrupted, truncated, or could not be decoded.",
        ) from exc

    return ValidatedImage(
        image=decoded,
        image_format=magic_format,
        source_mode=source_mode,
        width_px=width_px,
        height_px=height_px,
        byte_length=len(raw_bytes),
        had_metadata=had_meta,
    )
