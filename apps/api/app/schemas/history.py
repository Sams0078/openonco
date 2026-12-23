"""Pydantic v2 schemas for persisted analysis run history endpoints."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.inference.base import DISCLAIMER, EngineName
from app.schemas.responses import ApiResponse

HistoryEngineFilter = Literal["hematology", "vision"]


class RunSummaryItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    engine: EngineName
    status: str
    subject_ref: str | None = None
    research_only: Literal[True] = True
    created_at: str
    summary: dict[str, Any] | None = None


class RunListResponse(ApiResponse):
    model_config = ConfigDict(frozen=True)

    disclaimer: str = DISCLAIMER
    runs: list[RunSummaryItem]
    total: int
    limit: int
    offset: int


class CbcRecordDetailSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    age_bucket: str | None = None
    sex_bucket: str | None = None
    analytes: dict[str, Any]
    derived: dict[str, Any] | None = None
    created_at: str


class ImagingRecordDetailSchema(BaseModel):
    """Metadata, deterministic IQA metrics, and structured prediction JSON — zero raw bytes."""

    model_config = ConfigDict(frozen=True)

    image_sha256: str
    image_format: str
    width_px: int
    height_px: int
    iqa: dict[str, Any] | None = None
    classification: dict[str, Any] | None = None
    created_at: str


class RunDetailItem(RunSummaryItem):
    cbc_record: CbcRecordDetailSchema | None = None
    imaging_record: ImagingRecordDetailSchema | None = None


class RunDetailResponse(ApiResponse):
    model_config = ConfigDict(frozen=True)

    disclaimer: str = DISCLAIMER
    run: RunDetailItem


class RunDeleteResponse(ApiResponse):
    model_config = ConfigDict(frozen=True)

    run_id: str
    deleted: Literal[True] = True
