"""Unit tests for Phase 3: legal policy routes, proxy-aware rate limiting, 413 payload caps, and CORS."""
from __future__ import annotations

import os
import unittest

from fastapi.testclient import TestClient

from app.main import app
from app.services.security import (
    get_client_ip_from_headers,
    get_cors_origins,
    reset_rate_limits,
)


class TestSecurityAndLegal(unittest.TestCase):
    def setUp(self):
        reset_rate_limits()
        self._env_backup = {
            k: os.environ.get(k)
            for k in (
                "RATE_LIMIT_ENABLED",
                "RATE_LIMIT_AUTH_PER_MIN",
                "RATE_LIMIT_GLOBAL_PER_MIN",
                "MAX_REQUEST_BODY_BYTES",
                "TRUST_PROXY_HEADERS",
            )
        }
        os.environ["RATE_LIMIT_ENABLED"] = "true"

    def tearDown(self):
        reset_rate_limits()
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_all_five_legal_policy_routes_return_200(self):
        client = TestClient(app)
        for path, marker in [
            ("/privacy", "Privacy Policy"),
            ("/terms", "Terms of Service"),
            ("/refund", "Refund &amp; Cancellation Policy"),
            ("/cookies", "Cookie Policy"),
            ("/acceptable-use", "Acceptable Use Policy"),
        ]:
            resp = client.get(path)
            self.assertEqual(resp.status_code, 200, f"Expected 200 on {path}")
            self.assertIn("text/html", resp.headers.get("content-type", ""))
            self.assertIn(marker, resp.text)

    def test_proxy_aware_client_ip_extraction(self):
        hdrs = {"x-forwarded-for": "203.0.113.10, 10.0.0.1", "x-real-ip": "198.51.100.2"}
        # Without trust_proxy, ignores spoofable headers
        self.assertEqual(get_client_ip_from_headers(hdrs, "127.0.0.1", trust_proxy=False), "127.0.0.1")
        # With trust_proxy, extracts first X-Forwarded-For hop
        self.assertEqual(get_client_ip_from_headers(hdrs, "127.0.0.1", trust_proxy=True), "203.0.113.10")
        # Falls back to X-Real-IP then direct host
        self.assertEqual(get_client_ip_from_headers({"x-real-ip": "198.51.100.2"}, "127.0.0.1", trust_proxy=True), "198.51.100.2")
        self.assertEqual(get_client_ip_from_headers({}, "10.0.0.5", trust_proxy=True), "10.0.0.5")

    def test_rate_limiter_returns_429_with_retry_after(self):
        os.environ["RATE_LIMIT_AUTH_PER_MIN"] = "2"
        os.environ["TRUST_PROXY_HEADERS"] = "true"
        client = TestClient(app)
        hdrs = {"X-Forwarded-For": "203.0.113.99"}

        r1 = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}, headers=hdrs)
        r2 = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}, headers=hdrs)
        r3 = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}, headers=hdrs)
        self.assertNotEqual(r1.status_code, 429)
        self.assertNotEqual(r2.status_code, 429)
        self.assertEqual(r3.status_code, 429)
        self.assertIn("retry-after", {k.lower() for k in r3.headers})
        self.assertEqual(r3.headers.get("x-ratelimit-remaining"), "0")
        self.assertEqual(r3.json()["detail"]["code"], "rate_limit_exceeded")

        # Separate IP stays unblocked
        r_other = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}, headers={"X-Forwarded-For": "203.0.113.100"})
        self.assertNotEqual(r_other.status_code, 429)

    def test_payload_size_limit_returns_413_header_and_stream(self):
        os.environ["MAX_REQUEST_BODY_BYTES"] = "2048"
        client = TestClient(app)
        oversized = b"a" * 3000

        # Content-Length path
        r_hdr = client.post(
            "/api/auth/login",
            content=oversized,
            headers={"Content-Type": "application/json", "Content-Length": str(len(oversized))},
        )
        self.assertEqual(r_hdr.status_code, 413)
        self.assertEqual(r_hdr.json()["detail"]["code"], "payload_too_large")

        # Streamed / chunked path (generator omits fixed Content-Length)
        def gen():
            for _ in range(4):
                yield b"b" * 700

        r_stream = client.post("/api/auth/login", content=gen(), headers={"Content-Type": "application/json"})
        self.assertEqual(r_stream.status_code, 413)

    def test_cors_origins_never_allows_wildcard(self):
        origins = get_cors_origins(
            base_url="https://app.dakini-ai.com",
            extra_origins="*, https://admin.dakini-ai.com/, http://invalid",
        )
        self.assertNotIn("*", origins)
        self.assertIn("https://app.dakini-ai.com", origins)
        self.assertIn("https://admin.dakini-ai.com", origins)


if __name__ == "__main__":
    unittest.main()
