"""Blood-smear vision IQA baseline endpoint with EXIF stripping and PostgreSQL persistence.

Raw image bytes are never logged or stored in PostgreSQL.
"""

import re
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

import structlog
from fastapi import APIRouter, File, Form, Request, UploadFile
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSessionDep, SettingsDep
from app.core.errors import AppError, request_id_of
from app.db.models import AnalysisRun, ImagingRecord
from app.engines.vision import (
    VisionAnalysisOutput,
    VisionValidationError,
    analyze_image_bytes,
)
from app.schemas.imaging import (
    ImagingAnalyzeResponse,
    ImagingBaselineInfoSchema,
    ImagingDeviceReadinessSchema,
    ImagingIqaSchema,
    ImagingMetadataSchema,
    ImagingPreprocessSchema,
    ImagingResultPayloadSchema,
)

router = APIRouter(prefix="/imaging", tags=["vision"])
log = structlog.get_logger("imaging")

_SUBJECT_REF_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _validate_subject_ref(raw_ref: str | None) -> str | None:
    if raw_ref is None:
        return None
    cleaned = raw_ref.strip()
    if not cleaned:
        return None
    if not _SUBJECT_REF_RE.fullmatch(cleaned):
        raise AppError(
            422,
            "validation_error",
            "Invalid subject_ref format.",
            details=[
                {
                    "loc": ["body", "subject_ref"],
                    "msg": (
                        "subject_ref must be 1-128 characters of [A-Za-z0-9._-] "
                        "(never names, spaces, or emails)."
                    ),
                    "type": "invalid_subject_ref",
                }
            ],
        )
    return cleaned


def _build_persistence_payloads(
    output: VisionAnalysisOutput,
) -> tuple[dict[str, Any], dict[str, Any]]:
    run_summary: dict[str, Any] = {
        "baseline_id": output.baseline_id,
        "quality_flag": output.iqa.quality_flag,
        "issue_codes": list(output.iqa.issue_codes),
        "image_format": output.image_format,
        "width_px": output.iqa.width_px,
        "height_px": output.iqa.height_px,
        "exif_stripped": output.exif_stripped,
        "selected_device": output.device_ready.selected_device,
    }
    iqa_json: dict[str, Any] = {
        "baseline_id": output.baseline_id,
        "quality_flag": output.iqa.quality_flag,
        "issue_codes": list(output.iqa.issue_codes),
        "issues": list(output.iqa.issues),
        "aspect_ratio": output.iqa.aspect_ratio,
        "channels": output.iqa.channels,
        "source_mode": output.source_mode,
        "byte_length": output.byte_length,
        "exif_stripped": output.exif_stripped,
        "had_embedded_metadata": output.had_embedded_metadata,
        "blur_score": output.iqa.blur_score,
        "brightness_mean": output.iqa.brightness_mean,
        "contrast_std": output.iqa.contrast_std,
        "dark_clipped_ratio": output.iqa.dark_clipped_ratio,
        "bright_clipped_ratio": output.iqa.bright_clipped_ratio,
        "preprocess": {
            "target_width_px": output.preprocess.target_width_px,
            "target_height_px": output.preprocess.target_height_px,
            "tensor_shape_chw": list(output.preprocess.tensor_shape_chw),
            "resized_mean_rgb": list(output.preprocess.resized_mean_rgb),
        },
        "device_ready": {
            "selected_device": output.device_ready.selected_device,
            "cuda_available": output.device_ready.cuda_available,
        },
    }
    return run_summary, iqa_json


