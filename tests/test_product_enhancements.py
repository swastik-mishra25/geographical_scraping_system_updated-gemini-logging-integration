"""Tests for Product Enhancement Features, Policies, Credits/Checkout UI & Tenant Isolation."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.services.persistence import init_db
from app.services.product_features import (
    create_notification,
    mask_email,
    mask_phone,
    record_unlocked_leads,
)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "test_enhancements.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("AUTH_PROVIDER", "local")
    monkeypatch.setenv("AUTH_REQUIRE_EMAIL_VERIFICATION", "false")
    monkeypatch.setenv("AUTH_REQUIRE_VERIFIED_EXPORT", "false")
    monkeypatch.setenv("AUTH_ADMIN_EMAILS", "admin@test.local")
    monkeypatch.setenv("AUTH_GOOGLE_OAUTH_ENABLED", "false")
    monkeypatch.setenv("PAYG_CREDIT_UNIT_PRICE", "2.0")
    init_db(db_file)

    # Seed two cached companies for preview testing
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        INSERT INTO companies (company_id, company_name, industry_category, city, state, phone, email, contact_role, company_size, lead_quality_score, verification_status, tenant_id, created_at, updated_at)
        VALUES
          ('cmp_1', 'Alpha Digital', 'Digital Marketing', 'Bhubaneswar', 'Odisha', '+91 9876543210', 'john@alphadigital.in', 'Founder', 'small', 88, 'verified', 'default', '2026-12-26T00:00:00+00:00', '2026-12-26T00:00:00+00:00'),
          ('cmp_2', 'Beta SEO Labs', 'Digital Marketing', 'Bhubaneswar', 'Odisha', '+91 9123456789', 'sara@betaseo.in', 'Director', 'medium', 82, 'verified', 'default', '2026-12-26T00:00:00+00:00', '2026-12-26T00:00:00+00:00')
        """
    )
    conn.commit()
    conn.close()
    return db_file


