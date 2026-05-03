"""
API key authentication middleware.

Expects the key in the X-API-Key header. Returns HTTP 401 on
missing key and HTTP 403 on invalid key so clients can distinguish
the two failure modes.
"""

from __future__ import annotations

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings

_EXEMPT_PATHS = {"/", "/ui", "/health", "/docs", "/openapi.json", "/redoc"}
_EXEMPT_PREFIXES = ("/static/",)


class APIKeyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in _EXEMPT_PATHS or any(path.startswith(p) for p in _EXEMPT_PREFIXES):
            return await call_next(request)

        api_key = request.headers.get("X-API-Key")
        if not api_key:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "X-API-Key header is required."},
            )

        settings = get_settings()
        if api_key not in settings.api_keys_set:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Invalid API key."},
            )

        return await call_next(request)
