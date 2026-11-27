"""Cross-cutting HTTP middleware: request ids, logging, security headers."""

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings

access_logger = logging.getLogger("yumgo.access")

#: Paths that are noise in an access log.
_QUIET_PATHS = {"/api/health", "/api/health/ready"}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Tags every request with an id and logs how it went.

    The id is echoed in the `X-Request-ID` response header and included in
    error responses, so a user reporting "it failed" can hand over one string
    that finds the exact log line.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Honour an id from the edge proxy so a request can be followed across
        # nginx and the application.
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id

        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - started) * 1000
            access_logger.exception(
                "request failed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": round(duration_ms, 2),
                },
            )
            raise

        duration_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id

        limit_state = getattr(request.state, "rate_limit", None)
        if limit_state:
            limit, remaining, _ = limit_state
            response.headers["X-RateLimit-Limit"] = str(limit)
            response.headers["X-RateLimit-Remaining"] = str(remaining)

        if request.url.path not in _QUIET_PATHS:
            access_logger.info(
                "%s %s %s %.1fms",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round(duration_ms, 2),
                    "user_id": getattr(request.state, "user_id", None),
                },
            )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Sets the headers a browser needs to defend the app on our behalf."""

    def __init__(self, app, csp: str | None = None):
        super().__init__(app)
        self.csp = csp or self._default_csp()

    @staticmethod
    def _default_csp() -> str:
        # The API serves JSON and user-uploaded images, never HTML documents,
        # so it can afford the strictest possible policy. The SPA's own CSP is
        # set by nginx, where the served assets are known.
        return (
            "default-src 'none'; "
            "img-src 'self' data:; "
            "frame-ancestors 'none'; "
            "base-uri 'none'; "
            "form-action 'none'"
        )

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)

        # Swagger needs to load its own CSS/JS and render a document, so the
        # API-wide "default-src 'none'" would break it.
        is_docs = request.url.path.startswith("/api/docs") or request.url.path.endswith(
            "/openapi.json"
        )
        if not is_docs:
            response.headers.setdefault("Content-Security-Policy", self.csp)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()",
        )
        # Do not let a shared cache hold an authenticated API response.
        response.headers.setdefault("Cache-Control", "no-store")

        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains; preload",
            )
        return response
