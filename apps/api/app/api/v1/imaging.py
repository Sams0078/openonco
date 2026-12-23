"""Blood-smear vision IQA baseline + optional SHA-256 verified BloodMNIST ONNX inference endpoint.

Raw image bytes are never written to disk, logged, or stored in PostgreSQL.
"""

import re
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

import structlog
from fastapi import APIRouter, File, Form, Request, UploadFile
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import BloodMnistEngineDep, DbSessionDep, RegistryDep, SettingsDep
from app.core.errors import AppError, request_id_of
from app.db.models import AnalysisRun, ImagingRecord
from app.engines.vision import (
    VisionAnalysisOutput,
    VisionValidationError,
    analyze_image_bytes,
)
from app.inference.vision_onnx import BloodMnistInferenceResult
from app.schemas.imaging import (
    ImagingAnalyzeResponse,
    ImagingBaselineInfoSchema,
    ImagingClassificationSchema,
    ImagingClassProbabilitySchema,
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


def _to_classification_schema(res: BloodMnistInferenceResult) -> ImagingClassificationSchema:
    return ImagingClassificationSchema(
        status=res.status,
        research_only=True,
        disclaimer=res.disclaimer,
        model_id=res.model_id,
        model_key=res.model_key,
        model_version=res.model_version,
        artifact_sha256=res.artifact_sha256,
        sha256_verified=res.sha256_verified,
        execution_provider=res.execution_provider,
        input_resolution_px=[res.input_resolution_px[0], res.input_resolution_px[1]],
        temperature=res.temperature,
        predicted_class=res.predicted_class,
        predicted_label=res.predicted_label,
        top_probability=res.top_probability,
        probabilities=res.probabilities,
        classes=[
            ImagingClassProbabilitySchema(
                class_key=item.class_key,
                label=item.label,
                probability=item.probability,
            )
            for item in res.classes
        ],
        unavailable_reason=res.unavailable_reason,
        message=res.message,
        ood_warning=res.ood_warning,
    )


def _build_persistence_payloads(
    output: VisionAnalysisOutput,
    classification: ImagingClassificationSchema | None,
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
    if classification is not None:
        run_summary["classification"] = {
            "status": classification.status,
            "model_id": classification.model_id,
            "model_version": classification.model_version,
            "sha256_verified": classification.sha256_verified,
            "predicted_class": classification.predicted_class,
            "predicted_label": classification.predicted_label,
            "top_probability": classification.top_probability,
            "unavailable_reason": classification.unavailable_reason,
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
    if classification is not None:
        # Structured prediction metadata ONLY — zero raw image bytes.
        iqa_json["classification"] = classification.model_dump(mode="json")

    return run_summary, iqa_json


@router.post("/analyze", response_model=ImagingAnalyzeResponse)
async def analyze_imaging_endpoint(
    request: Request,
    settings: SettingsDep,
    db: DbSessionDep,
    registry: RegistryDep,
    bloodmnist_engine: BloodMnistEngineDep,
    file: Annotated[UploadFile, File(...)],
    subject_ref: Annotated[str | None, Form()] = None,
    run_bloodmnist: Annotated[bool, Form()] = False,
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

    warnings_list = list(output.warnings)
    limitations_list = list(output.limitations)
    classification_schema: ImagingClassificationSchema | None = None
    classification_active = False

    if run_bloodmnist:
        cls_result = bloodmnist_engine.predict_single_cell(
            output.clean_rgb,
            registry=registry,
            iqa_quality_flag=output.iqa.quality_flag,
        )
        classification_schema = _to_classification_schema(cls_result)
        classification_active = cls_result.status == "completed"

        if cls_result.status == "completed":
            warnings_list.append(cls_result.ood_warning)
            # Replace the baseline-only "no model active" note with verified manifest limitations.
            limitations_list = [
                *cls_result.model_limitations,
                *output.limitations[1:],
            ]
        elif cls_result.status == "model_unavailable":
            warnings_list.append(cls_result.message)

    run_uuid = uuid4()
    created_at = datetime.now(UTC)
    run_summary, iqa_json = _build_persistence_payloads(output, classification_schema)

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
        classification_status=(
            classification_schema.status if classification_schema is not None else "not_requested"
        ),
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
        baseline=ImagingBaselineInfoSchema(classification_active=classification_active),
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
            classification=classification_schema,
        ),
        warnings=warnings_list,
        limitations=limitations_list,
    )