def _signup_and_login(client: TestClient, name: str, email: str, password: str = "StrongPass1"):
    r = client.post(
        "/api/auth/signup",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "terms_accepted": True,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["user"], r.json()["access_token"]


def test_new_pages_and_policy_routes_return_200(isolated_env):
    client = TestClient(app)
    for path in ["/credits", "/checkout", "/help", "/billing-policy", "/terms", "/privacy", "/refund", "/cookies", "/acceptable-use"]:
        r = client.get(path)
        assert r.status_code == 200, f"{path} returned {r.status_code}"
    assert "Credits &amp; Billing Policy" in client.get("/billing-policy").text
    assert "Buy Credits" in client.get("/credits").text
    assert "Payment Integration Notice" in client.get("/checkout").text
    assert "Frequently Asked Questions" in client.get("/help").text


def test_masking_helpers():
    assert mask_email("john.doe@company.com") == "j***@company.com"
    assert mask_email("") == ""
    assert mask_phone("+91 9876543210") == "+91 ********3210"
    assert mask_phone("123") == "****"


def test_onboarding_preferences_and_policy_consent(isolated_env):
    client = TestClient(app)
    user, tok = _signup_and_login(client, "Alice User", "alice@test.local")
    hdr = {"Authorization": f"Bearer {tok}"}

    r0 = client.get("/api/auth/preferences", headers=hdr)
    assert r0.status_code == 200
    assert r0.json()["preferences"]["policy_version"] == "2026-12-26"
    assert r0.json()["preferences"]["onboarding_completed"] is False

    r1 = client.put(
        "/api/auth/preferences",
        json={"role_title": "Agency Owner", "default_city": "Mumbai", "onboarding_completed": True},
        headers=hdr,
    )
    assert r1.status_code == 200
    prefs = r1.json()["preferences"]
    assert prefs["role_title"] == "Agency Owner"
    assert prefs["default_city"] == "Mumbai"
    assert prefs["onboarding_completed"] is True


def test_google_oauth_returns_503_when_unconfigured(isolated_env):
    client = TestClient(app)
    r = client.get("/api/auth/oauth/google", follow_redirects=False)
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "google_oauth_not_configured"


def test_preview_masked_leads_and_duplicate_unlock_protection(isolated_env):
    anon = TestClient(app)
    assert anon.post("/api/scrape/preview", json={"city": "Bhubaneswar"}).status_code == 401

    client = TestClient(app)
    user, tok = _signup_and_login(client, "Bob User", "bob@test.local")
    hdr = {"Authorization": f"Bearer {tok}"}

    r1 = client.post(
        "/api/scrape/preview",
        json={"city": "Bhubaneswar", "category": "Digital Marketing", "limit": 2},
        headers=hdr,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["total_cached_matches"] == 2
    assert d1["already_unlocked_count"] == 0
    assert d1["credits_required"] == 2
    sample = d1["sample_previews"][0]
    assert sample["email_preview"] == "j***@alphadigital.in"
    assert sample["phone_preview"].endswith("3210")

    # Mark cmp_1 unlocked -> credits required drops by 1 and email unmasks for Bob
    record_unlocked_leads(user["user_id"], ["cmp_1"], run_id="run_test", db_path=isolated_env)
    r2 = client.post(
        "/api/scrape/preview",
        json={"city": "Bhubaneswar", "category": "Digital Marketing", "limit": 2},
        headers=hdr,
    )
    d2 = r2.json()
    assert d2["already_unlocked_count"] == 1
    assert d2["credits_required"] == 1
    assert d2["sample_previews"][0]["email_preview"] == "john@alphadigital.in"


def test_saved_lists_crud_and_tenant_isolation(isolated_env):
    client = TestClient(app)
    _, tok_a = _signup_and_login(client, "User A", "a@test.local")
    _, tok_b = _signup_and_login(client, "User B", "b@test.local")
    ha = {"Authorization": f"Bearer {tok_a}"}
    hb = {"Authorization": f"Bearer {tok_b}"}

    rc = client.post("/api/lists", json={"name": "Top Odisha Agencies"}, headers=ha)
    assert rc.status_code == 200
    lid = rc.json()["list"]["list_id"]

    assert client.post(f"/api/lists/{lid}/items", json={"company_id": "cmp_1"}, headers=ha).status_code == 200
    assert len(client.get(f"/api/lists/{lid}/items", headers=ha).json()["items"]) == 1

    # User B must NOT see, add, or delete User A's list
    assert client.get(f"/api/lists/{lid}/items", headers=hb).status_code == 404
    assert client.post(f"/api/lists/{lid}/items", json={"company_id": "cmp_2"}, headers=hb).status_code == 404
    assert client.delete(f"/api/lists/{lid}", headers=hb).status_code == 404

    # Cleanup by owner
    assert client.delete(f"/api/lists/{lid}", headers=ha).status_code == 200


def test_export_history_and_optional_verification_gate(isolated_env, monkeypatch: pytest.MonkeyPatch):
    client = TestClient(app)
    _, tok = _signup_and_login(client, "Exp User", "exp@test.local")
    hdr = {"Authorization": f"Bearer {tok}"}

    r_exp = client.get("/api/export/companies?city=Bhubaneswar", headers=hdr)
    assert r_exp.status_code == 200
    hist = client.get("/api/exports/history", headers=hdr)
    assert hist.status_code == 200
    assert len(hist.json()["exports"]) == 1
    assert hist.json()["exports"][0]["credits_charged"] == 0

    # Turn on export verification gate -> unverified user gets 403
    monkeypatch.setenv("AUTH_REQUIRE_VERIFIED_EXPORT", "true")
    blocked = client.get("/api/export/companies?city=Bhubaneswar", headers=hdr)
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "email_verification_required_for_export"


def test_invalid_lead_dispute_and_idempotent_refund(isolated_env):
    client = TestClient(app)
    user, tok_u = _signup_and_login(client, "Dispute User", "disp@test.local")
    _, tok_admin = _signup_and_login(client, "Admin", "admin@test.local")
    hu = {"Authorization": f"Bearer {tok_u}"}
    ha = {"Authorization": f"Bearer {tok_admin}"}

    rf = client.post("/api/leads/cmp_1/flag", json={"field_type": "email", "reason": "Bounced 550 mailbox not found"}, headers=hu)
    assert rf.status_code == 200
    did = rf.json()["dispute"]["dispute_id"]

    # Non-admin blocked from resolving
    assert client.post(f"/api/admin/disputes/{did}/resolve", json={"decision": "approved_refund", "refund_credits": 2}, headers=hu).status_code == 403

    # Admin resolves -> wallet gets 2 credits
    res1 = client.post(f"/api/admin/disputes/{did}/resolve", json={"decision": "approved_refund", "refund_credits": 2}, headers=ha)
    assert res1.status_code == 200
    assert res1.json()["dispute"]["status"] == "approved_refund"
    assert client.get("/api/wallet", headers=hu).json()["balance_credits"] == 2

    # Second resolve attempt is idempotent -> balance stays 2 (never double-refunds!)
    res2 = client.post(f"/api/admin/disputes/{did}/resolve", json={"decision": "approved_refund", "refund_credits": 2}, headers=ha)
    assert res2.status_code == 200
    assert res2.json()["dispute"]["already_resolved"] is True
    assert client.get("/api/wallet", headers=hu).json()["balance_credits"] == 2


def test_user_api_keys_hashed_and_revocable(isolated_env):
    client = TestClient(app)
    _, tok = _signup_and_login(client, "Key User", "key@test.local")
    hdr = {"Authorization": f"Bearer {tok}"}

    rc = client.post("/api/auth/api-keys", json={"name": "CI Script"}, headers=hdr)
    assert rc.status_code == 200
    raw_key = rc.json()["api_key"]
    key_id = rc.json()["key_id"]
    assert raw_key.startswith("dak_")

    # List never returns plaintext key
    listed = client.get("/api/auth/api-keys", headers=hdr).json()["api_keys"]
    assert len(listed) == 1
    assert "api_key" not in listed[0]

    # DB never contains plaintext key
    conn = sqlite3.connect(isolated_env)
    stored = conn.execute("SELECT key_hash FROM user_api_keys WHERE key_id = ?", (key_id,)).fetchone()[0]
    conn.close()
    assert stored != raw_key

    assert client.delete(f"/api/auth/api-keys/{key_id}", headers=hdr).status_code == 200
    assert client.get("/api/auth/api-keys", headers=hdr).json()["api_keys"][0]["is_active"] is False


def test_credits_packages_and_checkout_never_simulate_payment(isolated_env):
    client = TestClient(app)
    _, tok = _signup_and_login(client, "Buyer", "buyer@test.local")
    hdr = {"Authorization": f"Bearer {tok}"}

    pk = client.get("/api/credits/packages")
    assert pk.status_code == 200
    pkgs = pk.json()["packages"]
    assert len(pkgs) >= 3
    assert pk.json()["payment_connected"] is False

    co = client.post("/api/checkout/summary", json={"package_id": "pack_1500", "buyer_state": "Karnataka"}, headers=hdr)
    assert co.status_code == 200
    d = co.json()
    assert d["credits_granted"] is False
    assert d["payment_connected"] is False
    assert d["total_payable"] > 0
    assert d["tax_breakdown"]["cgst_amount"] > 0
    assert d["tax_breakdown"]["sgst_amount"] > 0
    # Wallet stays 0!
    assert client.get("/api/wallet", headers=hdr).json()["balance_credits"] == 0


def test_notifications_flow(isolated_env):
    client = TestClient(app)
    user, tok = _signup_and_login(client, "Notif User", "notif@test.local")
    hdr = {"Authorization": f"Bearer {tok}"}

    create_notification(user_id=user["user_id"], title="Job Done", message="25 leads ready", db_path=isolated_env)
    n1 = client.get("/api/notifications", headers=hdr).json()
    assert n1["unread_count"] == 1
    assert client.post("/api/notifications/read", json={}, headers=hdr).json()["updated"] == 1
    assert client.get("/api/notifications", headers=hdr).json()["unread_count"] == 0
