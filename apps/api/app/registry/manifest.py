"""Manifest schema validation, safe path resolution, and streaming SHA-256."""

import hashlib
import hmac
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from jsonschema import Draft202012Validator

SHA256_CHUNK_BYTES = 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024


def load_validator(schema_path: Path) -> Any:
    """Load and self-check the manifest JSON Schema (Draft 2020-12)."""
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def first_schema_error(validator: Any, data: Any) -> str | None:
    """Return a value-free description of the first schema error, or None if valid."""
    error = next(
        iter(sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))), None
    )
    if error is None:
        return None
    location = ".".join(str(p) for p in error.absolute_path) or "<root>"
    return f"{location} ({error.validator})"


def is_absolute_like(raw: str) -> bool:
    """True for any absolute form on any OS (POSIX, Windows drive, UNC, rooted)."""
    return (
        PurePosixPath(raw).is_absolute()
        or PureWindowsPath(raw).is_absolute()
        or bool(PureWindowsPath(raw).drive)
        or raw.startswith(("/", "\\"))
    )


def resolve_under(base: Path, raw: str) -> Path | None:
    """Resolve `raw` strictly inside `base`; return None if it escapes or is malformed."""
    if not raw or is_absolute_like(raw):
        return None
    try:
        base_resolved = base.resolve()
        candidate = (base_resolved / raw).resolve()
    except (OSError, ValueError):
        return None
    return candidate if candidate.is_relative_to(base_resolved) else None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(SHA256_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checksum_matches(path: Path, expected_hex: str) -> bool:
    return hmac.compare_digest(sha256_file(path), expected_hex.lower())


def verify_artifacts(manifest: dict[str, Any], artifacts_dir: Path) -> str | None:
    """Verify artifact (and optional preprocessor). Return a failure reason code or None."""
    artifact = resolve_under(artifacts_dir, str(manifest["artifact_path"]))
    if artifact is None:
        return "artifact_path_rejected"
    if not artifact.is_file():
        return "artifact_missing"
    if not checksum_matches(artifact, str(manifest["artifact_sha256"])):
        return "artifact_checksum_mismatch"

    preprocessor_raw = manifest.get("preprocessor_path")
    if preprocessor_raw is not None:
        expected = manifest.get("preprocessor_sha256")
        if not expected:
            return "preprocessor_checksum_missing"
        preprocessor = resolve_under(artifacts_dir, str(preprocessor_raw))
        if preprocessor is None:
            return "preprocessor_path_rejected"
        if not preprocessor.is_file():
            return "preprocessor_missing"
        if not checksum_matches(preprocessor, str(expected)):
            return "preprocessor_checksum_mismatch"
    return None