@router.post("/analyze", response_model=ImagingAnalyzeResponse)
async def analyze_imaging_endpoint(
    request: Request,
    settings: SettingsDep,
    db: DbSessionDep,
    file: Annotated[UploadFile, File(...)],
    subject_ref: Annotated[str | None, Form()] = None,
) -> ImagingAnalyzeResponse:
    req_id = request_id_of(request)
    clean_subject_ref = _validate_subject_ref(subject_ref)

    max_read_bytes = settings.max_image_upload_mb * 1024 * 1024 + 1
    try:
        raw_bytes = await file.read(max_read_bytes)
    finally:
        await file.close()

    try:
        output = analyze_image_bytes(
            raw_bytes,
            max_upload_mb=settings.max_image_upload_mb,
            filename=file.filename,
            content_type=file.content_type,
        )
    except VisionValidationError as exc:
        raise AppError(exc.status_code, exc.code, exc.message) from exc

    run_uuid = uuid4()
    created_at = datetime.now(UTC)
    run_summary, iqa_json = _build_persistence_payloads(output)

    run_row = AnalysisRun(
        id=run_uuid,
        engine="vision",
        status="completed",
        request_id=req_id,
        subject_ref=clean_subject_ref,
        model_registry_id=None,
        summary=run_summary,
        research_only=True,
        created_at=created_at,
    )
    imaging_row = ImagingRecord(
        id=uuid4(),
        run_id=run_uuid,
        image_sha256=output.image_sha256,
        image_format=output.image_format,
        width_px=output.iqa.width_px,
        height_px=output.iqa.height_px,
        iqa=iqa_json,
        created_at=created_at,
    )

    try:
        db.add(run_row)
        db.flush()
        db.add(imaging_row)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        log.error(
            "imaging_persistence_failed",
            exc_type=type(exc).__name__,
            request_id=req_id,
        )
        raise AppError(
            503, "database_unavailable", "Failed to persist imaging analysis run."
        ) from exc

    log.info(
        "imaging_analyzed",
        run_id=str(run_uuid),
        baseline_id=output.baseline_id,
        quality_flag=output.iqa.quality_flag,
        image_format=output.image_format,
        width_px=output.iqa.width_px,
        height_px=output.iqa.height_px,
        device=output.device_ready.selected_device,
        request_id=req_id,
    )

    return ImagingAnalyzeResponse(
        request_id=req_id,
        run_id=str(run_uuid),
        created_at=created_at.isoformat().replace("+00:00", "Z"),
        baseline=ImagingBaselineInfoSchema(),
        result=ImagingResultPayloadSchema(
            metadata=ImagingMetadataSchema(
                image_sha256=output.image_sha256,
                image_format=output.image_format,
                source_mode=output.source_mode,
                byte_length=output.byte_length,
                had_embedded_metadata=output.had_embedded_metadata,
            ),
            iqa=ImagingIqaSchema(
                width_px=output.iqa.width_px,
                height_px=output.iqa.height_px,
                aspect_ratio=output.iqa.aspect_ratio,
                channels=output.iqa.channels,
                blur_score=output.iqa.blur_score,
                brightness_mean=output.iqa.brightness_mean,
                contrast_std=output.iqa.contrast_std,
                dark_clipped_ratio=output.iqa.dark_clipped_ratio,
                bright_clipped_ratio=output.iqa.bright_clipped_ratio,
                quality_flag=output.iqa.quality_flag,
                issue_codes=list(output.iqa.issue_codes),
                issues=list(output.iqa.issues),
            ),
            preprocess=ImagingPreprocessSchema(
                target_width_px=output.preprocess.target_width_px,
                target_height_px=output.preprocess.target_height_px,
                channels=output.preprocess.channels,
                color_space=output.preprocess.color_space,
                value_range=list(output.preprocess.value_range),
                tensor_shape_chw=list(output.preprocess.tensor_shape_chw),
                resized_mean_rgb=list(output.preprocess.resized_mean_rgb),
            ),
            device_ready=ImagingDeviceReadinessSchema(
                selected_device=output.device_ready.selected_device,
                cuda_available=output.device_ready.cuda_available,
            ),
        ),
        warnings=list(output.warnings),
        limitations=list(output.limitations),
    )
