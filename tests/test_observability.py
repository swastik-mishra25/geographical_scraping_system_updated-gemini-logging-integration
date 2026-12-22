"""Unit tests for Phase 5: Sentry scrubbing, Prometheus /metrics exposition, and JSON stdout logging."""
from __future__ import annotations

import io
import json
import logging
import os
import unittest

from fastapi.testclient import TestClient

from app.logging_config import _JsonlExecutionFormatter
from app.main import app
from app.services.observability import _sentry_before_send, init_sentry
from app.services.security import reset_rate_limits


class TestObservability(unittest.TestCase):
    def setUp(self):
        reset_rate_limits()
        self._orig_token = os.environ.get("METRICS_TOKEN")
        self._orig_dsn = os.environ.get("SENTRY_DSN")

    def tearDown(self):
        reset_rate_limits()
        for k, v in (("METRICS_TOKEN", self._orig_token), ("SENTRY_DSN", self._orig_dsn)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_sentry_disabled_without_dsn(self):
        os.environ.pop("SENTRY_DSN", None)
        res = init_sentry("")
        self.assertFalse(res["enabled"])

    def test_sentry_before_send_scrubs_secrets_and_headers(self):
        ev = {
            "message": "Failed with key AQ.SecretKeyValue123456",
            "request": {
                "headers": {
                    "Authorization": "Bearer supersecret123456",
                    "Cookie": "dakini_session=abc",
                    "x-goog-api-key": "AIzaSyFakeKey1234567890",
                    "User-Agent": "pytest",
                }
            },
            "extra": {"api_key": "raw-secret", "llm_tokens": 42},
        }
        cleaned = _sentry_before_send(ev, None)
        self.assertNotIn("AQ.SecretKeyValue123456", cleaned["message"])
        self.assertEqual(cleaned["request"]["headers"]["Authorization"], "[REDACTED]")
        self.assertEqual(cleaned["request"]["headers"]["Cookie"], "[REDACTED]")
        self.assertEqual(cleaned["request"]["headers"]["x-goog-api-key"], "[REDACTED]")
        self.assertEqual(cleaned["request"]["headers"]["User-Agent"], "pytest")
        self.assertEqual(cleaned["extra"]["api_key"], "[REDACTED]")
        self.assertEqual(cleaned["extra"]["llm_tokens"], 42)

    def test_prometheus_metrics_endpoint_and_optional_token(self):
        os.environ.pop("METRICS_TOKEN", None)
        client = TestClient(app)
        # Generate one tracked request
        self.assertEqual(client.get("/health").status_code, 200)
        r = client.get("/metrics")
        self.assertEqual(r.status_code, 200)
        self.assertIn("dakini_http_requests_total", r.text)
        self.assertIn("dakini_http_request_duration_seconds_count", r.text)

        # Now enforce token gate
        os.environ["METRICS_TOKEN"] = "prom-secret-token"
        self.assertEqual(client.get("/metrics").status_code, 401)
        self.assertEqual(client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code, 401)
        self.assertEqual(client.get("/metrics", headers={"Authorization": "Bearer prom-secret-token"}).status_code, 200)
        self.assertEqual(client.get("/metrics", headers={"X-Metrics-Token": "prom-secret-token"}).status_code, 200)

    def test_json_stdout_formatter_emits_valid_redacted_json(self):
        fmt = _JsonlExecutionFormatter()
        rec = logging.LogRecord(
            name="dakini.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="token AQ.AbCdEfGhIjKlMnOpQrStUv",
            args=(),
            exc_info=None,
        )
        rec.exec_event = "TEST_EVENT"
        rec.exec_details = {"password": "secret", "status_code": 200}
        rec.request_id = "req123"
        out = fmt.format(rec)
        parsed = json.loads(out)
        self.assertEqual(parsed["event"], "TEST_EVENT")
        self.assertEqual(parsed["request_id"], "req123")
        self.assertNotIn("AQ.AbCdEfGhIjKlMnOpQrStUv", parsed["message"])
        self.assertEqual(parsed["details"]["password"], "[REDACTED]")
        self.assertEqual(parsed["details"]["status_code"], 200)


if __name__ == "__main__":
    unittest.main()
