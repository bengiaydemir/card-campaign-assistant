"""Security headers on every response (OWASP Secure Headers Project, API profile).

A pure ASGI middleware rather than Starlette's ``BaseHTTPMiddleware``: it only touches the
response start message, so it works with streaming responses and adds no per-request task.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# JSON API responses are never rendered as documents, so the strictest policy applies.
API_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",  # no MIME sniffing of JSON into HTML/JS
    "X-Frame-Options": "DENY",  # legacy clickjacking protection
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    # Responses may carry personal data (cards owned, spending): no shared/browser caching.
    "Cache-Control": "no-store",
}

# Interactive docs (development only) load Swagger UI from a CDN and run inline scripts,
# so they get every header except the strict CSP.
DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/openapi.json"})

# Only meaningful over HTTPS; sent in production, where TLS terminates at the proxy.
HSTS_VALUE = "max-age=63072000; includeSubDomains"


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, hsts: bool = False) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_docs = scope["path"] in DOCS_PATHS

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in API_HEADERS.items():
                    if is_docs and name == "Content-Security-Policy":
                        continue
                    headers.setdefault(name, value)
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", HSTS_VALUE)
            await send(message)

        await self.app(scope, receive, send_with_headers)
