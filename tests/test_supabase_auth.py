"""Unit and integration tests for Supabase Auth (GoTrue REST) integration.

All tests run cleanly offline using ``httpx.MockTransport`` and an isolated
temporary SQLite database — zero live Supabase calls or fabricated credentials.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

import app.main as main_mod
from app.services.persistence import init_db
from app.services.supabase_auth import set_supabase_auth_transport


class _FakeGoTrue:
    """In-memory mock of Supabase GoTrue /auth/v1/* endpoints."""

    def __init__(self):
        self.users_by_email: dict[str, dict] = {}
        self.users_by_token: dict[str, dict] = {}
        self.revoked_tokens: set[str] = set()
        self.last_headers: dict[str, str] = {}

    def handler(self, req: httpx.Request) -> httpx.Response:
        self.last_headers = dict(req.headers)
        if req.headers.get("apikey") != "sb-test-anon-key":
            return httpx.Response(401, json={"msg": "Invalid API key"})

        path = req.url.path
        body = json.loads(req.content.decode("utf-8")) if req.content else {}

        if req.method == "POST" and path == "/auth/v1/signup":
            email = body["email"].lower()
            if email in self.users_by_email:
                return httpx.Response(422, json={"msg": "User already registered"})
            uid = f"sb-uid-{len(self.users_by_email) + 1}"
            user = {
                "id": uid,
                "email": email,
                "email_confirmed_at": "2026-12-22T00:00:00Z",
                "user_metadata": body.get("data") or {},
                "identities": [{"id": uid}],
            }
            tok = f"hdr.{uid}.sig"
            rtok = f"rt_{uid}"
            self.users_by_email[email] = {**user, "_password": body["password"], "_rt": rtok, "_tok": tok}
            self.users_by_token[tok] = user
            return httpx.Response(
                200,
                json={"access_token": tok, "refresh_token": rtok, "token_type": "bearer", "expires_in": 3600, "user": user},
            )

        if req.method == "POST" and path == "/auth/v1/token":
            grant = req.url.params.get("grant_type")
            if grant == "password":
                rec = self.users_by_email.get(body.get("email", "").lower())
                if not rec or rec["_password"] != body.get("password"):
                    return httpx.Response(400, json={"error_description": "Invalid login credentials"})
                user = {k: v for k, v in rec.items() if not k.startswith("_")}
                tok = f"hdr.{rec['id']}.login"
                self.users_by_token[tok] = user
                return httpx.Response(
                    200,
                    json={"access_token": tok, "refresh_token": rec["_rt"], "token_type": "bearer", "expires_in": 3600, "user": user},
                )
            if grant == "refresh_token":
                rt = body.get("refresh_token")
                for rec in self.users_by_email.values():
                    if rec["_rt"] == rt:
                        user = {k: v for k, v in rec.items() if not k.startswith("_")}
                        new_tok = f"hdr.{rec['id']}.refreshed"
                        self.users_by_token[new_tok] = user
                        return httpx.Response(
                            200,
                            json={"access_token": new_tok, "refresh_token": rt, "token_type": "bearer", "expires_in": 3600, "user": user},
                        )
                return httpx.Response(400, json={"error_description": "Invalid Refresh Token"})

        if req.method == "GET" and path == "/auth/v1/user":
            auth = req.headers.get("authorization", "")
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not tok or tok in self.revoked_tokens or tok not in self.users_by_token:
                return httpx.Response(401, json={"msg": "Invalid JWT"})
            return httpx.Response(200, json=self.users_by_token[tok])

        if req.method == "PUT" and path == "/auth/v1/user":
            auth = req.headers.get("authorization", "")
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not tok or tok not in self.users_by_token:
                return httpx.Response(401, json={"msg": "Invalid JWT"})
            user = dict(self.users_by_token[tok])
            if "data" in body:
                user["user_metadata"] = {**(user.get("user_metadata") or {}), **body["data"]}
            if "password" in body:
                self.users_by_email[user["email"]]["_password"] = body["password"]
            self.users_by_token[tok] = user
            return httpx.Response(200, json=user)

        if req.method == "POST" and path == "/auth/v1/logout":
            auth = req.headers.get("authorization", "")
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if tok:
                self.revoked_tokens.add(tok)
            return httpx.Response(204)

        if req.method == "POST" and path == "/auth/v1/recover":
            return httpx.Response(200, json={})

        if req.method == "POST" and path == "/auth/v1/verify":
            if body.get("token_hash") == "valid-recovery-hash":
                return httpx.Response(200, json={"access_token": "hdr.sb-uid-1.login"})
            if body.get("token_hash") == "valid-verify-hash":
                return httpx.Response(200, json={"user": {"id": "sb-uid-1"}})
            return httpx.Response(400, json={"msg": "Token expired"})

        if req.method == "POST" and path == "/auth/v1/resend":
            return httpx.Response(200, json={})

        return httpx.Response(404, json={"msg": f"Unhandled mock route: {req.method} {path}"})


class TestSupabaseAuthIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "sb_auth_test.db")
        self._env_backup = {
            k: os.environ.get(k)
            for k in (
                "DATABASE_PATH",
                "AUTH_PROVIDER",
                "SUPABASE_URL",
                "SUPABASE_ANON_KEY",
                "SUPABASE_KEY",
                "AUTH_ADMIN_EMAILS",
            )
        }
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["AUTH_PROVIDER"] = "supabase"
        os.environ["SUPABASE_URL"] = "https://mockproj.supabase.co"
        os.environ["SUPABASE_ANON_KEY"] = "sb-test-anon-key"
        os.environ.pop("SUPABASE_KEY", None)
        os.environ["AUTH_ADMIN_EMAILS"] = "admin@sb.test"
        init_db(self.db_path)
        self.fake = _FakeGoTrue()
        set_supabase_auth_transport(httpx.MockTransport(self.fake.handler))
        self.client = TestClient(main_mod.app)

    def tearDown(self):
        set_supabase_auth_transport(None)
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_unconfigured_supabase_fails_honestly_with_503(self):
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_ANON_KEY"] = ""
        cfg = self.client.get("/api/auth/config").json()
        self.assertEqual(cfg["auth_provider"], "supabase")
        self.assertFalse(cfg["supabase_configured"])

        r = self.client.post(
            "/api/auth/login",
            json={"email": "u@example.com", "password": "StrongPassword1!"},
        )
        self.assertEqual(r.status_code, 503)
        self.assertIn("SUPABASE_URL", r.text)

    def test_full_supabase_auth_lifecycle_and_shadow_free_plan_provisioning(self):
        cfg = self.client.get("/api/auth/config").json()
        self.assertEqual(cfg["auth_provider"], "supabase")
        self.assertTrue(cfg["supabase_configured"])

        # 1. Signup provisions shadow user + default Free plan
        su = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Asha Verma",
                "email": "asha@sb.test",
                "password": "StrongPassword1!",
                "confirm_password": "StrongPassword1!",
                "terms_accepted": True,
            },
        )
        self.assertEqual(su.status_code, 201, su.text)
        body = su.json()
        self.assertEqual(body["auth_provider"], "supabase")
        self.assertEqual(body["user"]["user_id"], "sb-uid-1")
        self.assertEqual(body["subscription"]["plan_id"], "free")
        self.assertEqual(body["usage"]["monthly"]["credits_limit"], 100)
        tok = body["access_token"]
        rtok = body["refresh_token"]
        self.assertTrue(tok and rtok)

        # Duplicate signup returns 409
        dup = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Asha Two",
                "email": "asha@sb.test",
                "password": "StrongPassword1!",
                "confirm_password": "StrongPassword1!",
                "terms_accepted": True,
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Shadow password_hash must never store plaintext or scrypt hash
        from app.services.persistence import _get_connection
        conn = _get_connection(self.db_path)
        pw_row = conn.execute("SELECT password_hash FROM users WHERE user_id = ?", ("sb-uid-1",)).fetchone()
        conn.close()
        self.assertEqual(pw_row["password_hash"], "supabase_managed")

        # 2. Protected /me & /api/usage work via Bearer token verified by Supabase
        hdr = {"Authorization": f"Bearer {tok}"}
        me = self.client.get("/api/auth/me", headers=hdr)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["email"], "asha@sb.test")
        self.assertEqual(self.client.get("/api/usage", headers=hdr).status_code, 200)

        # 3. Profile update syncs to Supabase and local shadow
        upd = self.client.put("/api/auth/me", headers=hdr, json={"full_name": "Asha K. Verma"})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["user"]["full_name"], "Asha K. Verma")

        # 4. Change password verifies current password first
        bad_cpw = self.client.post(
            "/api/auth/change-password",
            headers=hdr,
            json={"current_password": "WrongPassword1!", "new_password": "NewPassword2!", "confirm_password": "NewPassword2!"},
        )
        self.assertEqual(bad_cpw.status_code, 401)
        ok_cpw = self.client.post(
            "/api/auth/change-password",
            headers=hdr,
            json={"current_password": "StrongPassword1!", "new_password": "NewPassword2!", "confirm_password": "NewPassword2!"},
        )
        self.assertEqual(ok_cpw.status_code, 200)

        # 5. Logout revokes token cleanly
        out = self.client.post("/api/auth/logout", headers=hdr)
        self.assertEqual(out.status_code, 200)
        self.assertTrue(out.json()["session_revoked"])
        self.assertEqual(self.client.get("/api/auth/me", headers=hdr).status_code, 401)

        # 6. Login with new password & refresh token
        bad_login = self.client.post("/api/auth/login", json={"email": "asha@sb.test", "password": "StrongPassword1!"})
        self.assertEqual(bad_login.status_code, 401)
        ok_login = self.client.post("/api/auth/login", json={"email": "asha@sb.test", "password": "NewPassword2!"})
        self.assertEqual(ok_login.status_code, 200)
        ref = self.client.post("/api/auth/refresh", json={"refresh_token": rtok})
        self.assertEqual(ref.status_code, 200)
        self.assertIn("refreshed", ref.json()["access_token"])

        # 7. Forgot password, reset, verify email, resend
        self.assertEqual(self.client.post("/api/auth/forgot-password", json={"email": "asha@sb.test"}).status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/auth/reset-password",
                json={"token": "valid-recovery-hash", "new_password": "ResetPassword3!", "confirm_password": "ResetPassword3!"},
            ).status_code,
            200,
        )
        self.assertEqual(self.client.post("/api/auth/verify-email", json={"token": "valid-verify-hash"}).status_code, 200)
        ref_hdr = {"Authorization": f"Bearer {ref.json()['access_token']}"}
        self.assertEqual(self.client.post("/api/auth/resend-verification", headers=ref_hdr).status_code, 200)


if __name__ == "__main__":
    unittest.main()
