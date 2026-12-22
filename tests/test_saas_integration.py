"""End-to-end SaaS cross-tenant isolation tests for CDE, Email Outreach, Docs & Downloads."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cde.api import build_cde_router
from app.cde.config import Settings as CDESettings
from app.cde.evidence import EvidenceStore
from app.cde.store import Store as CDEStore
from app.cde.supervisor import Engine as CDEEngine
from app.email_outreach.api import build_email_router
from app.email_outreach.config import EmailOutreachSettings
from app.email_outreach.email_service import EmailOutreachService
from app.main import app as main_app
from app.services.auth import create_session, register_user
from app.services.persistence import init_db, save_company
from app.services.plans import update_plan_config
from app.services.usage import apply_verified_payment_activation, ensure_user_subscription, request_plan_change


class TestSaaSCrossTenantIsolation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "saas_int.db")
        self._orig_db = os.environ.get("DATABASE_PATH")
        self._orig_auth_provider = os.environ.get("AUTH_PROVIDER")
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["AUTH_PROVIDER"] = "local"
        init_db(self.db_path)

        # Register two isolated users (Alpha & Beta)
        self.alpha_reg = register_user(
            full_name="Alpha User",
            email="alpha-iso@example.com",
            password="StrongPass!123",
            confirm_password="StrongPass!123",
            terms_accepted=True,
            db_path=self.db_path,
        )
        self.beta_reg = register_user(
            full_name="Beta User",
            email="beta-iso@example.com",
            password="StrongPass!123",
            confirm_password="StrongPass!123",
            terms_accepted=True,
            db_path=self.db_path,
        )
        self.alpha_uid = self.alpha_reg["user"]["user_id"]
        self.beta_uid = self.beta_reg["user"]["user_id"]
        alpha_tok = create_session(self.alpha_uid, db_path=self.db_path)["access_token"]
        beta_tok = create_session(self.beta_uid, db_path=self.db_path)["access_token"]
        self.alpha_headers = {"Authorization": f"Bearer {alpha_tok}"}
        self.beta_headers = {"Authorization": f"Bearer {beta_tok}"}

        # Upgrade both via verified request_plan_change -> payment webhook activation flow
        for uid, ref in ((self.alpha_uid, "tx_alpha"), (self.beta_uid, "tx_beta")):
            ensure_user_subscription(uid, db_path=self.db_path)
            req_out = request_plan_change(
                uid,
                requested_plan_id="professional",
                billing_cycle="monthly",
                db_path=self.db_path,
            )
            apply_verified_payment_activation(
                transaction_id=req_out["transaction_id"],
                provider="stripe",
                provider_reference=ref,
                event_metadata={"event_id": f"evt_{ref}"},
                db_path=self.db_path,
            )

    def tearDown(self):
        if self._orig_db is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = self._orig_db
        if self._orig_auth_provider is None:
            os.environ.pop("AUTH_PROVIDER", None)
        else:
            os.environ["AUTH_PROVIDER"] = self._orig_auth_provider
        self._tmp.cleanup()

    def test_cde_cross_tenant_isolation_blocks_spoofed_tenant_id(self):
        root = Path(__file__).resolve().parents[1]
        corpus = root / "data" / "evidence" / "sarvam"
        cde_settings = CDESettings(
            corpus_dir=str(root / "data" / "evidence"),
            runs_dir=os.path.join(self._tmp.name, "cde_runs"),
            database_url=f"sqlite:///{Path(self._tmp.name).as_posix()}/cde_iso.db",
            dakini_db_path=self.db_path,
            llm_provider="none",
        )
        store = CDEStore(cde_settings.database_url, cde_settings.runs_dir)
        try:
            eng = CDEEngine(cde_settings, store, evidence=EvidenceStore.from_dir(corpus))
            sub_app = FastAPI()
            sub_app.include_router(build_cde_router(eng, require_auth=True), prefix="/api/cde")
            client = TestClient(sub_app)

            # Unauthenticated rejected
            self.assertEqual(client.get("/api/cde/runs").status_code, 401)

            # Alpha creates ICP and CDE run
            icp_res = client.post(
                "/api/cde/icps",
                headers=self.alpha_headers,
                json={"icp_name": "Alpha Secret ICP", "industry_category": "AI"},
            )
            self.assertEqual(icp_res.status_code, 200)
            icp_id = icp_res.json()["icp_id"]

            run_res = client.post(
                "/api/cde/runs",
                headers=self.alpha_headers,
                json={"company": "Sarvam AI", "website": "https://www.sarvam.ai/", "tenant_id": self.alpha_uid},
            )
            self.assertEqual(run_res.status_code, 200)
            run_id = run_res.json()["run_id"]

            # Beta attempts to spoof tenant_id query param and access Alpha's run/ICP directly
            self.assertEqual(client.get(f"/api/cde/runs?tenant_id={self.alpha_uid}", headers=self.beta_headers).json(), [])
            self.assertEqual(client.get(f"/api/cde/icps?tenant_id={self.alpha_uid}", headers=self.beta_headers).json(), [])
            for suffix in ("", "/detail", "/evidence", "/trace", "/issues", "/report", "/metrics"):
                r = client.get(f"/api/cde/runs/{run_id}{suffix}", headers=self.beta_headers)
                self.assertEqual(r.status_code, 404, f"Expected 404 on /api/cde/runs/{{id}}{suffix}, got {r.status_code}")

            # Beta cannot overwrite Alpha's ICP by ID
            hijack = client.post(
                "/api/cde/icps",
                headers=self.beta_headers,
                json={"icp_id": icp_id, "icp_name": "Hijacked ICP"},
            )
            self.assertEqual(hijack.status_code, 404)
        finally:
            store.engine.dispose()

    def test_email_outreach_cross_tenant_isolation(self):
        # Seed one company owned by Alpha
        save_company(
            {
                "company_id": "comp_alpha_email",
                "company_name": "Alpha Target Co",
                "industry_category": "Digital Marketing",
                "city": "Mumbai",
                "website": "https://alphatarget.example.in",
                "email": "hello@alphatarget.in",
                "verification_status": "verified",
                "lead_quality_score": 88,
                "tenant_id": self.alpha_uid,
                "evidence_items": [
                    {
                        "field_name": "email",
                        "field_value": "hello@alphatarget.in",
                        "source_url": "https://alphatarget.example.in/contact",
                        "evidence_excerpt": "Contact hello@alphatarget.in",
                    }
                ],
            },
            db_path=self.db_path,
        )
        cfg = EmailOutreachSettings(
            db_path=self.db_path,
            email_provider="smtp",
            smtp_host="",
            smtp_port=587,
            smtp_security="starttls",
            smtp_username="",
            smtp_password="",
            smtp_timeout_seconds=5.0,
            from_address="alpha@agency.in",
            from_name="Alpha",
            daily_limit=20,
            send_delay_seconds=0.0,
            max_retries=1,
            retry_base_seconds=0.1,
            cooldown_days=30,
            public_base_url="http://testserver",
            outreach_api_key="",
            allow_local_unauth=False,
            llm_provider="none",
            llm_model="gemini-3.8-flash",
            worker_poll_seconds=2.0,
            default_approval_mode="manual",
        )
        sub_app = FastAPI()
        svc = EmailOutreachService(db_path=self.db_path, settings_factory=lambda: cfg)
        sub_app.include_router(build_email_router(svc, require_user_auth=True), prefix="/api/email")
        client = TestClient(sub_app)

        # Alpha creates sender profile & campaign
        sp = client.post(
            "/api/email/sender-profiles",
            headers=self.alpha_headers,
            json={
                "profile_name": "Alpha Profile",
                "sender_name": "Alpha Sender",
                "sender_email": "alpha@agency.in",
                "company_name": "Alpha Agency",
                "products_services": "Growth Marketing",
                "value_proposition": "Increase qualified B2B pipeline.",
            },
        )
        self.assertEqual(sp.status_code, 200)
        sp_id = sp.json()["profile_id"]

        camp = client.post(
            "/api/email/campaigns",
            headers=self.alpha_headers,
            json={"campaign_name": "Alpha Private Wave", "sender_profile_id": sp_id},
        )
        self.assertEqual(camp.status_code, 200)
        cid = camp.json()["campaign"]["campaign_id"]

        # Beta sees zero Alpha campaigns, zero sender profiles, and gets 404 on Alpha's campaign endpoints
        self.assertEqual(client.get("/api/email/campaigns", headers=self.beta_headers).json(), [])
        self.assertEqual(client.get("/api/email/sender-profiles", headers=self.beta_headers).json(), [])
        self.assertEqual(client.get(f"/api/email/campaigns/{cid}", headers=self.beta_headers).status_code, 404)
        self.assertEqual(client.get(f"/api/email/campaigns/{cid}/messages", headers=self.beta_headers).status_code, 404)
        self.assertEqual(client.get(f"/api/email/campaigns/{cid}/analytics", headers=self.beta_headers).status_code, 404)
        self.assertEqual(client.post(f"/api/email/campaigns/{cid}/pause", headers=self.beta_headers).status_code, 404)
        self.assertEqual(client.delete(f"/api/email/sender-profiles/{sp_id}", headers=self.beta_headers).status_code, 404)

    def test_saas_pages_api_limits_doc_and_download_relative_path(self):
        client = TestClient(main_app)

        # Public docs endpoint serves real docs/API_LIMITS.md
        md = client.get("/api/docs/api-limits.md")
        self.assertEqual(md.status_code, 200)
        self.assertIn("System API Inventory", md.text)
        self.assertIn("2026-12-22", md.text)

        for route in ("/pricing", "/api-docs", "/login", "/signup", "/usage", "/subscription", "/profile"):
            self.assertEqual(client.get(route).status_code, 200, f"Route {route} failed")

        # Unauthenticated /cde redirects cleanly to /login
        r_cde = client.get("/cde", follow_redirects=False)
        self.assertEqual(r_cde.status_code, 302)

        # Relative path download works for owner inside data/exports/<uid>/ and rejects other user
        export_dir = Path("data") / "exports" / self.alpha_uid
        export_dir.mkdir(parents=True, exist_ok=True)
        rel_file = Path("data") / "exports" / self.alpha_uid / "owned.csv"
        rel_file.write_text("a,b\n1,2\n", encoding="utf-8")
        try:
            ok = client.get(f"/api/download?path={rel_file.as_posix()}", headers=self.alpha_headers)
            self.assertEqual(ok.status_code, 200)
            denied = client.get(f"/api/download?path={rel_file.as_posix()}", headers=self.beta_headers)
            self.assertEqual(denied.status_code, 403)
            trav = client.get("/api/download?path=data/../../app/main.py", headers=self.alpha_headers)
            self.assertEqual(trav.status_code, 403)
        finally:
            if rel_file.exists():
                rel_file.unlink()
            if export_dir.exists() and not any(export_dir.iterdir()):
                export_dir.rmdir()


if __name__ == "__main__":
    unittest.main()
