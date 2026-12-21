import hashlib
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ClientFactory = Callable[..., TestClient]


def test_500_does_not_leak_traceback_or_secrets(app: FastAPI, client: ClientFactory) -> None:
    def boom() -> None:
        raise RuntimeError("postgresql+psycopg://u:hunter2@db.internal/openonco C:\\secret\\path")

    app.add_api_route("/boom", boom)
    with client() as c:
        r = c.get("/boom")
    text = r.text
    assert r.status_code == 500
    for needle in ("hunter2", "Traceback", "postgresql", "secret", "db.internal", "RuntimeError"):
        assert needle not in text


def test_cors_rejects_disallowed_origin_and_allows_configured(client: ClientFactory) -> None:
    with client() as c:
        bad = c.get("/api/v1/health", headers={"Origin": "http://evil.test"})
        good = c.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
        preflight = c.options(
            "/api/v1/health",
            headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "GET"},
        )
    assert "access-control-allow-origin" not in bad.headers
    assert good.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers


def test_traversal_manifest_is_never_served(
    client: ClientFactory,
    write_model,  # type: ignore[no-untyped-def]
    tmp_path: Path,
) -> None:
    secret = tmp_path / "secret.bin"
    secret.write_bytes(b"x")
    m = write_model(artifact_path="../secret.bin", artifact_sha256=hashlib.sha256(b"x").hexdigest())
    with client() as c:
        assert c.get("/api/v1/models").json()["models"] == []
        assert c.get(f"/api/v1/models/{m['model_id']}").status_code == 404
        assert c.get("/api/v1/health").json()["registry"]["invalid_manifests"] == 1
