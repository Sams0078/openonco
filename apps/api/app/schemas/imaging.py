"""Pydantic v2 response schemas for blood-smear vision IQA & optional BloodMNIST ONNX inference."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.engines.vision import IQA_BASELINE_ID, ImageFormat, QualityFlag
from app.inference.base import DISCLAIMER
from app.inference.vision_onnx import ClassificationStatus


class ImagingBaselineInfoSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    baseline_id: Literal["iqa_baseline_v0"] = IQA_BASELINE_ID  # type: ignore[assignment]
    kind: Literal["deterministic_iqa_baseline"] = "deterministic_iqa_baseline"
    classification_active: bool = False


class ImagingMetadataSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    image_sha256: str
    image_format: ImageFormat
    source_mode: str
    byte_length: int
    exif_stripped: Literal[True] = True
    had_embedded_metadata: bool


class ImagingIqaSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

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
    issue_codes: list[str]
    issues: list[str]


class ImagingPreprocessSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    target_width_px: int
    target_height_px: int
    channels: int
    color_space: str
    value_range: list[float]
    tensor_shape_chw: list[int]
    resized_mean_rgb: list[float]


class ImagingDeviceReadinessSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    selected_device: Literal["cuda", "cpu"]
    cuda_available: bool


class ImagingClassProbabilitySchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    class_key: str
    label: str
    probability: float


class ImagingClassificationSchema(BaseModel):
    """Optional SHA-256 verified single-cell BloodMNIST ONNX inference result (research-only)."""

    model_config = ConfigDict(frozen=True)

    status: ClassificationStatus
    research_only: Literal[True] = True
    disclaimer: str = DISCLAIMER
    model_id: str
    model_key: str
    model_version: str
    artifact_sha256: str | None = None
    sha256_verified: bool
    execution_provider: str | None = None
    input_resolution_px: list[int]
    temperature: float | None = None
    predicted_class: str | None = None
    predicted_label: str | None = None
    top_probability: float | None = None
    probabilities: dict[str, float] | None = None
    classes: list[ImagingClassProbabilitySchema] = Field(default_factory=list)
    unavailable_reason: str | None = None
    message: str
    ood_warning: str


class ImagingResultPayloadSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    metadata: ImagingMetadataSchema
    iqa: ImagingIqaSchema
    preprocess: ImagingPreprocessSchema
    device_ready: ImagingDeviceReadinessSchema
    classification: ImagingClassificationSchema | None = None


class ImagingAnalyzeResponse(BaseModel):
    """Vision IQA baseline + optional BloodMNIST ONNX single-cell classification envelope."""

    model_config = ConfigDict(frozen=True)

    request_id: str
    run_id: str
    created_at: str
    research_only: Literal[True] = True
    disclaimer: str = DISCLAIMER
    engine: Literal["vision"] = "vision"
    status: Literal["completed"] = "completed"
    baseline: ImagingBaselineInfoSchema = Field(default_factory=ImagingBaselineInfoSchema)
    result: ImagingResultPayloadSchema
    warnings: list[str]
    limitations: list[str]
