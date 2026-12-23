"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.inference.vision_onnx import BloodMnistOnnxEngine
from app.registry import ModelRegistry

log = structlog.get_logger("main")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_logs=settings.app_env != "development")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Must not crash when the registry is empty or the database is unreachable.
        registry = ModelRegistry(
            settings.model_registry_dir, settings.model_artifacts_dir, settings.schema_path
        )
        try:
            registry.reload()
        except Exception as exc:  # defensive: registry.reload() is not expected to raise
            log.error("registry_load_failed", exc_type=type(exc).__name__)
        app.state.registry = registry
        app.state.settings = settings
        log.info(
            "startup",
            env=settings.app_env,
            models_loaded=registry.loaded_count,
            manifests_invalid=registry.invalid_count,
        )
        yield

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.bloodmnist_engine = BloodMnistOnnxEngine()
    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
