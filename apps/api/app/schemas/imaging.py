"""Pydantic v2 response schemas for blood-smear vision IQA & preprocessing baseline."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.engines.vision import IQA_BASELINE_ID, ImageFormat, QualityFlag
from app.inference.base import DISCLAIMER


class ImagingBaselineInfoSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    baseline_id: Literal["iqa_baseline_v0"] = IQA_BASELINE_ID  # type: ignore[assignment]
    kind: Literal["deterministic_iqa_baseline"] = "deterministic_iqa_baseline"
    classification_active: Literal[False] = False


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


class ImagingResultPayloadSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    metadata: ImagingMetadataSchema
    iqa: ImagingIqaSchema
    preprocess: ImagingPreprocessSchema
    device_ready: ImagingDeviceReadinessSchema


class ImagingAnalyzeResponse(BaseModel):
    """M3 vision IQA baseline response matching OpenOnco's PredictionEnvelope style."""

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
