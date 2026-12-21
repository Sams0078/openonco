from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ApiResponse(BaseModel):
    request_id: str
    research_only: Literal[True] = True


class DatabaseStatus(BaseModel):
    status: Literal["ok"]


class RegistryStatus(BaseModel):
    loaded_models: int
    invalid_manifests: int


class HealthResponse(ApiResponse):
    status: Literal["ok"]
    app_name: str
    database: DatabaseStatus
    registry: RegistryStatus


class ModelSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model_id: str
    model_key: str
    engine: Literal["hematology", "vision", "multimodal"]
    version: str
    status: Literal["experimental", "candidate", "active", "deprecated"]
    framework: str
    artifact_sha256: str
    intended_use: str
    created_at: str
    verified: Literal[True] = True


class ModelDetail(ModelSummary):
    dataset_reference: dict[str, Any]
    training_configuration: dict[str, Any]
    evaluation_metrics: dict[str, Any]
    limitations: list[str]
    model_card_path: str | None = None
    notes: str | None = None


class ModelListResponse(ApiResponse):
    models: list[ModelSummary]


class ModelDetailResponse(ApiResponse):
    model: ModelDetail
