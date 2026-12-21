"""Read-only model registry. Unverified manifests are never served (fail closed)."""

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

from app.registry.manifest import (
    MAX_MANIFEST_BYTES,
    first_schema_error,
    load_validator,
    verify_artifacts,
)

log = structlog.get_logger("registry")


@dataclass(frozen=True)
class _Entry:
    manifest_file: str
    manifest: dict[str, Any] | None
    reason: str | None  # None means verified


class ModelRegistry:
    def __init__(self, registry_dir: Path, artifacts_dir: Path, schema_path: Path) -> None:
        self._registry_dir = registry_dir
        self._artifacts_dir = artifacts_dir
        self._schema_path = schema_path
        self._entries: list[_Entry] = []

    # -- loading -----------------------------------------------------------------------------
    def reload(self) -> None:
        """Rescan manifests. Never raises: any failure results in an empty/invalid registry."""
        try:
            validator = load_validator(self._schema_path)
        except Exception as exc:
            log.error("registry_schema_unavailable", exc_type=type(exc).__name__)
            self._entries = []
            return

        entries: list[_Entry] = []
        if self._registry_dir.is_dir():
            for path in sorted(self._registry_dir.rglob("*.manifest.json")):
                if path.is_file():
                    entries.append(self._check_manifest(path, validator))

        # Ambiguous model_id: fail closed for every manifest claiming it.
        counts: dict[str, int] = {}
        for entry in entries:
            if entry.reason is None and entry.manifest is not None:
                counts[entry.manifest["model_id"]] = counts.get(entry.manifest["model_id"], 0) + 1
        entries = [
            _Entry(e.manifest_file, None, "duplicate_model_id")
            if e.manifest is not None and e.reason is None and counts[e.manifest["model_id"]] > 1
            else e
            for e in entries
        ]

        self._entries = entries
        for entry in entries:
            if entry.reason is not None:
                log.warning("manifest_rejected", manifest=entry.manifest_file, reason=entry.reason)

    def _check_manifest(self, path: Path, validator: Any) -> _Entry:
        name = path.relative_to(self._registry_dir).as_posix()
        try:
            if path.stat().st_size > MAX_MANIFEST_BYTES:
                return _Entry(name, None, "manifest_too_large")
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _Entry(name, None, "manifest_unreadable")

        if not isinstance(data, dict):
            return _Entry(name, None, "schema_invalid")
        schema_error = first_schema_error(validator, data)
        if schema_error is not None:
            log.warning("manifest_schema_invalid", manifest=name, at=schema_error)
            return _Entry(name, None, "schema_invalid")

        reason = verify_artifacts(data, self._artifacts_dir)
        return _Entry(name, None if reason else data, reason)

    # -- read-only API -----------------------------------------------------------------------
    @property
    def loaded_count(self) -> int:
        return sum(1 for e in self._entries if e.reason is None)

    @property
    def invalid_count(self) -> int:
        return sum(1 for e in self._entries if e.reason is not None)

    def invalid_records(self) -> list[tuple[str, str]]:
        """(manifest file, reason code) for diagnostics; never includes artifact paths."""
        return [(e.manifest_file, e.reason) for e in self._entries if e.reason is not None]

    def list_models(self, engine: str | None = None) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(e.manifest)
            for e in self._entries
            if e.manifest is not None and (engine is None or e.manifest["engine"] == engine)
        ]

    def get_model(self, model_id: str) -> dict[str, Any] | None:
        for e in self._entries:
            if e.manifest is not None and e.manifest["model_id"] == model_id:
                return copy.deepcopy(e.manifest)
        return None
