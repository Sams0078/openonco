"""Analysis run history endpoints (`GET /runs`, `GET /runs/{run_id}`, `DELETE /runs/{run_id}`)."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, cast

import structlog
from fastapi import APIRouter, Query, Request
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSessionDep
from app.core.errors import AppError, request_id_of
from app.db.models import AnalysisRun, CbcRecord, ImagingRecord
from app.inference.base import EngineName
from app.schemas.history import (
    CbcRecordDetailSchema,
    HistoryEngineFilter,
    ImagingRecordDetailSchema,
    RunDeleteResponse,
    RunDetailItem,
    RunDetailResponse,
    RunListResponse,
    RunSummaryItem,
)

router = APIRouter(prefix="/runs", tags=["history"])
log = structlog.get_logger("history")


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _to_summary_item(run: AnalysisRun) -> RunSummaryItem:
    return RunSummaryItem(
        run_id=str(run.id),
        engine=cast(EngineName, run.engine),
        status=run.status,
        subject_ref=run.subject_ref,
        created_at=_iso_utc(run.created_at),
        summary=run.summary,
    )


@router.get("", response_model=RunListResponse)
def list_runs_endpoint(
    request: Request,
    db: DbSessionDep,
    engine: Annotated[HistoryEngineFilter | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunListResponse:
    req_id = request_id_of(request)

    count_stmt = select(func.count()).select_from(AnalysisRun)
    list_stmt = select(AnalysisRun)
    if engine is not None:
        count_stmt = count_stmt.where(AnalysisRun.engine == engine)
        list_stmt = list_stmt.where(AnalysisRun.engine == engine)

    list_stmt = (
        list_stmt.order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc())
        .limit(limit)
        .offset(offset)
    )

    try:
        total = int(db.scalar(count_stmt) or 0)
        rows = list(db.scalars(list_stmt).all())
    except SQLAlchemyError as exc:
        log.error("runs_list_failed", exc_type=type(exc).__name__, request_id=req_id)
        raise AppError(
            503, "database_unavailable", "Failed to query analysis run history."
        ) from exc

    return RunListResponse(
        request_id=req_id,
        runs=[_to_summary_item(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{run_id}", response_model=RunDetailResponse)
def get_run_detail_endpoint(
    request: Request,
    run_id: uuid.UUID,
    db: DbSessionDep,
) -> RunDetailResponse:
    req_id = request_id_of(request)

    stmt = (
        select(AnalysisRun, CbcRecord, ImagingRecord)
        .outerjoin(CbcRecord, CbcRecord.run_id == AnalysisRun.id)
        .outerjoin(ImagingRecord, ImagingRecord.run_id == AnalysisRun.id)
        .where(AnalysisRun.id == run_id)
    )

    try:
        record_tuple = db.execute(stmt).first()
    except SQLAlchemyError as exc:
        log.error("run_detail_failed", exc_type=type(exc).__name__, request_id=req_id)
        raise AppError(503, "database_unavailable", "Failed to query analysis run detail.") from exc

    if record_tuple is None:
        raise AppError(404, "run_not_found", "No analysis run found with that ID.")

    run_row, cbc_row, imaging_row = record_tuple

    cbc_detail: CbcRecordDetailSchema | None = None
    if cbc_row is not None:
        cbc_detail = CbcRecordDetailSchema(
            age_bucket=cbc_row.age_bucket,
            sex_bucket=cbc_row.sex,
            analytes=cbc_row.analytes,
            derived=cbc_row.derived,
            created_at=_iso_utc(cbc_row.created_at),
        )

    imaging_detail: ImagingRecordDetailSchema | None = None
    if imaging_row is not None:
        persisted_cls = (
            imaging_row.iqa.get("classification")
            if isinstance(imaging_row.iqa, dict)
            and isinstance(imaging_row.iqa.get("classification"), dict)
            else None
        )
        imaging_detail = ImagingRecordDetailSchema(
            image_sha256=imaging_row.image_sha256,
            image_format=imaging_row.image_format,
            width_px=imaging_row.width_px,
            height_px=imaging_row.height_px,
            iqa=imaging_row.iqa,
            classification=persisted_cls,
            created_at=_iso_utc(imaging_row.created_at),
        )

    return RunDetailResponse(
        request_id=req_id,
        run=RunDetailItem(
            run_id=str(run_row.id),
            engine=cast(EngineName, run_row.engine),
            status=run_row.status,
            subject_ref=run_row.subject_ref,
            created_at=_iso_utc(run_row.created_at),
            summary=run_row.summary,
            cbc_record=cbc_detail,
            imaging_record=imaging_detail,
        ),
    )


@router.delete("/{run_id}", response_model=RunDeleteResponse)
def delete_run_endpoint(
    request: Request,
    run_id: uuid.UUID,
    db: DbSessionDep,
) -> RunDeleteResponse:
    req_id = request_id_of(request)

    try:
        run_row = db.get(AnalysisRun, run_id)
        if run_row is None:
            raise AppError(404, "run_not_found", "No analysis run found with that ID.")

        engine_name = run_row.engine
        # Explicit child removal paired with DB-level ON DELETE CASCADE keeps session & DB clean.
        db.execute(delete(CbcRecord).where(CbcRecord.run_id == run_id))
        db.execute(delete(ImagingRecord).where(ImagingRecord.run_id == run_id))
        db.delete(run_row)
        db.commit()
    except AppError:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        log.error("run_delete_failed", exc_type=type(exc).__name__, request_id=req_id)
        raise AppError(503, "database_unavailable", "Failed to delete analysis run.") from exc

    log.info("run_deleted", run_id=str(run_id), engine=engine_name, request_id=req_id)
    return RunDeleteResponse(request_id=req_id, run_id=str(run_id))
