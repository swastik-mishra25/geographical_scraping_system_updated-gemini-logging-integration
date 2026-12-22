"""Production observability: conditional Sentry tracing & Prometheus /metrics exposition."""
from __future__ import annotations

import hmac
import logging
import os
import threading
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.logging_config import _sanitize_value, redact_secrets

_obs_logger = logging.getLogger("dakini.observability")

# Lightweight built-in Prometheus registry (used when prometheus-fastapi-instrumentator isn't installed)
_METRICS_LOCK = threading.Lock()
_REQ_COUNT: dict[tuple[str, str, str], int] = {}
_REQ_DURATION_SUM: dict[tuple[str, str], float] = {}
_REQ_DURATION_COUNT: dict[tuple[str, str], int] = {}
_IN_PROGRESS = 0


def _normalize_path_label(path: str) -> str:
    if path.startswith("/static/"):
        return "/static/*"
    if path.startswith("/cde/assets/"):
        return "/cde/assets/*"
    # Collapse hex/uuid-like segments to avoid high-cardinality label explosion
    parts = []
    for seg in (path or "/").split("/"):
        if len(seg) >= 12 and any(ch.isdigit() for ch in seg) and not seg.endswith(".md"):
            parts.append("{id}")
        else:
            parts.append(seg)
    return "/".join(parts) or "/"


def _sentry_before_send(event: dict[str, Any], _hint: Any) -> dict[str, Any]:
    """Scrub secrets and auth headers before shipping any event to Sentry."""
    try:
        if isinstance(event.get("request"), dict):
            req = event["request"]
            if isinstance(req.get("headers"), dict):
                safe_headers = {}
                for k, v in req["headers"].items():
                    if k.lower() in {"authorization", "cookie", "x-outreach-api-key", "x-metrics-token", "x-goog-api-key"}:
                        safe_headers[k] = "[REDACTED]"
                    else:
                        safe_headers[k] = redact_secrets(str(v))
                req["headers"] = safe_headers
        if isinstance(event.get("extra"), dict):
            event["extra"] = _sanitize_value(event["extra"])
        if isinstance(event.get("message"), str):
            event["message"] = redact_secrets(event["message"])
    except Exception:
        pass
    return event


def init_sentry(dsn: str | None = None) -> dict[str, Any]:
    """Initialize Sentry conditionally when SENTRY_DSN is configured and sentry-sdk is installed."""
    resolved_dsn = (dsn if dsn is not None else os.getenv("SENTRY_DSN", "")).strip()
    if not resolved_dsn:
        return {"enabled": False, "reason": "SENTRY_DSN not configured"}
    try:
        import sentry_sdk  # type: ignore[import-untyped]
        from sentry_sdk.integrations.fastapi import FastApiIntegration  # type: ignore[import-untyped]
    except ImportError:
        _obs_logger.warning("SENTRY_DSN is set but sentry-sdk is not installed; skipping Sentry initialization.")
        return {"enabled": False, "reason": "sentry-sdk not installed"}

    try:
        sample_rate = float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1"))
    except ValueError:
        sample_rate = 0.1

    sentry_sdk.init(
        dsn=resolved_dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT", os.getenv("ENVIRONMENT", "production")),
        traces_sample_rate=max(0.0, min(1.0, sample_rate)),
        send_default_pii=False,
        integrations=[FastApiIntegration()],
        before_send=_sentry_before_send,
    )
    return {"enabled": True, "reason": "initialized"}


class PrometheusMetricsMiddleware:
    """Zero-dependency ASGI middleware recording HTTP request counts, latency, and in-flight gauge."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        global _IN_PROGRESS
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = _normalize_path_label(scope.get("path", "/"))
        if path == "/metrics":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        status_code = "500"
        t0 = time.perf_counter()

        with _METRICS_LOCK:
            _IN_PROGRESS += 1

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = str(int(message.get("status", 200)))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            dur = time.perf_counter() - t0
            with _METRICS_LOCK:
                _IN_PROGRESS = max(0, _IN_PROGRESS - 1)
                ck = (method, path, status_code)
                _REQ_COUNT[ck] = _REQ_COUNT.get(ck, 0) + 1
                dk = (method, path)
                _REQ_DURATION_SUM[dk] = _REQ_DURATION_SUM.get(dk, 0.0) + dur
                _REQ_DURATION_COUNT[dk] = _REQ_DURATION_COUNT.get(dk, 0) + 1


def format_prometheus_metrics() -> str:
    """Render Prometheus text exposition format 0.0.4."""
    lines = [
        "# HELP dakini_http_requests_total Total HTTP requests handled.",
        "# TYPE dakini_http_requests_total counter",
    ]
    with _METRICS_LOCK:
        for (method, path, code), val in sorted(_REQ_COUNT.items()):
            lines.append(f'dakini_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {val}')
        lines.extend([
            "# HELP dakini_http_request_duration_seconds Total and count of HTTP request durations.",
            "# TYPE dakini_http_request_duration_seconds summary",
        ])
        for (method, path), s in sorted(_REQ_DURATION_SUM.items()):
            cnt = _REQ_DURATION_COUNT.get((method, path), 0)
            lines.append(f'dakini_http_request_duration_seconds_sum{{method="{method}",path="{path}"}} {s:.6f}')
            lines.append(f'dakini_http_request_duration_seconds_count{{method="{method}",path="{path}"}} {cnt}')
        lines.extend([
            "# HELP dakini_http_requests_in_progress Number of HTTP requests currently in flight.",
            "# TYPE dakini_http_requests_in_progress gauge",
            f"dakini_http_requests_in_progress {_IN_PROGRESS}",
        ])
    return "\n".join(lines) + "\n"


def _is_metrics_authorized(request: Request) -> bool:
    expected = (os.getenv("METRICS_TOKEN") or "").strip()
    if not expected:
        return True
    tok = (request.headers.get("X-Metrics-Token") or "").strip()
    if not tok:
        auth = (request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            tok = auth[7:].strip()
    return bool(tok) and hmac.compare_digest(tok, expected)


def setup_metrics(app: FastAPI) -> str:
    """Wire Prometheus metrics at GET /metrics (uses prometheus-fastapi-instrumentator if installed)."""
    app.add_middleware(PrometheusMetricsMiddleware)

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics(request: Request):
        if not _is_metrics_authorized(request):
            return PlainTextResponse("Unauthorized\n", status_code=401)
        try:
            from prometheus_client import CONTENT_TYPE_LATEST, generate_latest  # type: ignore[import-untyped]
            native = generate_latest().decode("utf-8", errors="replace")
            combined = format_prometheus_metrics() + "\n" + native
            return PlainTextResponse(combined, media_type=CONTENT_TYPE_LATEST)
        except ImportError:
            return PlainTextResponse(
                format_prometheus_metrics(),
                media_type="text/plain; version=0.0.4; charset=utf-8",
            )

    return "builtin+prometheus_client"
