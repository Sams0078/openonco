"""Pure-ASGI request-id + redacted access-log middleware."""

import re
import time
import uuid
from typing import Any

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{8,64}")
log = structlog.get_logger("access")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get("x-request-id")
        request_id = (
            incoming if incoming and _VALID_REQUEST_ID.fullmatch(incoming) else str(uuid.uuid4())
        )
        scope.setdefault("state", {})["request_id"] = request_id

        started = time.perf_counter()
        status: dict[str, Any] = {"code": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # Method, path (no query string), status, latency, request id only.
            log.info(
                "request",
                method=scope["method"],
                path=scope["path"],
                status=status["code"],
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
                request_id=request_id,
            )
