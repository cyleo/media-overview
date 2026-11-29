"""Optional built-in password (HTTP Basic) for deployments without an auth proxy.

Off unless APP_PASSWORD is set. The Paperless webhook keeps its own token and the
health check stays open for container probes; everything else needs the password.
"""

import base64
import hmac
import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

OPEN_PATHS = {"/", "/api/sync/webhook"}


def _authorized(header: str, user: str, password: str) -> bool:
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        given_user, _, given_password = base64.b64decode(encoded).decode().partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    # bytes: compare_digest raises on non-ASCII str, which made every request a 500 for a password like "pässword"
    return hmac.compare_digest(given_user.encode(), user.encode()) & hmac.compare_digest(
        given_password.encode(), password.encode()
    )


class PasswordMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        password = os.environ.get("APP_PASSWORD", "")
        if not password or request.url.path in OPEN_PATHS:
            return await call_next(request)
        user = os.environ.get("APP_USER", "admin")
        if _authorized(request.headers.get("authorization", ""), user, password):
            return await call_next(request)
        return Response(
            "Authentication required", status_code=401, headers={"WWW-Authenticate": 'Basic realm="Media Overview"'}
        )
