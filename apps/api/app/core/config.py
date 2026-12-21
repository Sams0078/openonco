"""Application settings loaded from environment / `.env` (pydantic-settings)."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# apps/api/app/core/config.py -> parents: core, app, api, apps, <repo root>
REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_PATH = REPO_ROOT / "models" / "manifest.schema.json"

REQUIRED_DB_SCHEME = "postgresql+psycopg://"


class Settings(BaseSettings):
    """Runtime settings. Never log or echo `database_url`."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # Prevent validation errors from echoing DATABASE_URL (it may contain a password).
        hide_input_in_errors=True,
    )

    app_env: str = "development"
    app_name: str = "OpenOnco API"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://openonco:CHANGE_ME@localhost:5432/openonco"
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )
    model_registry_dir: Path = REPO_ROOT / "models" / "registry"
    model_artifacts_dir: Path = REPO_ROOT / "models" / "artifacts"
    max_image_upload_mb: int = Field(default=10, gt=0)
    log_level: str = "INFO"

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: Any) -> Any:
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            if text.startswith("["):
                parsed = json.loads(text)
                if not isinstance(parsed, list):
                    raise ValueError("ALLOWED_ORIGINS JSON value must be a list")
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [part.strip() for part in text.split(",") if part.strip()]
        return value

    @field_validator("database_url")
    @classmethod
    def _require_psycopg_scheme(cls, value: str) -> str:
        if not value.startswith(REQUIRED_DB_SCHEME):
            raise ValueError(
                f"DATABASE_URL must start with '{REQUIRED_DB_SCHEME}' (SQLAlchemy 2.x + psycopg v3)"
            )
        return value

    @field_validator("model_registry_dir", "model_artifacts_dir")
    @classmethod
    def _anchor_to_repo_root(cls, value: Path) -> Path:
        return value if value.is_absolute() else REPO_ROOT / value

    @property
    def schema_path(self) -> Path:
        return SCHEMA_PATH


@lru_cache
def get_settings() -> Settings:
    return Settings()
