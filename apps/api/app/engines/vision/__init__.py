"""Pure vision validation, EXIF-stripping preprocessing, and deterministic IQA baseline.

Must never import `app.db`, `sqlalchemy`, or `research`.
"""

from app.engines.vision.iqa import (
    IQA_BASELINE_ID,
    DeviceReadiness,
    IqaMetrics,
    QualityFlag,
    VisionAnalysisOutput,
    analyze_image_bytes,
    assess_image_quality,
    check_device_readiness,
)
from app.engines.vision.preprocess import (
    TARGET_SIZE_PX,
    PreprocessedImage,
    PreprocessMetadata,
    preprocess_and_strip_exif,
)
from app.engines.vision.validation import (
    ALLOWED_FORMATS,
    MAX_IMAGE_PIXELS,
    ImageFormat,
    ValidatedImage,
    VisionValidationError,
    detect_magic_format,
    validate_image_bytes,
)

__all__ = [
    "ALLOWED_FORMATS",
    "DeviceReadiness",
    "IQA_BASELINE_ID",
    "ImageFormat",
    "IqaMetrics",
    "MAX_IMAGE_PIXELS",
    "PreprocessMetadata",
    "PreprocessedImage",
    "QualityFlag",
    "TARGET_SIZE_PX",
    "ValidatedImage",
    "VisionAnalysisOutput",
    "VisionValidationError",
    "analyze_image_bytes",
    "assess_image_quality",
    "check_device_readiness",
    "detect_magic_format",
    "preprocess_and_strip_exif",
    "validate_image_bytes",
]
