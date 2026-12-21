"""Typed application errors and the standard error envelope.

Error envelope (all non-2xx responses)::

    {
      "request_id": "<id>",
      "research_only": true,
      "error": {"code": "<machine_code>", "message": "<safe text>", "details": [...] | null}
    }
"""

from http import HTTPStatus
from typing import Any, cast
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = structlog.get_logger("errors")

_STATUS_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    503: "service_unavailable",
}


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def request_id_of(request: Request) -> str:
    return str(getattr(request.state, "request_id", None) or uuid4())


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    request_id = request_id_of(request)
    return JSONResponse(
        status_code=status_code,
        content={
            "request_id": request_id,
            "research_only": True,
            "error": {"code": code, "message": message, "details": details},
        },
        headers={"X-Request-ID": request_id},
    )


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    err = cast(AppError, exc)
    return error_response(request, err.status_code, err.code, err.message, err.details)


async def _http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    http_exc = cast(StarletteHTTPException, exc)
    status = http_exc.status_code
    code = _STATUS_CODES.get(status, "http_error")
    message = http_exc.detail if isinstance(http_exc.detail, str) else HTTPStatus(status).phrase
    return error_response(request, status, code, message)


async def _validation_handler(request: Request, exc: Exception) -> JSONResponse:
    val_exc = cast(RequestValidationError, exc)
    # Only location/message/type: never echo submitted values.
    details = [
        {"loc": [str(p) for p in e.get("loc", ())], "msg": e.get("msg"), "type": e.get("type")}
        for e in val_exc.errors()
    ]
    return error_response(request, 422, "validation_error", "Request validation failed.", details)


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    # Log only the exception class: messages may embed paths or connection strings.
    log.error("unhandled_exception", exc_type=type(exc).__name__, request_id=request_id_of(request))
    return error_response(request, 500, "internal_error", "Internal server error.")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
