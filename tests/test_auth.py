"""Stage 1 Validation Tests: Authentication, Sessions, Brute-Force Protection & Data Isolation."""
from __future__ import annotations

import os
import secrets
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main_mod
from app.services.auth import hash_token
from app.services.persistence import (
    _get_connection,
    init_db,
    save_company,
    save_crm_destination,
)


class TestStage1Authentication(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "auth_test.db")
        self._orig_db_env = os.environ.get("DATABASE_PATH")
        self._orig_admin_env = os.environ.get("AUTH_ADMIN_EMAILS")
        self._orig_rl_env = os.environ.get("AUTH_RATE_LIMIT_MAX_ATTEMPTS")
        self._orig_outreach_key = os.environ.get("EMAIL_OUTREACH_API_KEY")
        self._orig_auth_provider = os.environ.get("AUTH_PROVIDER")
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["AUTH_PROVIDER"] = "local"
        os.environ["AUTH_ADMIN_EMAILS"] = "admin@dakini.test"
        os.environ["AUTH_RATE_LIMIT_MAX_ATTEMPTS"] = "4"
        os.environ.pop("EMAIL_OUTREACH_API_KEY", None)
        # Re-point main module & email/cde services to isolated test DB
        init_db(self.db_path)
        self.orig_persistence_db = main_mod.DATABASE_PATH
        main_mod.DATABASE_PATH = self.db_path
        self.orig_cde = getattr(main_mod.app.state, "cde_engine", None)
        main_mod.app.state.cde_engine = None
        self.client = TestClient(main_mod.app)

    def tearDown(self):
        main_mod.DATABASE_PATH = self.orig_persistence_db
        main_mod.app.state.cde_engine = self.orig_cde
        for k, v in (
            ("DATABASE_PATH", self._orig_db_env),
            ("AUTH_PROVIDER", self._orig_auth_provider),
            ("AUTH_ADMIN_EMAILS", self._orig_admin_env),
            ("AUTH_RATE_LIMIT_MAX_ATTEMPTS", self._orig_rl_env),
            ("EMAIL_OUTREACH_API_KEY", self._orig_outreach_key),
        ):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _signup(self, name: str, email: str, password: str = "StrongPass1!", terms: bool = True):
        return self.client.post(
            "/api/auth/signup",
            json={
                "full_name": name,
                "email": email,
                "password": password,
                "confirm_password": password,
                "terms_accepted": terms,
            },
        )

    def test_signup_validation_and_duplicate_prevention(self):
        # Missing terms acceptance
        r_terms = self._signup("Alice", "alice@example.com", terms=False)
        self.assertEqual(r_terms.status_code, 422)

        # Invalid email
        r_email = self._signup("Alice", "not-an-email")
        self.assertEqual(r_email.status_code, 422)

        # Weak password
        r_weak = self._signup("Alice", "alice@example.com", password="weak")
        self.assertEqual(r_weak.status_code, 422)

        # Password mismatch
        r_mis = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Alice",
                "email": "alice@example.com",
                "password": "StrongPass1!",
                "confirm_password": "DifferentPass1!",
                "terms_accepted": True,
            },
        )
        self.assertEqual(r_mis.status_code, 422)

        # Valid signup
        r_ok = self._signup("Alice Sharma", "alice@example.com")
        self.assertEqual(r_ok.status_code, 201)
        body = r_ok.json()
        self.assertEqual(body["user"]["email"], "alice@example.com")
        self.assertNotIn("password_hash", body["user"])
        self.assertNotIn("StrongPass1!", r_ok.text)
        self.assertTrue(body.get("access_token"))

        # Verify password is stored hashed in DB (never plaintext)
        conn = _get_connection(self.db_path)
        try:
            row = conn.execute("SELECT password_hash FROM users WHERE email = ?", ("alice@example.com",)).fetchone()
            self.assertTrue(row["password_hash"].startswith("scrypt$"))
            self.assertNotIn("StrongPass1!", row["password_hash"])
        finally:
            conn.close()

        # Duplicate registration rejected (case-insensitive)
        r_dup = self._signup("Alice Again", "ALICE@example.com")
        self.assertEqual(r_dup.status_code, 409)

    def test_login_logout_invalid_creds_and_expired_session(self):
        self._signup("Bob Verma", "bob@example.com")
        self.client.post("/api/auth/logout")

        # Invalid password rejected
        r_bad = self.client.post("/api/auth/login", json={"email": "bob@example.com", "password": "WrongPassword1!"})
        self.assertEqual(r_bad.status_code, 401)

        # Non-existent user returns same 401 status
        r_none = self.client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "WrongPassword1!"})
        self.assertEqual(r_none.status_code, 401)

        # Valid login with remember_me
        r_ok = self.client.post(
            "/api/auth/login",
            json={"email": "bob@example.com", "password": "StrongPass1!", "remember_me": True},
        )
        self.assertEqual(r_ok.status_code, 200)
        token = r_ok.json()["access_token"]
        self.assertTrue(r_ok.json()["remember_me"])

        # Access /me via Bearer token
        me = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["email"], "bob@example.com")

        # Expire the session in DB and confirm rejection
        conn = _get_connection(self.db_path)
        try:
            past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            with conn:
                conn.execute("UPDATE user_sessions SET expires_at = ? WHERE token_hash = ?", (past, hash_token(token)))
        finally:
            conn.close()
        r_exp = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r_exp.status_code, 401)

        # Re-login and logout revokes immediately
        r_ok2 = self.client.post("/api/auth/login", json={"email": "bob@example.com", "password": "StrongPass1!"})
        tok2 = r_ok2.json()["access_token"]
        self.client.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok2}"})
        r_revoked = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok2}"})
        self.assertEqual(r_revoked.status_code, 401)

    def test_brute_force_rate_limit(self):
        self._signup("Cara", "cara@example.com")
        self.client.post("/api/auth/logout")
        for _ in range(4):
            r = self.client.post("/api/auth/login", json={"email": "cara@example.com", "password": "WrongPassword1!"})
            self.assertEqual(r.status_code, 401)
        r_blocked = self.client.post("/api/auth/login", json={"email": "cara@example.com", "password": "StrongPass1!"})
        self.assertEqual(r_blocked.status_code, 429)
        self.assertIn("retry-after", {k.lower() for k in r_blocked.headers.keys()})

    def test_unauthenticated_requests_rejected_across_protected_apis(self):
        fresh = TestClient(main_mod.app)
        protected_gets = [
            "/api/auth/me",
            "/api/auth/history",
            "/api/runs",
            "/api/data/counts",
            "/api/data/qualified",
            "/api/data/phone-leads",
            "/api/data/discovery",
            "/api/stats/phone",
            "/api/export/companies",
            "/api/export/phone-leads",
            "/api/export/excel",
            "/api/crm/destinations",
            "/api/crm/logs",
            "/api/campaign/status",
            "/api/cde/runs",
            "/api/cde/companies",
            "/api/cde/clients",
            "/api/email/campaigns",
            "/api/email/sender-profiles",
            "/api/settings/env",
            "/api/logs/recent",
        ]
        for path in protected_gets:
            resp = fresh.get(path)
            self.assertEqual(resp.status_code, 401, f"Expected 401 for unauthenticated GET {path}, got {resp.status_code}")

        r_scrape = fresh.post("/api/scrape", json={"city": "Pune", "category": "Digital Marketing", "limit": 5})
        self.assertEqual(r_scrape.status_code, 401)

    def test_user_data_isolation_and_path_traversal_block(self):
        r_a = self._signup("User Alpha", "alpha@example.com")
        tok_a = r_a.json()["access_token"]
        uid_a = r_a.json()["user"]["user_id"]

        r_b = self._signup("User Beta", "beta@example.com")
        tok_b = r_b.json()["access_token"]
        uid_b = r_b.json()["user"]["user_id"]

        hdr_a = {"Authorization": f"Bearer {tok_a}"}
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        # Alpha creates a research run, CRM destination, and company record
        q_a = self.client.post("/api/runs", headers=hdr_a, json={"city": "Mumbai", "category": "Digital Marketing", "limit": 10})
        self.assertEqual(q_a.status_code, 200)
        run_a = q_a.json()["run_id"]

        save_company(
            {
                "company_name": "Alpha Secret Agency",
                "website": "https://alphasecret.in",
                "city": "Mumbai",
                "phone": "+919820012345",
                "tenant_id": uid_a,
            },
            db_path=self.db_path,
        )
        # Beta saves a company with the SAME website domain — must not collide or overwrite Alpha!
        save_company(
            {
                "company_name": "Beta Own View",
                "website": "https://alphasecret.in",
                "city": "Mumbai",
                "phone": "+919820012345",
                "tenant_id": uid_b,
            },
            db_path=self.db_path,
        )

        crm_a = save_crm_destination(
            customer_name="Alpha CRM",
            target_url="https://hooks.example.test/alpha",
            tenant_id=uid_a,
            owner_user_id=uid_a,
            db_path=self.db_path,
        )
        dest_a = crm_a["destination_id"]

        # Beta cannot read Alpha's run, company, CRM destination, or history
        self.assertEqual(self.client.get(f"/api/runs/{run_a}", headers=hdr_b).status_code, 404)
        self.assertEqual(self.client.get(f"/api/crm/destinations/{dest_a}", headers=hdr_b).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/crm/destinations/{dest_a}", headers=hdr_b).status_code, 404)

        b_leads = self.client.get("/api/data/qualified", headers=hdr_b).json()
        self.assertEqual(len(b_leads), 1)
        self.assertEqual(b_leads[0]["company_name"], "Beta Own View")

        a_leads = self.client.get("/api/data/qualified", headers=hdr_a).json()
        self.assertEqual(len(a_leads), 1)
        self.assertEqual(a_leads[0]["company_name"], "Alpha Secret Agency")

        # Alpha and Beta both blocked from non-admin /api/settings/env & /api/logs/recent
        self.assertEqual(self.client.get("/api/settings/env", headers=hdr_a).status_code, 403)
        self.assertEqual(self.client.get("/api/logs/recent", headers=hdr_a).status_code, 403)

        # Path traversal attempt on /api/download is blocked
        trav = self.client.get("/api/download", params={"path": "../.env.example"}, headers=hdr_a)
        self.assertEqual(trav.status_code, 403)

        # Admin user can access /api/settings/env and /api/logs/recent
        r_admin = self._signup("Admin User", "admin@dakini.test")
        hdr_admin = {"Authorization": f"Bearer {r_admin.json()['access_token']}"}
        self.assertEqual(self.client.get("/api/settings/env", headers=hdr_admin).status_code, 200)
        self.assertEqual(self.client.get("/api/logs/recent", headers=hdr_admin).status_code, 200)

    def test_forgot_reset_password_and_email_verification_integration(self):
        r = self._signup("Dev User", "dev@example.com")
        old_tok = r.json()["access_token"]
        uid = r.json()["user"]["user_id"]

        # Inject known tokens into DB as hashed values (SMTP is unconfigured in offline test)
        raw_verify = secrets.token_urlsafe(32)
        raw_reset = secrets.token_urlsafe(32)
        exp = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        conn = _get_connection(self.db_path)
        try:
            with conn:
                conn.execute(
                    "UPDATE users SET verification_token_hash = ?, verification_token_expires_at = ?, "
                    "reset_token_hash = ?, reset_token_expires_at = ? WHERE user_id = ?",
                    (hash_token(raw_verify), exp, hash_token(raw_reset), exp, uid),
                )
        finally:
            conn.close()

        # Verify email works once and rejects reuse
        rv1 = self.client.post("/api/auth/verify-email", json={"token": raw_verify})
        self.assertEqual(rv1.status_code, 200)
        self.assertTrue(rv1.json()["verified"])
        rv2 = self.client.post("/api/auth/verify-email", json={"token": raw_verify})
        self.assertEqual(rv2.status_code, 400)

        # Forgot password reports honest unconfigured SMTP state without leaking account existence
        rf = self.client.post("/api/auth/forgot-password", json={"email": "dev@example.com"})
        self.assertEqual(rf.status_code, 200)
        self.assertTrue(rf.json()["accepted"])
        self.assertFalse(rf.json()["email_delivery_configured"])

        # Set a fresh known reset token and confirm reset revokes old session
        raw_reset2 = secrets.token_urlsafe(32)
        conn = _get_connection(self.db_path)
        try:
            with conn:
                conn.execute(
                    "UPDATE users SET reset_token_hash = ?, reset_token_expires_at = ? WHERE user_id = ?",
                    (hash_token(raw_reset2), exp, uid),
                )
        finally:
            conn.close()

        rr = self.client.post(
            "/api/auth/reset-password",
            json={"token": raw_reset2, "new_password": "NewStrongPass2!", "confirm_password": "NewStrongPass2!"},
        )
        self.assertEqual(rr.status_code, 200)

        # Old session revoked
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_tok}"}).status_code, 401)
        # New password works
        r_login = self.client.post("/api/auth/login", json={"email": "dev@example.com", "password": "NewStrongPass2!"})
        self.assertEqual(r_login.status_code, 200)

    @patch("app.main.run_pipeline")
    def test_authenticated_scrape_works_with_tenant_isolation(self, mock_pipe):
        mock_pipe.return_value = {
            "run_id": "run_auth_test",
            "campaign_id": "run_auth_test",
            "requested_city": "Pune",
            "requested_category": "Digital Marketing",
            "discovered": 5,
            "qualified": 1,
            "leads": [
                {
                    "company_name": "Auth Tested Agency",
                    "city": "Pune",
                    "website": "https://authtested.in",
                    "phone": "+919820000001",
                    "lead_quality_score": 88,
                }
            ],
            "csv_file": "data/test.csv",
        }
        r_u = self._signup("Scraper User", "scraper@example.com")
        tok = r_u.json()["access_token"]
        uid = r_u.json()["user"]["user_id"]

        res = self.client.post(
            "/api/scrape",
            headers={"Authorization": f"Bearer {tok}"},
            json={"city": "Pune", "category": "Digital Marketing", "limit": 5, "tenant_id": "spoofed_other_user"},
        )
        self.assertEqual(res.status_code, 200)
        # Verify backend ALWAYS ignored client-spoofed tenant_id and used authenticated user_id
        self.assertEqual(mock_pipe.call_args.kwargs["tenant_id"], uid)


if __name__ == "__main__":
    unittest.main()
