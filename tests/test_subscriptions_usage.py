"""Stage 2 Validation Tests: Subscriptions, Plans, Quotas, Credit Ledger & Atomic Concurrency."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main_mod
from app.services.persistence import _get_connection, init_db
from app.services.usage import (
    QuotaError,
    get_usage_summary,
    reserve_job_quota,
    settle_job_quota,
)


class TestStage2SubscriptionsAndUsage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "saas_test.db")
        self._env_backup = {
            k: os.environ.get(k)
            for k in (
                "DATABASE_PATH",
                "AUTH_PROVIDER",
                "AUTH_ADMIN_EMAILS",
                "PAYMENT_PROVIDER",
                "STRIPE_SECRET_KEY",
                "STRIPE_WEBHOOK_SECRET",
                "EMAIL_OUTREACH_API_KEY",
            )
        }
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["AUTH_PROVIDER"] = "local"
        os.environ["AUTH_ADMIN_EMAILS"] = "admin@saas.test"
        os.environ.pop("PAYMENT_PROVIDER", None)
        os.environ.pop("STRIPE_SECRET_KEY", None)
        os.environ.pop("STRIPE_WEBHOOK_SECRET", None)
        os.environ.pop("EMAIL_OUTREACH_API_KEY", None)
        init_db(self.db_path)
        self.orig_db = main_mod.DATABASE_PATH
        main_mod.DATABASE_PATH = self.db_path
        self.client = TestClient(main_mod.app)

    def tearDown(self):
        main_mod.DATABASE_PATH = self.orig_db
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _signup_token(self, email: str, name: str = "Test User") -> tuple[str, dict[str, str]]:
        r = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": name,
                "email": email,
                "password": "StrongPassword1!",
                "confirm_password": "StrongPassword1!",
                "terms_accepted": True,
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        tok = r.json()["access_token"]
        return r.json()["user"]["user_id"], {"Authorization": f"Bearer {tok}"}

    def _activate_paid_via_verified_webhook(self, hdr: dict[str, str], plan_id: str, cycle: str = "monthly"):
        os.environ["PAYMENT_PROVIDER"] = "stripe"
        os.environ["STRIPE_SECRET_KEY"] = "sk_test_mock_key"
        os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_secret_123"
        req = self.client.post(
            "/api/subscription/change",
            headers=hdr,
            json={"plan_id": plan_id, "billing_cycle": cycle},
        )
        self.assertEqual(req.status_code, 200)
        tx_id = req.json()["transaction_id"]
        payload_bytes = json.dumps({
            "id": f"evt_{tx_id}",
            "transaction_id": tx_id,
            "status": "paid",
            "provider_reference": f"sub_stripe_{plan_id}",
        }).encode("utf-8")
        sig = hmac.new(b"whsec_test_secret_123", payload_bytes, hashlib.sha256).hexdigest()
        wh = self.client.post(
            "/api/subscriptions/webhook/stripe",
            content=payload_bytes,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": f"sha256={sig}"},
        )
        self.assertEqual(wh.status_code, 200, wh.text)
        self.assertTrue(wh.json()["activated"])
        return tx_id

    def test_public_plans_and_default_free_provisioning(self):
        res = self.client.get("/api/plans")
        self.assertEqual(res.status_code, 200)
        plans = {p["plan_id"]: p for p in res.json()["plans"]}
        self.assertEqual(set(plans.keys()), {"free", "starter", "professional", "enterprise"})
        self.assertEqual(plans["free"]["monthly_price"], 0.0)
        # Paid plans must NOT invent fake market-validated prices when env vars are unset
        self.assertIsNone(plans["starter"]["monthly_price"])
        self.assertIsNone(plans["professional"]["monthly_price"])
        self.assertTrue(plans["enterprise"]["is_custom_pricing"])
        self.assertTrue(plans["professional"]["is_highlighted"])
        self.assertFalse(res.json()["payment_gateway"]["configured"])

        uid, hdr = self._signup_token("free1@example.com")
        sub = self.client.get("/api/subscription", headers=hdr).json()
        self.assertEqual(sub["subscription"]["plan_id"], "free")
        self.assertEqual(sub["subscription"]["status"], "active")
        self.assertEqual(sub["plan"]["monthly_credits"], 100)

        usage = self.client.get("/api/usage", headers=hdr).json()
        self.assertEqual(usage["monthly"]["credits_limit"], 100)
        self.assertEqual(usage["monthly"]["credits_remaining"], 100)
        self.assertEqual(usage["daily"]["requests_limit"], 10)

    def test_no_simulated_payment_activation_and_webhook_signature_enforcement(self):
        uid, hdr = self._signup_token("buyer@example.com")

        # Upgrade request with no payment gateway stays pending and DOES NOT activate Pro
        r_chg = self.client.post("/api/subscription/change", headers=hdr, json={"plan_id": "professional", "billing_cycle": "monthly"})
        self.assertEqual(r_chg.status_code, 200)
        body = r_chg.json()
        self.assertFalse(body["activated"])
        self.assertEqual(body["status"], "pending_payment")
        self.assertFalse(body["payment_gateway_configured"])

        # Confirm user is STILL on free
        sub = self.client.get("/api/subscription", headers=hdr).json()
        self.assertEqual(sub["subscription"]["plan_id"], "free")

        # Webhook when unconfigured returns 503
        r_unconf = self.client.post("/api/subscriptions/webhook/stripe", json={"transaction_id": body["transaction_id"], "status": "paid"})
        self.assertEqual(r_unconf.status_code, 503)

        # Configure webhook secret -> invalid signature MUST return 401
        os.environ["PAYMENT_PROVIDER"] = "stripe"
        os.environ["STRIPE_SECRET_KEY"] = "sk_test_123"
        os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_real"
        raw = json.dumps({"transaction_id": body["transaction_id"], "status": "paid"}).encode("utf-8")
        r_bad = self.client.post(
            "/api/subscriptions/webhook/stripe",
            content=raw,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": "bad_sig"},
        )
        self.assertEqual(r_bad.status_code, 401)
        self.assertEqual(self.client.get("/api/subscription", headers=hdr).json()["subscription"]["plan_id"], "free")

        # Valid HMAC signature activates Pro cleanly and idempotently
        good_sig = hmac.new(b"whsec_real", raw, hashlib.sha256).hexdigest()
        r_ok = self.client.post(
            "/api/subscriptions/webhook/stripe",
            content=raw,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": good_sig},
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertTrue(r_ok.json()["activated"])
        self.assertEqual(self.client.get("/api/subscription", headers=hdr).json()["subscription"]["plan_id"], "professional")

        # Replay webhook is idempotent
        r_replay = self.client.post(
            "/api/subscriptions/webhook/stripe",
            content=raw,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": good_sig},
        )
        self.assertEqual(r_replay.status_code, 200)
        self.assertTrue(r_replay.json().get("already_processed"))

        # Enterprise inquiry works without activation
        r_ent = self.client.post(
            "/api/subscription/change",
            headers=hdr,
            json={"plan_id": "enterprise", "organization": "Acme Corp", "notes": "Need 50k credits/mo"},
        )
        self.assertEqual(r_ent.status_code, 200)
        self.assertEqual(r_ent.json()["status"], "contact_requested")
        self.assertFalse(r_ent.json()["activated"])

    def test_plan_enforcement_free_vs_professional(self):
        _, hdr_free = self._signup_token("free_user@example.com")
        _, hdr_pro = self._signup_token("pro_user@example.com")
        self._activate_paid_via_verified_webhook(hdr_pro, "professional")

        # Free blocked from limit > 25
        r_lim = self.client.post("/api/scrape", headers=hdr_free, json={"city": "Pune", "category": "Digital Marketing", "limit": 50})
        self.assertEqual(r_lim.status_code, 403)
        self.assertEqual(r_lim.json()["detail"]["code"], "max_results_exceeded")

        # Free blocked from multi_locality campaign
        r_ml = self.client.post("/api/scrape", headers=hdr_free, json={"city": "Pune", "category": "Digital Marketing", "limit": 10, "multi_locality": True})
        self.assertEqual(r_ml.status_code, 403)

        # Free blocked from Excel export, CRM destination, Email outreach, Client Finder
        self.assertEqual(self.client.get("/api/export/excel", headers=hdr_free).status_code, 403)
        self.assertEqual(
            self.client.post("/api/crm/destinations", headers=hdr_free, json={"customer_name": "X", "target_url": "https://example.test/hook"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/email/campaigns",
                headers=hdr_free,
                json={"campaign_name": "Test", "sender_profile_id": "sp_missing"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/cde/clients/discover", headers=hdr_free, json={"company": "Acme", "website": "https://acme.in"}).status_code,
            403,
        )

        # Pro user allowed for limit=50, Excel export, and CRM destination
        with patch("app.main.run_pipeline") as mock_pipe:
            mock_pipe.return_value = {
                "run_id": "run_pro_1",
                "campaign_id": "run_pro_1",
                "requested_city": "Pune",
                "requested_category": "Digital Marketing",
                "discovered": 50,
                "qualified": 30,
                "leads": [{"company_name": f"Co {i}", "city": "Pune"} for i in range(30)],
                "csv_file": "data/test.csv",
            }
            r_pro_scrape = self.client.post("/api/scrape", headers=hdr_pro, json={"city": "Pune", "category": "Digital Marketing", "limit": 50})
            self.assertEqual(r_pro_scrape.status_code, 200)

        # Pro reserved 50, delivered 30 -> committed 30, refunded 20!
        pro_usage = self.client.get("/api/usage", headers=hdr_pro).json()
        self.assertEqual(pro_usage["monthly"]["credits_used"], 30)
        self.assertEqual(pro_usage["monthly"]["credits_reserved"], 0)
        self.assertEqual(pro_usage["monthly"]["credits_remaining"], 4970)

        self.assertEqual(self.client.get("/api/export/excel", headers=hdr_pro).status_code, 200)
        self.assertEqual(
            self.client.post("/api/crm/destinations", headers=hdr_pro, json={"customer_name": "Pro CRM", "target_url": "https://example.test/pro"}).status_code,
            200,
        )

    def test_failed_job_full_refund_and_partial_job_settlement(self):
        uid, hdr = self._signup_token("refund@example.com")

        with patch("app.main.run_pipeline", side_effect=RuntimeError("Upstream crashed")):
            r_fail = self.client.post("/api/scrape", headers=hdr, json={"city": "Mumbai", "category": "Digital Marketing", "limit": 20})
            self.assertEqual(r_fail.status_code, 500)

        u1 = self.client.get("/api/usage", headers=hdr).json()
        self.assertEqual(u1["monthly"]["credits_used"], 0)
        self.assertEqual(u1["monthly"]["credits_reserved"], 0)
        self.assertEqual(u1["monthly"]["credits_remaining"], 100)
        self.assertEqual(u1["jobs"]["failed"], 1)

        with patch("app.main.run_pipeline") as mock_pipe:
            mock_pipe.return_value = {
                "run_id": "run_part",
                "requested_city": "Mumbai",
                "requested_category": "Digital Marketing",
                "discovered": 20,
                "qualified": 7,
                "leads": [{"company_name": f"L{i}", "city": "Mumbai"} for i in range(7)],
                "csv_file": "data/part.csv",
            }
            r_part = self.client.post("/api/scrape", headers=hdr, json={"city": "Mumbai", "category": "Digital Marketing", "limit": 20})
            self.assertEqual(r_part.status_code, 200)

        u2 = self.client.get("/api/usage", headers=hdr).json()
        self.assertEqual(u2["monthly"]["credits_used"], 7)
        self.assertEqual(u2["monthly"]["credits_reserved"], 0)
        self.assertEqual(u2["monthly"]["credits_remaining"], 93)

        ledger = self.client.get("/api/usage/ledger", headers=hdr).json()["entries"]
        statuses = {e["status"] for e in ledger}
        self.assertIn("refunded", statuses)
        self.assertIn("partial", statuses)

    def test_concurrent_requests_cannot_overspend_or_exceed_concurrency(self):
        uid, hdr = self._signup_token("race@example.com")
        # Raise max_concurrent_jobs to 10 for credit-race test using Starter/admin config
        _, hdr_admin = self._signup_token("admin@saas.test", name="Admin")
        self.client.put(
            "/api/admin/plans/free",
            headers=hdr_admin,
            json={"max_concurrent_jobs": 10, "monthly_credits": 100, "daily_request_limit": 20},
        )

        successes: list[dict] = []
        errors: list[QuotaError] = []
        lock = threading.Lock()

        def _worker():
            try:
                res = reserve_job_quota(
                    uid,
                    job_type="scrape",
                    requested_limit=25,
                    credits_to_reserve=25,
                    db_path=self.db_path,
                )
                with lock:
                    successes.append(res)
            except QuotaError as exc:
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=_worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Exactly 4 x 25 = 100 credits may succeed; 4 must be rejected with 429!
        self.assertEqual(len(successes), 4)
        self.assertEqual(len(errors), 4)
        self.assertTrue(all(e.code == "monthly_credits_exhausted" for e in errors))

        summary = get_usage_summary(uid, db_path=self.db_path)
        self.assertEqual(summary["monthly"]["credits_reserved"], 100)
        self.assertEqual(summary["monthly"]["credits_remaining"], 0)

        # Clean up reservations & confirm concurrency cap of 1 blocks 2nd parallel job
        for s in successes:
            settle_job_quota(s, actual_results=0, actual_credits=0, status="failed", db_path=self.db_path)

        self.client.put("/api/admin/plans/free", headers=hdr_admin, json={"max_concurrent_jobs": 1})
        j1 = reserve_job_quota(uid, job_type="scrape", requested_limit=5, db_path=self.db_path)
        with self.assertRaises(QuotaError) as ctx:
            reserve_job_quota(uid, job_type="scrape", requested_limit=5, db_path=self.db_path)
        self.assertEqual(ctx.exception.code, "concurrent_jobs_exceeded")
        settle_job_quota(j1, actual_results=5, db_path=self.db_path)

    def test_daily_reset_expired_subscription_and_isolation(self):
        uid_a, hdr_a = self._signup_token("iso_a@example.com")
        uid_b, hdr_b = self._signup_token("iso_b@example.com")
        _, hdr_admin = self._signup_token("admin@saas.test", name="Admin")

        # Exhaust daily limit for User A via 10 reservations/settlements
        for _ in range(10):
            r = reserve_job_quota(uid_a, job_type="scrape", requested_limit=1, db_path=self.db_path)
            settle_job_quota(r, actual_results=1, db_path=self.db_path)

        with self.assertRaises(QuotaError) as ctx:
            reserve_job_quota(uid_a, job_type="scrape", requested_limit=1, db_path=self.db_path)
        self.assertEqual(ctx.exception.code, "daily_request_limit_exceeded")

        # User B is completely unaffected!
        u_b = self.client.get("/api/usage", headers=hdr_b).json()
        self.assertEqual(u_b["daily"]["requests_used"], 0)
        self.assertEqual(u_b["monthly"]["credits_used"], 0)

        # Reset daily allowance for User A
        self.client.post(f"/api/admin/usage/reset/{uid_a}?period_type=daily", headers=hdr_admin)
        u_a_reset = self.client.get("/api/usage", headers=hdr_a).json()
        self.assertEqual(u_a_reset["daily"]["requests_used"], 0)
        # Monthly credits remain intact when only daily reset runs!
        self.assertEqual(u_a_reset["monthly"]["credits_used"], 10)

        # Expired paid subscription falls back to Free enforcement
        self._activate_paid_via_verified_webhook(hdr_b, "professional")
        conn = _get_connection(self.db_path)
        try:
            past = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
            with conn:
                conn.execute("UPDATE user_subscriptions SET current_period_end = ? WHERE user_id = ?", (past, uid_b))
        finally:
            conn.close()

        sub_b = self.client.get("/api/subscription", headers=hdr_b).json()
        self.assertEqual(sub_b["subscription"]["status"], "expired")
        self.assertEqual(sub_b["effective_plan"]["plan_id"], "free")
        # Now Excel export is blocked again on expired Pro account!
        self.assertEqual(self.client.get("/api/export/excel", headers=hdr_b).status_code, 403)


if __name__ == "__main__":
    unittest.main()
