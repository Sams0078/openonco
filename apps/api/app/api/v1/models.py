from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.api.deps import RegistryDep
from app.core.errors import AppError, request_id_of
from app.schemas.responses import (
    ModelDetail,
    ModelDetailResponse,
    ModelListResponse,
    ModelSummary,
)

router = APIRouter(tags=["models"])

EngineFilter = Literal["hematology", "vision", "multimodal"]
# Server-local paths are never exposed.
_PRIVATE_KEYS = ("artifact_path", "preprocessor_path", "preprocessor_sha256")


def _public(manifest: dict[str, object]) -> dict[str, object]:
    return {k: v for k, v in manifest.items() if k not in _PRIVATE_KEYS} | {"verified": True}


@router.get("/models", response_model=ModelListResponse)
def list_models(
    request: Request,
    registry: RegistryDep,
    engine: Annotated[EngineFilter | None, Query()] = None,
) -> ModelListResponse:
    return ModelListResponse(
        request_id=request_id_of(request),
        models=[ModelSummary.model_validate(_public(m)) for m in registry.list_models(engine)],
    )


@router.get("/models/{model_id}", response_model=ModelDetailResponse)
def get_model(request: Request, model_id: str, registry: RegistryDep) -> ModelDetailResponse:
    manifest = registry.get_model(model_id)
    if manifest is None:
        raise AppError(404, "model_not_found", "No verified model with that id.")
    return ModelDetailResponse(
        request_id=request_id_of(request),
        model=ModelDetail.model_validate(_public(manifest)),
    )
