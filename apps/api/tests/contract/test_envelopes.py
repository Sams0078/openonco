from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient

ClientFactory = Callable[..., TestClient]


def _assert_envelope(response, expect_error: bool) -> None:  # type: ignore[no-untyped-def]
    body = response.json()
    assert body["research_only"] is True
    assert body["request_id"]
    assert response.headers["X-Request-ID"] == body["request_id"]
    assert ("error" in body) is expect_error
    if expect_error:
        assert set(body["error"]) == {"code", "message", "details"}


def test_success_envelopes(client: ClientFactory) -> None:
    with client() as c:
        _assert_envelope(c.get("/api/v1/health"), False)
        _assert_envelope(c.get("/api/v1/models"), False)


def test_error_envelopes(client: ClientFactory) -> None:
    with client() as c:
        r404 = c.get("/api/v1/models/nope")
        r422 = c.get("/api/v1/models", params={"engine": "bogus"})
        route404 = c.get("/api/v1/not-a-route")
    assert r404.status_code == 404 and route404.status_code == 404 and r422.status_code == 422
    for r in (r404, r422, route404):
        _assert_envelope(r, True)


def test_unhandled_500_envelope(app: FastAPI, client: ClientFactory) -> None:
    def boom() -> None:
        raise RuntimeError("kaboom")

    app.add_api_route("/boom", boom)
    with client() as c:
        r = c.get("/boom")
    assert r.status_code == 500
    _assert_envelope(r, True)
    assert r.json()["error"]["code"] == "internal_error"


def test_request_id_preserved_and_sanitized(client: ClientFactory) -> None:
    with client() as c:
        kept = c.get("/api/v1/models", headers={"X-Request-ID": "abc-12345_xyz"})
        replaced = c.get("/api/v1/models", headers={"X-Request-ID": "bad id with spaces!"})
    assert kept.headers["X-Request-ID"] == "abc-12345_xyz"
    assert replaced.headers["X-Request-ID"] != "bad id with spaces!"
    assert len(replaced.headers["X-Request-ID"]) >= 8
