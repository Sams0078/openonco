"""Hematology CBC deterministic baseline endpoint with PostgreSQL persistence."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import structlog
from fastapi import APIRouter, Request
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSessionDep
from app.core.errors import AppError, request_id_of
from app.db.models import AnalysisRun, CbcRecord
from app.engines.hematology import (
    AnalyteInput,
    CbcAnalysisOutput,
    CbcValidationError,
    RawCbcPanel,
    analyze_cbc,
)
from app.schemas.cbc import (
    CbcAnalyteResultSchema,
    CbcAnalyzeRequest,
    CbcAnalyzeResponse,
    CbcBaselineInfoSchema,
    CbcDerivedRatiosSchema,
    CbcResultPayloadSchema,
    CbcSummarySchema,
)

router = APIRouter(prefix="/cbc", tags=["hematology"])
log = structlog.get_logger("cbc")


def _to_raw_panel(payload: CbcAnalyzeRequest) -> RawCbcPanel:
    return RawCbcPanel(
        wbc=AnalyteInput(payload.wbc.value, payload.wbc.unit),
        neutrophils=AnalyteInput(payload.neutrophils.value, payload.neutrophils.unit),
        lymphocytes=AnalyteInput(payload.lymphocytes.value, payload.lymphocytes.unit),
        hemoglobin=AnalyteInput(payload.hemoglobin.value, payload.hemoglobin.unit),
        platelets=AnalyteInput(payload.platelets.value, payload.platelets.unit),
        rbc=AnalyteInput(payload.rbc.value, payload.rbc.unit),
        mcv=AnalyteInput(payload.mcv.value, payload.mcv.unit),
        age_bucket=payload.age_bucket,
        sex_bucket=payload.sex_bucket,
    )


def _build_persistence_payloads(
    output: CbcAnalysisOutput,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    run_summary: dict[str, Any] = {
        "baseline_id": output.baseline_id,
        "abnormal_count": output.abnormal_count,
        "abnormal_analytes": list(output.abnormal_analytes),
        "reference_range_note": output.reference_range_note,
        "warnings_count": len(output.warnings),
    }
    analytes_json: dict[str, Any] = {
        "reference_range_note": output.reference_range_note,
        "normalized": {
            item.analyte: {
                "value": item.value,
                "canonical_unit": item.canonical_unit,
                "flag": item.flag,
                "reference_low": item.reference_low,
                "reference_high": item.reference_high,
            }
            for item in output.analytes
        },
        "input_metadata": {
            item.analyte: {
                "input_value": item.input_value,
                "input_unit": item.input_unit,
                "unit_converted": item.unit_converted,
            }
            for item in output.analytes
        },
    }
    derived_json: dict[str, Any] = {
        "nlr": output.derived_ratios.nlr,
        "plr": output.derived_ratios.plr,
        "wbc_to_platelet": output.derived_ratios.wbc_to_platelet,
        "skipped_zero_denominator": list(output.derived_ratios.skipped_zero_denominator),
    }
    return run_summary, analytes_json, derived_json


@router.post("/analyze", response_model=CbcAnalyzeResponse)
def analyze_cbc_endpoint(
    request: Request,
    payload: CbcAnalyzeRequest,
    db: DbSessionDep,
) -> CbcAnalyzeResponse:
    req_id = request_id_of(request)

    try:
        output = analyze_cbc(_to_raw_panel(payload))
    except CbcValidationError as exc:
        details = [
            {"loc": ["body", *issue.loc], "msg": issue.message, "type": issue.code}
            for issue in exc.issues
        ]
        raise AppError(422, "validation_error", "CBC input validation failed.", details) from exc

    run_uuid = uuid4()
    created_at = datetime.now(UTC)
    run_summary, analytes_json, derived_json = _build_persistence_payloads(output)

    run_row = AnalysisRun(
        id=run_uuid,
        engine="hematology",
        status="completed",
        request_id=req_id,
        subject_ref=payload.subject_ref,
        model_registry_id=None,
        summary=run_summary,
        research_only=True,
        created_at=created_at,
    )
    cbc_row = CbcRecord(
        id=uuid4(),
        run_id=run_uuid,
        age_bucket=output.age_bucket,
        sex=output.sex_bucket,
        analytes=analytes_json,
        derived=derived_json,
        created_at=created_at,
    )

    try:
        db.add(run_row)
        db.flush()
        db.add(cbc_row)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        log.error(
            "cbc_persistence_failed",
            exc_type=type(exc).__name__,
            request_id=req_id,
        )
        raise AppError(503, "database_unavailable", "Failed to persist CBC analysis run.") from exc

    log.info(
        "cbc_analyzed",
        run_id=str(run_uuid),
        baseline_id=output.baseline_id,
        abnormal_count=output.abnormal_count,
        request_id=req_id,
    )

    return CbcAnalyzeResponse(
        request_id=req_id,
        run_id=str(run_uuid),
        created_at=created_at.isoformat().replace("+00:00", "Z"),
        baseline=CbcBaselineInfoSchema(),
        result=CbcResultPayloadSchema(
            analytes=[
                CbcAnalyteResultSchema(
                    analyte=item.analyte,
                    label=item.label,
                    value=item.value,
                    canonical_unit=item.canonical_unit,
                    input_value=item.input_value,
                    input_unit=item.input_unit,
                    unit_converted=item.unit_converted,
                    flag=item.flag,
                    reference_low=item.reference_low,
                    reference_high=item.reference_high,
                    reference_range_note=item.reference_range_note,
                )
                for item in output.analytes
            ],
            derived_ratios=CbcDerivedRatiosSchema(
                nlr=output.derived_ratios.nlr,
                plr=output.derived_ratios.plr,
                wbc_to_platelet=output.derived_ratios.wbc_to_platelet,
                skipped_zero_denominator=list(output.derived_ratios.skipped_zero_denominator),
            ),
            summary=CbcSummarySchema(
                baseline_id=output.baseline_id,
                abnormal_count=output.abnormal_count,
                abnormal_analytes=list(output.abnormal_analytes),
                unit_conversions_applied=list(output.unit_conversions_applied),
                age_bucket=output.age_bucket,
                sex_bucket=output.sex_bucket,
                reference_range_note=output.reference_range_note,
            ),
        ),
        warnings=list(output.warnings),
        limitations=list(output.limitations),
    )
