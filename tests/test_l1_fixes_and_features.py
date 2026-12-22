"""Unit tests verifying DEFECT-07/08/09, LG-02/03/06, PR-03/06/07 PDF, and RL-07 timeout."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import time
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.logging_config import clear_recent_execution_logs, get_recent_execution_logs, redact_secrets
from app.main import app
from app.services.audit_log import append_audit_event, verify_audit_chain
from app.services.auth import create_session, register_user
from app.services.dunning import list_dunning_events, process_failed_payment_event
from app.services.invoices import create_gst_invoice_for_transaction, render_invoice_pdf
from app.services.payment import HmacWebhookPaymentProvider, RazorpayPaymentProvider
from app.services.persistence import init_db
from app.services.security import RequestTimeoutMiddleware, reset_rate_limits
from app.services.supabase_client import SupabaseClient
from app.services.usage import ensure_user_subscription, get_subscription_details
from app.services.wallet import (
    apply_verified_topup_activation,
    create_credit_topup_checkout,
    get_wallet_summary,
)


class TestL1FixesAndFeatures(unittest.TestCase):
    def setUp(self):
        reset_rate_limits()
        clear_recent_execution_logs()
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "l1_features.db")
        self._env_backup = {
            k: os.environ.get(k)
            for k in (
                "DATABASE_PATH",
                "AUTH_PROVIDER",
                "AUTH_COOKIE_SECURE",
                "PAYMENT_PROVIDER",
                "RAZORPAY_KEY_ID",
                "RAZORPAY_KEY_SECRET",
                "RAZORPAY_WEBHOOK_SECRET",
                "PAYMENT_WEBHOOK_MAX_AGE_SECONDS",
                "LOG_REDACT_PII",
                "REQUEST_TIMEOUT_SECONDS",
            )
        }
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["AUTH_PROVIDER"] = "local"
        os.environ["AUTH_COOKIE_SECURE"] = "false"
        os.environ["LOG_REDACT_PII"] = "true"
        init_db(self.db_path)

        u1 = register_user(
            full_name="L1 Admin",
            email="l1-admin@example.com",
            password="StrongPass!123",
            confirm_password="StrongPass!123",
            terms_accepted=True,
            db_path=self.db_path,
        )
        u2 = register_user(
            full_name="L1 Member",
            email="l1-member@example.com",
            password="StrongPass!123",
            confirm_password="StrongPass!123",
            terms_accepted=True,
            db_path=self.db_path,
        )
        self.uid_a = u1["user"]["user_id"]
        self.uid_b = u2["user"]["user_id"]
        self.hdr_a = {"Authorization": f"Bearer {create_session(self.uid_a, db_path=self.db_path)['access_token']}"}
        self.hdr_b = {"Authorization": f"Bearer {create_session(self.uid_b, db_path=self.db_path)['access_token']}"}
        ensure_user_subscription(self.uid_a, db_path=self.db_path)
        ensure_user_subscription(self.uid_b, db_path=self.db_path)

    def tearDown(self):
        reset_rate_limits()
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_defect07_security_headers_attached(self):
        client = TestClient(app)
        r = client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r.headers.get("referrer-policy"), "strict-origin-when-cross-origin")
        self.assertIn("content-security-policy", {k.lower() for k in r.headers})
        self.assertNotIn("strict-transport-security", {k.lower() for k in r.headers})

        # HSTS attached when AUTH_COOKIE_SECURE=true (HTTPS production)
        os.environ["AUTH_COOKIE_SECURE"] = "true"
        r_tls = client.get("/health")
        self.assertIn("strict-transport-security", {k.lower() for k in r_tls.headers})

    def test_defect08_supabase_rejects_placeholder_url(self):
        ph = SupabaseClient(url="https://your-project-id.supabase.co", key="real-looking-key")
        self.assertFalse(ph.is_configured)
        ph2 = SupabaseClient(url="https://abcxyz.supabase.co", key="your-supabase-anon-key")
        self.assertFalse(ph2.is_configured)
        ok = SupabaseClient(url="https://abcxyz.supabase.co", key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9")
        self.assertTrue(ok.is_configured)

    def test_defect09_webhook_replay_window(self):
        secret = "wh_replay_secret"
        prov_rzp = RazorpayPaymentProvider("k", "s", secret)
        payload = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "p1", "notes": {"transaction_id": "tx1"}}}}}).encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

        # Stale timestamp rejected
        stale_ts = str(int(time.time()) - 900)
        ok, _, reason = prov_rzp.verify_webhook(payload_bytes=payload, signature_header=sig, timestamp_header=stale_ts)
        self.assertFalse(ok)
        self.assertIn("Stale", reason)

        # Fresh timestamp accepted
        fresh_ts = str(int(time.time()))
        ok2, parsed, _ = prov_rzp.verify_webhook(payload_bytes=payload, signature_header=sig, timestamp_header=fresh_ts)
        self.assertTrue(ok2)
        self.assertEqual(parsed["transaction_id"], "tx1")

        # Stripe-style t=...,v1=... signature replay rejected when stale
        prov_str = HmacWebhookPaymentProvider("stripe", "sk", secret)
        old_t = int(time.time()) - 1000
        old_sig = hmac.new(secret.encode("utf-8"), f"{old_t}.".encode("utf-8") + payload, hashlib.sha256).hexdigest()
        s_ok, _, s_reason = prov_str.verify_webhook(payload_bytes=payload, signature_header=f"t={old_t},v1={old_sig}")
        self.assertFalse(s_ok)
        self.assertIn("Stale", s_reason)

    def test_lg02_and_lg03_pii_redaction_and_user_correlation(self):
        raw = "Contact founder@acme.in or +91 98765 43210 or 9820112233; status=200 ts=2026-12-22T10:00:00Z req=aa9f3192a15f"
        red = redact_secrets(raw)
        self.assertNotIn("founder@acme.in", red)
        self.assertIn("[EMAIL_REDACTED]", red)
        self.assertNotIn("98765 43210", red)
        self.assertNotIn("9820112233", red)
        self.assertIn("[PHONE_REDACTED]", red)
        self.assertIn("status=200", red)
        self.assertIn("2026-12-22T10:00:00Z", red)

        clear_recent_execution_logs()
        client = TestClient(app)
        resp = client.get("/api/auth/me", headers=self.hdr_a)
        self.assertEqual(resp.status_code, 200)
        logs = get_recent_execution_logs(limit=5, event="HTTP_REQUEST")
        me_log = next((l for l in logs if l.get("details", {}).get("path") == "/api/auth/me"), None)
        self.assertIsNotNone(me_log)
        self.assertEqual(me_log.get("user_id"), self.uid_a)
        self.assertEqual(me_log.get("tenant_id"), self.uid_a)

    def test_pr03_wallet_topup_requires_verified_webhook_and_is_idempotent(self):
        os.environ["PAYMENT_PROVIDER"] = "razorpay"
        req = create_credit_topup_checkout(self.uid_a, credits=500, db_path=self.db_path)
        self.assertFalse(req["credited"])
        self.assertEqual(req["http_status"], 503)
        self.assertEqual(get_wallet_summary(self.uid_a, db_path=self.db_path)["balance_credits"], 0)

        # Verified webhook credits once
        c1 = apply_verified_topup_activation(
            transaction_id=req["transaction_id"],
            provider="razorpay",
            provider_reference="pay_top_001",
            db_path=self.db_path,
        )
        self.assertTrue(c1["credited"])
        self.assertEqual(c1["balance_credits"], 500)

        # Duplicate webhook is idempotent
        c2 = apply_verified_topup_activation(
            transaction_id=req["transaction_id"],
            provider="razorpay",
            provider_reference="pay_top_001",
            db_path=self.db_path,
        )
        self.assertTrue(c2["already_processed"])
        self.assertEqual(get_wallet_summary(self.uid_a, db_path=self.db_path)["balance_credits"], 500)

    def test_pr06_dunning_records_failure_without_unlocking_paid_plan(self):
        res = process_failed_payment_event(
            transaction_id="tx_missing_fail",
            user_id=self.uid_a,
            provider="razorpay",
            provider_reference="pay_fail_001",
            reason="Card declined",
            db_path=self.db_path,
        )
        self.assertTrue(res["recorded"])
        self.assertFalse(res["activated"])
        self.assertEqual(res["attempt_number"], 1)
        # User remains on free plan
        self.assertEqual(get_subscription_details(self.uid_a, db_path=self.db_path)["subscription"]["plan_id"], "free")
        # Duplicate failure webhook is idempotent
        dup = process_failed_payment_event(
            transaction_id="tx_missing_fail",
            user_id=self.uid_a,
            provider="razorpay",
            provider_reference="pay_fail_001",
            db_path=self.db_path,
        )
        self.assertTrue(dup["already_processed"])
        self.assertEqual(len(list_dunning_events(self.uid_a, db_path=self.db_path)), 1)

    def test_pr07_pdf_invoice_generation_and_download_isolation(self):
        inv = create_gst_invoice_for_transaction(
            transaction_id="tx_pdf_001",
            user_id=self.uid_a,
            plan_id="starter",
            billing_cycle="monthly",
            amount=1180.0,
            currency="INR",
            provider="razorpay",
            provider_reference="pay_pdf_1",
            customer_state="Maharashtra",
            db_path=self.db_path,
        )
        pdf = render_invoice_pdf(inv)
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf)
        self.assertIn(b"IGST", pdf)

        client = TestClient(app)
        r_pdf = client.get(f"/api/invoices/{inv['invoice_id']}/pdf", headers=self.hdr_a)
        self.assertEqual(r_pdf.status_code, 200)
        self.assertEqual(r_pdf.headers.get("content-type"), "application/pdf")
        self.assertTrue(r_pdf.content.startswith(b"%PDF-1.4"))
        r_q = client.get(f"/api/invoices/{inv['invoice_id']}/download?format=pdf", headers=self.hdr_a)
        self.assertEqual(r_q.status_code, 200)
        self.assertEqual(client.get(f"/api/invoices/{inv['invoice_id']}/pdf", headers=self.hdr_b).status_code, 404)

    def test_lg06_hash_chained_audit_log_detects_tampering(self):
        append_audit_event(category="billing", action="ev1", actor_user_id=self.uid_a, db_path=self.db_path)
        append_audit_event(category="security", action="ev2", actor_user_id=self.uid_a, db_path=self.db_path)
        self.assertTrue(verify_audit_chain(db_path=self.db_path)["valid"])

        # Tamper directly with row 1
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("UPDATE audit_chain SET action = 'tampered' WHERE seq = 1")
            conn.commit()
        finally:
            conn.close()
        bad = verify_audit_chain(db_path=self.db_path)
        self.assertFalse(bad["valid"])
        self.assertEqual(bad["broken_seq"], 1)

    def test_rl07_request_timeout_middleware_returns_504(self):
        os.environ["REQUEST_TIMEOUT_SECONDS"] = "1"
        sub = FastAPI()
        sub.add_middleware(RequestTimeoutMiddleware)

        @sub.get("/slow")
        async def slow():
            await asyncio.sleep(2.0)
            return {"ok": True}

        client = TestClient(sub)
        r = client.get("/slow")
        self.assertEqual(r.status_code, 504)
        self.assertEqual(r.json()["detail"]["code"], "gateway_timeout")


if __name__ == "__main__":
    unittest.main()
