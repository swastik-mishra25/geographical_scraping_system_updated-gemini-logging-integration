"""Preflight & staging verification script for the Dakini AI Production L1 Launch Gate.

Never prints secret values. Outputs a structured pass/fail report mapped to the 7 L1 domains:
UI, Backend, Pricing, Deploy, Limits, Security/Ops, and Logging.

Usage:
    python scripts/verify_l1_launch_gate.py
    python scripts/verify_l1_launch_gate.py --base-url https://staging.dakini-ai.com --json
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sys
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=False)
except Exception:
    pass

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]


@dataclass
class CheckResult:
    domain: str
    check_id: str
    description: str
    passed: bool
    detail: str


def _env_present(name: str) -> bool:
    val = (os.getenv(name) or "").strip()
    if not val:
        return False
    lower = val.lower()
    if any(p in lower for p in ("your-gemini-api-key", "your-supabase-", "your-project-id", "placeholder")):
        return False
    return True


def run_env_and_repo_checks() -> list[CheckResult]:
    results: list[CheckResult] = []

    def add(domain: str, cid: str, desc: str, ok: bool, detail: str = "") -> None:
        results.append(CheckResult(domain=domain, check_id=cid, description=desc, passed=ok, detail=detail))

    # Deploy assets
    for cid, rel in [
        ("DP-01", "Dockerfile"),
        ("DP-02", "docker-compose.yml"),
        ("DP-03", "Procfile"),
        ("DP-04", "render.yaml"),
        ("DP-05", ".github/workflows/ci.yml"),
        ("DP-06", "docs/architecture_diagram.html"),
        ("DP-07", "architecture_diagram.svg"),
        ("DP-08", "frontend/dist/index.html"),
    ]:
        exists = (ROOT / rel).is_file()
        add("Deploy", cid, f"Artifact exists: {rel}", exists, "present" if exists else "missing")

    # Backend & Database env
    add("Backend", "BE-01", "AUTH_PROVIDER=supabase", (os.getenv("AUTH_PROVIDER") or "").strip().lower() == "supabase", f"current={(os.getenv('AUTH_PROVIDER') or 'unset')}")
    add("Backend", "BE-02", "USE_SUPABASE=true", (os.getenv("USE_SUPABASE") or "").strip().lower() in {"1", "true", "yes"}, f"current={(os.getenv('USE_SUPABASE') or 'unset')}")
    for cid, key in [
        ("BE-03", "SUPABASE_URL"),
        ("BE-04", "SUPABASE_ANON_KEY"),
        ("BE-05", "SUPABASE_SERVICE_ROLE_KEY"),
        ("BE-06", "SUPABASE_KEY"),
        ("BE-07", "GEMINI_API_KEY"),
        ("BE-08", "SMTP_HOST"),
        ("BE-09", "SMTP_USERNAME"),
        ("BE-10", "SMTP_PASSWORD"),
    ]:
        add("Backend", cid, f"Env var set: {key}", _env_present(key), "set" if _env_present(key) else "missing/placeholder")

    # Pricing & GST
    for cid, key in [
        ("PR-01", "RAZORPAY_KEY_ID"),
        ("PR-02", "RAZORPAY_KEY_SECRET"),
        ("PR-03", "RAZORPAY_WEBHOOK_SECRET"),
        ("PR-04", "COMPANY_GSTIN"),
    ]:
        add("Pricing", cid, f"Env var set: {key}", _env_present(key), "set" if _env_present(key) else "missing/placeholder")

    # Security / Ops
    base_url = (os.getenv("APP_PUBLIC_BASE_URL") or "").strip()
    add("Security/Ops", "SO-01", "APP_PUBLIC_BASE_URL uses HTTPS", base_url.startswith("https://"), f"value={base_url or 'unset'}")
    add("Security/Ops", "SO-02", "AUTH_COOKIE_SECURE=true", (os.getenv("AUTH_COOKIE_SECURE") or "").strip().lower() in {"1", "true", "yes"}, f"current={(os.getenv('AUTH_COOKIE_SECURE') or 'unset')}")
    add("Security/Ops", "SO-03", "AUTH_ADMIN_EMAILS configured", _env_present("AUTH_ADMIN_EMAILS"), "set" if _env_present("AUTH_ADMIN_EMAILS") else "missing")
    add("Security/Ops", "SO-04", "EMAIL_OUTREACH_API_KEY configured", _env_present("EMAIL_OUTREACH_API_KEY"), "set" if _env_present("EMAIL_OUTREACH_API_KEY") else "missing")
    add("Security/Ops", "SO-05", "CORS_ALLOWED_ORIGINS configured (no '*')", _env_present("CORS_ALLOWED_ORIGINS") and "*" not in (os.getenv("CORS_ALLOWED_ORIGINS") or ""), "set" if _env_present("CORS_ALLOWED_ORIGINS") else "missing")

    # Limits
    add("Limits", "RL-01", "MAX_REQUEST_BODY_BYTES configured", _env_present("MAX_REQUEST_BODY_BYTES"), os.getenv("MAX_REQUEST_BODY_BYTES") or "default(5242880)")
    add("Limits", "RL-02", "RATE_LIMIT_ENABLED is not false", (os.getenv("RATE_LIMIT_ENABLED") or "true").strip().lower() != "false", os.getenv("RATE_LIMIT_ENABLED") or "true")

    # Logging / Observability
    add("Logging", "LG-01", "SENTRY_DSN configured", _env_present("SENTRY_DSN"), "set" if _env_present("SENTRY_DSN") else "missing")
    add("Logging", "LG-02", "LOG_FORMAT=json for stdout log shipping", (os.getenv("LOG_FORMAT") or "").strip().lower() == "json", os.getenv("LOG_FORMAT") or "text")
    add("Logging", "LG-03", "METRICS_TOKEN configured", _env_present("METRICS_TOKEN"), "set" if _env_present("METRICS_TOKEN") else "optional/unset")

    return results


def run_http_checks(base_url: str, metrics_token: str = "", test_rate_limit: bool = False) -> list[CheckResult]:
    if httpx is None:
        return [CheckResult("Backend", "HTTP-00", "httpx installed for HTTP probes", False, "Install httpx")]

    results: list[CheckResult] = []
    base = base_url.rstrip("/")

    def add(domain: str, cid: str, desc: str, ok: bool, detail: str = "") -> None:
        results.append(CheckResult(domain=domain, check_id=cid, description=desc, passed=ok, detail=detail))

    with httpx.Client(base_url=base, timeout=10.0, follow_redirects=False) as client:
        for cid, path, expected in [
            ("UI-01", "/", 200),
            ("UI-02", "/pricing", 200),
            ("UI-03", "/login", 200),
            ("UI-04", "/api-docs", 200),
            ("UI-05", "/architecture", 200),
            ("UI-06", "/architecture.svg", 200),
            ("UI-07", "/privacy", 200),
            ("UI-08", "/terms", 200),
            ("UI-09", "/refund", 200),
            ("UI-10", "/cookies", 200),
            ("UI-11", "/acceptable-use", 200),
        ]:
            try:
                r = client.get(path)
                add("UI", cid, f"GET {path} -> {expected}", r.status_code == expected, f"status={r.status_code}")
            except Exception as exc:
                add("UI", cid, f"GET {path} -> {expected}", False, f"error={type(exc).__name__}")

        # Health & auth protection
        for domain, cid, path, expected_set in [
            ("Backend", "HTTP-BE-01", "/health", {200}),
            ("Backend", "HTTP-BE-02", "/api/health", {200}),
            ("Backend", "HTTP-BE-03", "/api/plans", {200}),
            ("Security/Ops", "HTTP-SO-01", "/api/auth/me", {401}),
            ("Security/Ops", "HTTP-SO-02", "/api/cde/runs", {401}),
            ("Pricing", "HTTP-PR-01", "/api/invoices", {401}),
        ]:
            try:
                r = client.get(path)
                add(domain, cid, f"GET {path} in {sorted(expected_set)}", r.status_code in expected_set, f"status={r.status_code}")
            except Exception as exc:
                add(domain, cid, f"GET {path}", False, f"error={type(exc).__name__}")

        # Webhook invalid signature rejection
        try:
            r = client.post(
                "/api/subscriptions/webhook/razorpay",
                content=b'{"event":"payment.captured"}',
                headers={"Content-Type": "application/json", "X-Razorpay-Signature": "deadbeef"},
            )
            add("Pricing", "HTTP-PR-02", "Invalid Razorpay webhook rejected (401/503)", r.status_code in {401, 503}, f"status={r.status_code}")
        except Exception as exc:
            add("Pricing", "HTTP-PR-02", "Invalid Razorpay webhook rejected", False, f"error={type(exc).__name__}")

        # 413 Payload Size Cap probe (send 6 MB payload)
        try:
            oversized = b"x" * (6 * 1024 * 1024)
            r = client.post("/api/auth/login", content=oversized, headers={"Content-Type": "application/json"})
            add("Limits", "HTTP-RL-01", "Oversized payload rejected with 413", r.status_code == 413, f"status={r.status_code}")
        except Exception as exc:
            add("Limits", "HTTP-RL-01", "Oversized payload rejected with 413", False, f"error={type(exc).__name__}")

        # /metrics check
        try:
            hdrs = {"Authorization": f"Bearer {metrics_token}"} if metrics_token else {}
            r = client.get("/metrics", headers=hdrs)
            ok = r.status_code == 200 and "dakini_http_requests_total" in r.text
            add("Logging", "HTTP-LG-01", "GET /metrics exposes Prometheus metrics", ok, f"status={r.status_code}")
        except Exception as exc:
            add("Logging", "HTTP-LG-01", "GET /metrics exposes Prometheus metrics", False, f"error={type(exc).__name__}")

        if test_rate_limit:
            hit_429 = False
            retry_hdr = ""
            for _ in range(30):
                r = client.post("/api/auth/login", json={"email": "probe@example.com", "password": "wrong"})
                if r.status_code == 429:
                    hit_429 = True
                    retry_hdr = r.headers.get("retry-after", "")
                    break
            add("Limits", "HTTP-RL-02", "Auth endpoint enforces 429 + Retry-After", hit_429 and bool(retry_hdr), f"429={hit_429}, retry_after={retry_hdr}")

    return results


def summarize(results: list[CheckResult]) -> dict:
    by_domain: dict[str, dict[str, int]] = {}
    for r in results:
        d = by_domain.setdefault(r.domain, {"passed": 0, "total": 0})
        d["total"] += 1
        if r.passed:
            d["passed"] += 1
    passed = sum(1 for r in results if r.passed)
    return {
        "passed": passed,
        "total": len(results),
        "ready": passed == len(results),
        "by_domain": by_domain,
        "checks": [asdict(r) for r in results],
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Dakini AI Production L1 Launch Gate readiness.")
    parser.add_argument("--base-url", default="", help="Optional staging/production base URL for live HTTP probes.")
    parser.add_argument("--metrics-token", default=os.getenv("METRICS_TOKEN", ""), help="Optional bearer token for /metrics.")
    parser.add_argument("--test-rate-limit", action="store_true", help="Probe auth endpoint repeatedly until 429.")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON report.")
    args = parser.parse_args(argv)

    checks = run_env_and_repo_checks()
    if args.base_url:
        checks.extend(run_http_checks(args.base_url, metrics_token=args.metrics_token, test_rate_limit=args.test_rate_limit))

    report = summarize(checks)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"=== Dakini AI L1 Launch Gate Report: {report['passed']}/{report['total']} PASSED ===")
        for dom, counts in sorted(report["by_domain"].items()):
            print(f"  [{dom}] {counts['passed']}/{counts['total']}")
        print("")
        for r in checks:
            mark = "PASS" if r.passed else "FAIL"
            print(f"  [{mark}] {r.domain:<12} {r.check_id:<11} {r.description} ({r.detail})")
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
