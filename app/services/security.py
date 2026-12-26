"""Production security middleware: proxy-aware rate limiting, payload size caps, and CORS config.

Zero external runtime dependencies required (also pairs cleanly with ``slowapi`` when installed).
All limits are configurable via environment variables so offline tests remain fast and deterministic.
"""
from __future__ import annotations

from collections import deque
import asyncio
import json
import math
import os
import threading
import time
from typing import Iterable

from starlette.types import ASGIApp, Message, Receive, Scope, Send


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def get_client_ip_from_headers(
    headers: dict[str, str],
    direct_host: str = "",
    *,
    trust_proxy: bool | None = None,
) -> str:
    """Resolve client IP safely, honoring X-Forwarded-For / X-Real-IP when TRUST_PROXY_HEADERS is enabled."""
    use_proxy = _env_bool("TRUST_PROXY_HEADERS", False) if trust_proxy is None else bool(trust_proxy)
    if use_proxy:
        xff = (headers.get("x-forwarded-for") or "").strip()
        if xff:
            first_hop = xff.split(",", 1)[0].strip()
            if first_hop:
                return first_hop[:64]
        xri = (headers.get("x-real-ip") or "").strip()
        if xri:
            return xri[:64]
    return (direct_host or "unknown").strip()[:64] or "unknown"


# Thread-safe sliding-window store keyed by (bucket_name, client_ip)
_RL_LOCK = threading.Lock()
_RL_WINDOWS: dict[tuple[str, str], deque[float]] = {}

_EXEMPT_PREFIXES = ("/static/", "/cde/assets/")
_EXEMPT_PATHS = {"/health", "/api/health", "/metrics", "/favicon.ico"}


def reset_rate_limits() -> None:
    """Clear all in-memory rate-limit windows (useful for isolated tests)."""
    with _RL_LOCK:
        _RL_WINDOWS.clear()


def _classify_rate_limit(path: str, method: str) -> tuple[str, int, int]:
    """Return (bucket_name, limit_per_window, window_seconds) for a request path."""
    m = method.upper()
    if path in {
        "/api/auth/login",
        "/api/auth/signup",
        "/api/auth/forgot-password",
        "/api/auth/reset-password",
        "/api/auth/verify-email",
        "/api/auth/resend-verification",
    } and m == "POST":
        return "auth", _env_int("RATE_LIMIT_AUTH_PER_MIN", 20), 60

    if path.startswith("/api/email/") and m in {"POST", "PUT", "PATCH", "DELETE"} and (
        "/send" in path or "/generate" in path or "/worker/process" in path
    ):
        return "outreach", _env_int("RATE_LIMIT_OUTREACH_PER_MIN", 30), 60

    return "global", _env_int("RATE_LIMIT_GLOBAL_PER_MIN", 120), 60


def check_sliding_window(bucket: str, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int, int]:
    """Record a hit and return (allowed, remaining, retry_after_seconds)."""
    now = time.monotonic()
    cutoff = now - window_seconds
    wk = (bucket, key)
    with _RL_LOCK:
        dq = _RL_WINDOWS.get(wk)
        if dq is None:
            dq = deque()
            _RL_WINDOWS[wk] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(math.ceil(window_seconds - (now - dq[0]))))
            return False, 0, retry_after
        dq.append(now)
        remaining = max(0, limit - len(dq))
        # Periodic light eviction to prevent unbounded memory growth
        if len(_RL_WINDOWS) > 10000:
            stale = [k for k, v in _RL_WINDOWS.items() if not v or v[-1] <= cutoff]
            for k in stale[:2000]:
                _RL_WINDOWS.pop(k, None)
        return True, remaining, 0


