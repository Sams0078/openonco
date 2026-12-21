"""Shared fixtures. All manifests/artifacts live under pytest's tmp_path only."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_db_ping
from app.core.config import Settings
from app.main import create_app

ManifestFactory = Callable[..., dict[str, Any]]


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    registry = tmp_path / "registry"
    artifacts = tmp_path / "artifacts"
    registry.mkdir()
    artifacts.mkdir()
    return registry, artifacts


@pytest.fixture
def settings(dirs: tuple[Path, Path]) -> Settings:
    registry, artifacts = dirs
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        model_registry_dir=registry,
        model_artifacts_dir=artifacts,
        allowed_origins=["http://localhost:3000"],
    )


@pytest.fixture
def write_model(dirs: tuple[Path, Path]) -> ManifestFactory:
    """Write an artifact + manifest into tmp dirs. Returns the manifest dict."""
    registry, artifacts = dirs

    def _write(
        name: str = "alpha",
        engine: str = "hematology",
        content: bytes = b"synthetic test artifact",
        **overrides: Any,
    ) -> dict[str, Any]:
        rel = f"{engine}/{name}.bin"
        artifact = artifacts / rel
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_bytes(content)
        manifest: dict[str, Any] = {
            "schema_version": "1.0.0",
            "model_id": f"{engine}-{name}-v0.1.0",
            "model_key": f"{engine}-{name}",
            "engine": engine,
            "version": "0.1.0",
            "status": "experimental",
            "artifact_path": rel,
            "artifact_sha256": hashlib.sha256(content).hexdigest(),
            "framework": "scikit-learn (test fixture)",
            "dataset_reference": {
                "name": "synthetic-test-fixture",
                "source_url": "https://example.org/fixture",
                "license": "n/a (test fixture)",
                "license_verified": False,
                "split_id": "fixture-split",
                "dataset_sha256": "0" * 64,
            },
            "training_configuration": {
                "config_path": "configs/experiments/fixture.yaml",
                "config_sha256": "0" * 64,
                "seed": 0,
                "git_commit_sha": "0" * 7,
            },
            "evaluation_metrics": {"baseline_reference": "none (test fixture)"},
            "intended_use": "Unit-test fixture; not a real model.",
            "limitations": ["Test fixture only."],
            "created_at": "2026-01-01T00:00:00Z",
        }
        manifest.update(overrides)
        target = registry / engine / name / "v0.1.0.manifest.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    return _write


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    application = create_app(settings)
    application.dependency_overrides[get_db_ping] = lambda: lambda: True
    return application


@pytest.fixture
def client(app: FastAPI) -> Callable[[], TestClient]:
    """Factory so tests can write manifests *before* the lifespan loads the registry."""

    def _make() -> TestClient:
        return TestClient(app, raise_server_exceptions=False)

    return _make
