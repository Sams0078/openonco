from fastapi import APIRouter, Request

from app.api.deps import DbPingDep, RegistryDep, SettingsDep
from app.core.errors import AppError, request_id_of
from app.schemas.responses import DatabaseStatus, HealthResponse, RegistryStatus

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(
    request: Request, registry: RegistryDep, settings: SettingsDep, ping: DbPingDep
) -> HealthResponse:
    if not ping():
        raise AppError(503, "database_unavailable", "Database connectivity check failed.")
    return HealthResponse(
        request_id=request_id_of(request),
        status="ok",
        app_name=settings.app_name,
        database=DatabaseStatus(status="ok"),
        registry=RegistryStatus(
            loaded_models=registry.loaded_count, invalid_manifests=registry.invalid_count
        ),
    )
