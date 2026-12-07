import logging
from typing import Any

import redis
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("portal.errors")


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message_ne: str,
        message_en: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message_en)
        self.status_code = status_code
        self.code = code
        self.message_ne = message_ne
        self.message_en = message_en
        self.details = details
        self.headers = headers


def unauthorized(
    code: str = "unauthorized",
    message_ne: str = "प्रमाणीकरण आवश्यक छ वा अमान्य छ।",
    message_en: str = "Authentication is required or invalid.",
) -> AppError:
    return AppError(401, code, message_ne, message_en, headers={"WWW-Authenticate": "Bearer"})


def forbidden() -> AppError:
    return AppError(403, "forbidden", "यो कार्यको अनुमति छैन।", "You do not have permission for this action.")


def conflict(code: str, message_ne: str, message_en: str) -> AppError:
    return AppError(409, code, message_ne, message_en)


def _json(
    request: Request,
    status_code: int,
    code: str,
    message_ne: str,
    message_en: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = {
        "error": {
            "code": code,
            "message_ne": message_ne,
            "message_en": message_en,
            "details": details,
            "request_id": getattr(request.state, "request_id", None),
        }
    }
    return JSONResponse(status_code=status_code, content=body, headers=headers)


_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    429: "too_many_requests",
}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return _json(request, exc.status_code, exc.code, exc.message_ne, exc.message_en,
                     exc.details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # जानाजान "input" र "ctx" फर्काइँदैन: पासवर्ड जस्ता मान चुहिन नदिन।
        details = [
            {
                "field": ".".join(str(p) for p in err["loc"] if p != "body"),
                "message": err["msg"],
                "type": err["type"],
            }
            for err in exc.errors()
        ]
        return _json(request, 422, "validation_error", "पठाइएको विवरण मान्य छैन।",
                     "The submitted data is invalid.", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "http_error")
        messages = {
            404: ("अनुरोध गरिएको स्रोत फेला परेन।", "Resource not found."),
            405: ("यो Method अनुमति छैन।", "Method not allowed."),
        }
        ne, en = messages.get(exc.status_code, ("अनुरोध पूरा हुन सकेन।", "The request could not be completed."))
        return _json(request, exc.status_code, code, ne, en, None, dict(exc.headers or {}) or None)

    @app.exception_handler(redis.RedisError)
    async def _redis_error(request: Request, exc: redis.RedisError) -> JSONResponse:
        logger.error("Redis त्रुटि: %s", exc.__class__.__name__)
        return _json(request, 503, "service_unavailable",
                     "सेवा अस्थायी रूपमा उपलब्ध छैन। केही समयपछि प्रयास गर्नुहोस्।",
                     "Service temporarily unavailable. Please retry shortly.")

    @app.exception_handler(OperationalError)
    async def _db_error(request: Request, exc: OperationalError) -> JSONResponse:
        logger.error("Database त्रुटि: %s", exc.__class__.__name__)
        return _json(request, 503, "service_unavailable",
                     "सेवा अस्थायी रूपमा उपलब्ध छैन। केही समयपछि प्रयास गर्नुहोस्।",
                     "Service temporarily unavailable. Please retry shortly.")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("अप्रत्याशित त्रुटि (request_id=%s)", getattr(request.state, "request_id", None))
        return _json(request, 500, "internal_error", "आन्तरिक त्रुटि भयो।", "Internal server error.")