class ProxyAwareRateLimitMiddleware:
    """Global ASGI per-IP sliding-window rate limiter with Retry-After headers."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not _env_bool("RATE_LIMIT_ENABLED", True):
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in _EXEMPT_PATHS or any(path.startswith(p) for p in _EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return

        headers_in = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        client_tuple = scope.get("client")
        direct_host = client_tuple[0] if client_tuple else ""
        ip = get_client_ip_from_headers(headers_in, direct_host)
        method = scope.get("method", "GET")

        bucket, limit, window = _classify_rate_limit(path, method)
        allowed, remaining, retry_after = check_sliding_window(bucket, ip, limit, window)

        if not allowed:
            body = json.dumps({
                "detail": {
                    "code": "rate_limit_exceeded",
                    "message": f"Rate limit exceeded ({limit} requests per {window}s for {bucket}). Please retry shortly.",
                    "bucket": bucket,
                    "limit": limit,
                    "retry_after": retry_after,
                }
            }).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("latin1")),
                    (b"retry-after", str(retry_after).encode("latin1")),
                    (b"x-ratelimit-limit", str(limit).encode("latin1")),
                    (b"x-ratelimit-remaining", b"0"),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                resp_headers = list(message.get("headers", []))
                resp_headers.append((b"x-ratelimit-limit", str(limit).encode("latin1")))
                resp_headers.append((b"x-ratelimit-remaining", str(remaining).encode("latin1")))
                message["headers"] = resp_headers
            await send(message)

        await self.app(scope, receive, send_wrapper)


class PayloadSizeLimitMiddleware:
    """Enforce a maximum HTTP request body size via both Content-Length and streamed byte counting."""

    def __init__(self, app: ASGIApp):
        self.app = app

    @staticmethod
    def _max_bytes() -> int:
        return _env_int("MAX_REQUEST_BODY_BYTES", 5 * 1024 * 1024, minimum=1024)

    @staticmethod
    async def _send_413(send: Send, max_bytes: int) -> None:
        body = json.dumps({
            "detail": {
                "code": "payload_too_large",
                "message": f"Request body exceeds maximum allowed size of {max_bytes} bytes.",
                "max_bytes": max_bytes,
            }
        }).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("latin1")),
            ],
        })
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        if method in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return

        max_bytes = self._max_bytes()
        headers_in = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        cl_raw = (headers_in.get("content-length") or "").strip()
        if cl_raw:
            try:
                if int(cl_raw) > max_bytes:
                    await self._send_413(send, max_bytes)
                    return
            except ValueError:
                pass

        # Pre-read streamed body up to max_bytes + 1 so chunked or mislabeled bodies are rejected safely
        chunks: list[bytes] = []
        total = 0
        more_body = True
        while more_body:
            msg = await receive()
            if msg["type"] != "http.request":
                if msg["type"] == "http.disconnect":
                    return
                break
            data = msg.get("body", b"") or b""
            total += len(data)
            if total > max_bytes:
                await self._send_413(send, max_bytes)
                return
            chunks.append(data)
            more_body = bool(msg.get("more_body", False))

        full_body = b"".join(chunks)
        sent_once = False

        async def replay_receive() -> Message:
            nonlocal sent_once
            if not sent_once:
                sent_once = True
                return {"type": "http.request", "body": full_body, "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)


def get_cors_origins(
    base_url: str | None = None,
    extra_origins: str | None = None,
) -> list[str]:
    """Build explicit CORS allowed origins (never returning wildcard '*' with credentials)."""
    raw_base = (base_url if base_url is not None else os.getenv("APP_PUBLIC_BASE_URL", "http://127.0.0.1:8000")).strip()
    raw_extra = (extra_origins if extra_origins is not None else os.getenv("CORS_ALLOWED_ORIGINS", "")).strip()

    candidates: list[str] = []
    if raw_base:
        candidates.append(raw_base.rstrip("/"))
        if "127.0.0.1" in raw_base or "localhost" in raw_base:
            candidates.extend(["http://127.0.0.1:8000", "http://localhost:8000"])
    if raw_extra:
        candidates.extend(part.strip().rstrip("/") for part in raw_extra.split(","))

    deduped: list[str] = []
    seen: set[str] = set()
    for origin in candidates:
        if not origin or origin == "*" or origin in seen:
            continue
        if origin.startswith("http://") or origin.startswith("https://"):
            seen.add(origin)
            deduped.append(origin)
    return deduped


def get_security_headers(*, include_hsts: bool = False, include_csp: bool = True) -> list[tuple[bytes, bytes]]:
    headers: list[tuple[bytes, bytes]] = [
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"referrer-policy", b"strict-origin-when-cross-origin"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    ]
    if include_csp:
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://checkout.razorpay.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: https:; "
            "frame-src 'self' https://api.razorpay.com https://checkout.razorpay.com; "
            "connect-src 'self' https:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'"
        )
        headers.append((b"content-security-policy", csp.encode("latin1")))
    if include_hsts:
        headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
    return headers


class SecurityHeadersMiddleware:
    """Attach standard HTTP security headers (nosniff, XFO, Referrer, Permissions, CSP, HSTS)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        is_swagger = path in {"/docs", "/redoc", "/docs/oauth2-redirect"}
        headers_in = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        proto = (headers_in.get("x-forwarded-proto") or scope.get("scheme") or "http").lower()
        include_hsts = proto == "https" or _env_bool("AUTH_COOKIE_SECURE", False)
        sec_headers = get_security_headers(include_hsts=include_hsts, include_csp=not is_swagger)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = list(message.get("headers", []))
                existing_names = {k.lower() for k, _ in existing}
                for hk, hv in sec_headers:
                    if hk.lower() not in existing_names:
                        existing.append((hk, hv))
                message["headers"] = existing
            await send(message)

        await self.app(scope, receive, send_wrapper)


class RequestTimeoutMiddleware:
    """Bound inbound HTTP request execution time to prevent hung workers (HTTP 504)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    @staticmethod
    def _timeout_for(path: str) -> float:
        if path.startswith(("/api/scrape", "/api/campaign/", "/api/cde/batch")):
            return float(_env_int("REQUEST_SCRAPE_TIMEOUT_SECONDS", 300, minimum=1))
        return float(_env_int("REQUEST_TIMEOUT_SECONDS", 120, minimum=1))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        timeout_s = self._timeout_for(scope.get("path", "/"))
        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await asyncio.wait_for(self.app(scope, receive, send_wrapper), timeout=timeout_s)
        except asyncio.TimeoutError:
            if started:
                return
            body = json.dumps({
                "detail": {
                    "code": "gateway_timeout",
                    "message": f"Request exceeded deadline of {int(timeout_s)} seconds.",
                }
            }).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 504,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("latin1")),
                ],
            })
            await send({"type": "http.response.body", "body": body})
