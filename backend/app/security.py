import hmac

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


class AdminTokenMiddleware(BaseHTTPMiddleware):
    """Protect API routes with a deployment-provided bearer token."""

    def __init__(self, app, token: str) -> None:
        super().__init__(app)
        self.token = token

    def token_matches(self, authorization: str) -> bool:
        return hmac.compare_digest(authorization, f"Bearer {self.token}")

    async def dispatch(self, request: Request, call_next):
        if self.token and request.method != "OPTIONS" and request.url.path.startswith("/api/"):
            supplied = request.headers.get("authorization", "")
            if not self.token_matches(supplied):
                return JSONResponse({"detail": "Authentication required"}, status_code=401)
        return await call_next(request)
