import sys
import types

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.inference.base import ModelInfo, PredictionEnvelope, select_device


def _fake_torch(monkeypatch: pytest.MonkeyPatch, cuda: bool) -> None:
    fake = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: cuda))
    monkeypatch.setitem(sys.modules, "torch", fake)


def test_select_device(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_torch(monkeypatch, True)
    assert select_device() == "cuda"
    _fake_torch(monkeypatch, False)
    assert select_device() == "cpu"


def test_research_only_cannot_be_false() -> None:
    info = ModelInfo(
        model_id="m",
        model_key="k",
        engine="hematology",
        version="0.1.0",
        status="experimental",
        artifact_sha256="0" * 64,
    )
    with pytest.raises(ValidationError):
        PredictionEnvelope(
            request_id="r",
            research_only=False,  # type: ignore[arg-type]
            engine="hematology",
            status="completed",
            model=info,
        )


def test_settings_reject_bare_postgresql_scheme_without_leaking_url() -> None:
    url = "postgresql://user:s3cret-pw@localhost/db"
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, database_url=url)  # type: ignore[call-arg]
    assert "s3cret-pw" not in str(excinfo.value)


def test_settings_origin_parsing() -> None:
    csv = Settings(_env_file=None, allowed_origins="http://a.test, http://b.test")  # type: ignore[call-arg,arg-type]
    js = Settings(_env_file=None, allowed_origins='["http://a.test"]')  # type: ignore[call-arg,arg-type]
    assert csv.allowed_origins == ["http://a.test", "http://b.test"]
    assert js.allowed_origins == ["http://a.test"]
