import json
from pathlib import Path

import pytest

from app.core.config import SCHEMA_PATH
from app.registry import ModelRegistry


def _registry(dirs: tuple[Path, Path]) -> ModelRegistry:
    registry_dir, artifacts_dir = dirs
    reg = ModelRegistry(registry_dir, artifacts_dir, SCHEMA_PATH)
    reg.reload()
    return reg


def test_schema_path_resolves_from_repo_root() -> None:
    assert SCHEMA_PATH.is_file()


def test_empty_registry_dir_returns_empty(dirs: tuple[Path, Path]) -> None:
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert (reg.loaded_count, reg.invalid_count) == (0, 0)


def test_missing_registry_dir_returns_empty(tmp_path: Path) -> None:
    reg = ModelRegistry(tmp_path / "nope", tmp_path / "nope2", SCHEMA_PATH)
    reg.reload()
    assert reg.list_models() == []


def test_valid_manifest_is_loaded(dirs: tuple[Path, Path], write_model) -> None:  # type: ignore[no-untyped-def]
    manifest = write_model()
    reg = _registry(dirs)
    assert reg.loaded_count == 1
    assert [m["model_id"] for m in reg.list_models()] == [manifest["model_id"]]
    assert reg.get_model(manifest["model_id"]) is not None


def test_engine_filter(dirs: tuple[Path, Path], write_model) -> None:  # type: ignore[no-untyped-def]
    write_model("a", "hematology")
    write_model("b", "vision")
    reg = _registry(dirs)
    assert len(reg.list_models()) == 2
    assert [m["engine"] for m in reg.list_models("vision")] == ["vision"]
    assert reg.list_models("multimodal") == []


def test_missing_artifact_fails_closed(dirs: tuple[Path, Path], write_model) -> None:  # type: ignore[no-untyped-def]
    write_model()
    (dirs[1] / "hematology" / "alpha.bin").unlink()
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert reg.invalid_count == 1
    assert reg.invalid_records()[0][1] == "artifact_missing"


def test_one_byte_tamper_fails_sha256(dirs: tuple[Path, Path], write_model) -> None:  # type: ignore[no-untyped-def]
    write_model(content=b"abcdef")
    (dirs[1] / "hematology" / "alpha.bin").write_bytes(b"abcdeg")
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert reg.invalid_records()[0][1] == "artifact_checksum_mismatch"


def test_schema_invalid_manifest_rejected(dirs: tuple[Path, Path], write_model) -> None:  # type: ignore[no-untyped-def]
    write_model()
    path = dirs[0] / "hematology" / "alpha" / "v0.1.0.manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["limitations"]
    path.write_text(json.dumps(data), encoding="utf-8")
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert reg.invalid_records()[0][1] == "schema_invalid"


def test_malformed_json_rejected(dirs: tuple[Path, Path]) -> None:
    (dirs[0] / "broken.manifest.json").write_text("{not json", encoding="utf-8")
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert reg.invalid_records()[0][1] == "manifest_unreadable"


@pytest.mark.parametrize("kind", ["relative_traversal", "absolute"])
def test_path_traversal_rejected(
    dirs: tuple[Path, Path],
    write_model,  # type: ignore[no-untyped-def]
    tmp_path: Path,
    kind: str,
) -> None:
    import hashlib

    secret = tmp_path / "secret.bin"  # outside artifacts dir, with a *matching* checksum
    secret.write_bytes(b"top secret")
    digest = hashlib.sha256(b"top secret").hexdigest()
    path = "../secret.bin" if kind == "relative_traversal" else str(secret)
    write_model(artifact_path=path, artifact_sha256=digest)
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert reg.invalid_records()[0][1] == "artifact_path_rejected"


def test_duplicate_model_id_fails_closed(dirs: tuple[Path, Path], write_model) -> None:  # type: ignore[no-untyped-def]
    write_model("a")
    write_model("b", model_id="hematology-a-v0.1.0")
    reg = _registry(dirs)
    assert reg.list_models() == []
    assert reg.invalid_count == 2
