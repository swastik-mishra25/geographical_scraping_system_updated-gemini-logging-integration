"""Modular Product Enhancement Backend Service (System 1 + Shared SaaS).

Covers:
- Onboarding preferences & policy consent version tracking
- Masked live lead preview (email/phone masking + duplicate-unlock credit estimate)
- Per-user duplicate-unlock tracking (user_unlocked_leads)
- Saved lead lists / folders (strict tenant isolation)
- Export history & re-download log
- Invalid / bounced lead reporting & atomic dispute refund workflow
- Self-service SHA-256 hashed user API keys
- Configurable credit package catalog & GST checkout order summary (NO payment simulation)
- In-app notifications
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
import re
import secrets
from typing import Any, Optional
import uuid

from app.config import DATABASE_PATH
from app.services.audit_log import append_audit_event
from app.services.invoices import calculate_gst_breakdown
from app.services.legal_pages import POLICY_VERSION
from app.services.persistence import _DB_LOCK, _get_connection, init_db
from app.services.wallet import ensure_wallet_tables, get_topup_unit_price, get_wallet_summary


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def is_export_verification_required() -> bool:
    """When true, unverified users are blocked from CSV/Excel exports (HTTP 403)."""
    return _bool_env("AUTH_REQUIRE_VERIFIED_EXPORT", False)


# =========================================================================
# Schema Initialization (Idempotent, SQLite WAL fallback safe)
# =========================================================================

def ensure_product_feature_tables(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            user_id TEXT PRIMARY KEY,
            role_title TEXT DEFAULT '',
            default_industry TEXT DEFAULT 'Digital Marketing',
            default_city TEXT DEFAULT '',
            default_state TEXT DEFAULT '',
            default_country TEXT DEFAULT 'India',
            onboarding_completed INTEGER NOT NULL DEFAULT 0,
            onboarding_skipped INTEGER NOT NULL DEFAULT 0,
            policy_version TEXT DEFAULT '',
            policy_accepted_at TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        );
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS saved_lists (
            list_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_saved_lists_user ON saved_lists(user_id, updated_at DESC);")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS saved_list_items (
            list_id TEXT NOT NULL,
            company_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            notes TEXT DEFAULT '',
            added_at TEXT NOT NULL,
            PRIMARY KEY (list_id, company_id)
        );
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS export_history (
            export_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            export_type TEXT NOT NULL,
            city TEXT DEFAULT '',
            category TEXT DEFAULT '',
            row_count INTEGER NOT NULL DEFAULT 0,
            download_url TEXT NOT NULL,
            credits_charged INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_export_history_user ON export_history(user_id, created_at DESC);")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_unlocked_leads (
            user_id TEXT NOT NULL,
            company_id TEXT NOT NULL,
            first_run_id TEXT DEFAULT '',
            unlocked_at TEXT NOT NULL,
            PRIMARY KEY (user_id, company_id)
        );
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS lead_disputes (
            dispute_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            company_id TEXT NOT NULL,
            field_type TEXT NOT NULL DEFAULT 'email',
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            refund_credits INTEGER NOT NULL DEFAULT 0,
            resolution_note TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            resolved_at TEXT DEFAULT ''
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_lead_disputes_user ON lead_disputes(user_id, created_at DESC);")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_api_keys (
            key_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            key_prefix TEXT NOT NULL,
            key_hash TEXT UNIQUE NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            last_used_at TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            revoked_at TEXT DEFAULT ''
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_user_api_keys_user ON user_api_keys(user_id, created_at DESC);")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_notifications (
            notification_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'info',
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            link_url TEXT DEFAULT '',
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_user_notifs_user ON user_notifications(user_id, created_at DESC);")


# =========================================================================
# Contact Masking Helpers (Pre-Unlock Preview Privacy)
# =========================================================================

def mask_email(email: str) -> str:
    e = (email or "").strip()
    if not e or "@" not in e:
        return ""
    local, domain = e.split("@", 1)
    prefix = local[:1] if local else "*"
    return f"{prefix}***@{domain}"


def mask_phone(phone: str) -> str:
    p = (phone or "").strip()
    if not p:
        return ""
    digits = re.sub(r"\D", "", p)
    if len(digits) <= 4:
        return "****"
    prefix = "+91 " if p.startswith("+91") else ("+" if p.startswith("+") else "")
    return f"{prefix}{'*' * max(4, len(digits) - 4)}{digits[-4:]}"


# =========================================================================
# Onboarding Preferences & Policy Consent Version
# =========================================================================

def record_policy_consent(user_id: str, policy_version: str = POLICY_VERSION, db_path: str = DATABASE_PATH) -> None:
    if not user_id:
        return
    init_db(db_path)
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO user_preferences (user_id, policy_version, policy_accepted_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        policy_version = excluded.policy_version,
                        policy_accepted_at = excluded.policy_accepted_at,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, policy_version, now, now),
                )
        finally:
            conn.close()


def get_user_preferences(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            row = conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                return {
                    "user_id": user_id,
                    "role_title": "",
                    "default_industry": "Digital Marketing",
                    "default_city": "",
                    "default_state": "",
                    "default_country": "India",
                    "onboarding_completed": False,
                    "onboarding_skipped": False,
                    "policy_version": POLICY_VERSION,
                    "policy_accepted_at": "",
                    "updated_at": "",
                }
            d = dict(row)
            d["onboarding_completed"] = bool(d.get("onboarding_completed"))
            d["onboarding_skipped"] = bool(d.get("onboarding_skipped"))
            return d
        finally:
            conn.close()


def save_user_preferences(
    user_id: str,
    *,
    role_title: Optional[str] = None,
    default_industry: Optional[str] = None,
    default_city: Optional[str] = None,
    default_state: Optional[str] = None,
    default_country: Optional[str] = None,
    onboarding_completed: Optional[bool] = None,
    onboarding_skipped: Optional[bool] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    current = get_user_preferences(user_id, db_path=db_path)
    now = _utcnow_iso()
    merged = {
        "role_title": (role_title if role_title is not None else current["role_title"]).strip()[:100],
        "default_industry": (default_industry if default_industry is not None else current["default_industry"]).strip()[:100] or "Digital Marketing",
        "default_city": (default_city if default_city is not None else current["default_city"]).strip()[:100],
        "default_state": (default_state if default_state is not None else current["default_state"]).strip()[:100],
        "default_country": (default_country if default_country is not None else current["default_country"]).strip()[:80] or "India",
        "onboarding_completed": int(bool(onboarding_completed if onboarding_completed is not None else current["onboarding_completed"])),
        "onboarding_skipped": int(bool(onboarding_skipped if onboarding_skipped is not None else current["onboarding_skipped"])),
        "policy_version": current.get("policy_version") or POLICY_VERSION,
        "policy_accepted_at": current.get("policy_accepted_at") or "",
    }
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO user_preferences (
                        user_id, role_title, default_industry, default_city, default_state,
                        default_country, onboarding_completed, onboarding_skipped,
                        policy_version, policy_accepted_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        role_title = excluded.role_title,
                        default_industry = excluded.default_industry,
                        default_city = excluded.default_city,
                        default_state = excluded.default_state,
                        default_country = excluded.default_country,
                        onboarding_completed = excluded.onboarding_completed,
                        onboarding_skipped = excluded.onboarding_skipped,
                        updated_at = excluded.updated_at
                    """,
                    (
                        user_id,
                        merged["role_title"],
                        merged["default_industry"],
                        merged["default_city"],
                        merged["default_state"],
                        merged["default_country"],
                        merged["onboarding_completed"],
                        merged["onboarding_skipped"],
                        merged["policy_version"],
                        merged["policy_accepted_at"],
                        now,
                    ),
                )
        finally:
            conn.close()
    return get_user_preferences(user_id, db_path=db_path)


# =========================================================================
# Per-User Duplicate-Unlock Tracking & Masked Live Preview
# =========================================================================

def record_unlocked_leads(
    user_id: str,
    company_ids: list[str],
    run_id: str = "",
    db_path: str = DATABASE_PATH,
) -> int:
    if not user_id or not company_ids:
        return 0
    init_db(db_path)
    now = _utcnow_iso()
    inserted = 0
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                for cid in company_ids:
                    c = str(cid or "").strip()
                    if not c:
                        continue
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO user_unlocked_leads (user_id, company_id, first_run_id, unlocked_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (user_id, c, run_id, now),
                    )
                    inserted += cur.rowcount
        finally:
            conn.close()
    return inserted


def get_unlocked_company_ids(user_id: str, db_path: str = DATABASE_PATH) -> set[str]:
    if not user_id:
        return set()
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            rows = conn.execute(
                "SELECT company_id FROM user_unlocked_leads WHERE user_id = ?",
                (user_id,),
            ).fetchall()
            return {str(r["company_id"]) for r in rows}
        finally:
            conn.close()


def preview_matching_leads(
    *,
    user_id: str,
    available_credits: int,
    city: str = "",
    category: str = "",
    keywords: str = "",
    job_title: str = "",
    company_size: str = "",
    phone_required: bool = False,
    limit: int = 25,
    credit_per_lead: int = 1,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Return count + masked lead preview WITHOUT deducting credits."""
    init_db(db_path)
    unlocked_ids = get_unlocked_company_ids(user_id, db_path=db_path)

    clauses = ["1=1"]
    params: list[Any] = []
    if city.strip():
        clauses.append("LOWER(city) = LOWER(?)")
        params.append(city.strip())
    if category.strip():
        clauses.append("LOWER(industry_category) LIKE LOWER(?)")
        params.append(f"%{category.strip()}%")
    if keywords.strip():
        kw = f"%{keywords.strip()}%"
        clauses.append("(LOWER(company_name) LIKE LOWER(?) OR LOWER(COALESCE(services,'')) LIKE LOWER(?) OR LOWER(COALESCE(industry_subcategory,'')) LIKE LOWER(?))")
        params.extend([kw, kw, kw])
    if job_title.strip():
        clauses.append("LOWER(COALESCE(contact_role,'')) LIKE LOWER(?)")
        params.append(f"%{job_title.strip()}%")
    if company_size.strip():
        clauses.append("LOWER(COALESCE(company_size,'')) LIKE LOWER(?)")
        params.append(f"%{company_size.strip()}%")
    if phone_required:
        clauses.append("COALESCE(phone, '') != ''")

    where_sql = " AND ".join(clauses)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            rows = conn.execute(
                f"""
                SELECT company_id, company_name, industry_category, city, state,
                       website, phone, email, contact_person, contact_role,
                       company_size, lead_quality_score, verification_status
                FROM companies
                WHERE {where_sql}
                ORDER BY lead_quality_score DESC, company_name ASC
                LIMIT 200
                """,
                params,
            ).fetchall()
        finally:
            conn.close()

    total_cached = len(rows)
    already_unlocked_in_match = sum(1 for r in rows if str(r["company_id"]) in unlocked_ids)
    # Estimate requested unlock count
    req_limit = max(1, int(limit))
    if total_cached > 0:
        effective_new = max(0, min(req_limit, total_cached) - min(already_unlocked_in_match, req_limit))
        # If user asks for more than cached, extra leads would come from live scraping
        extra_live = max(0, req_limit - total_cached)
        credits_required = (effective_new + extra_live) * credit_per_lead
    else:
        effective_new = 0
        extra_live = req_limit
        credits_required = req_limit * credit_per_lead

    samples: list[dict[str, Any]] = []
    for r in rows[:5]:
        is_unlocked = str(r["company_id"]) in unlocked_ids
        samples.append({
            "company_id": r["company_id"],
            "company_name": r["company_name"],
            "industry": r["industry_category"],
            "city": r["city"],
            "state": r["state"],
            "company_size": r["company_size"] or "",
            "contact_role": r["contact_role"] or "",
            "lead_quality_score": int(r["lead_quality_score"] or 0),
            "already_unlocked": is_unlocked,
            "email_preview": (r["email"] if is_unlocked else mask_email(r["email"] or "")) or "—",
            "phone_preview": (r["phone"] if is_unlocked else mask_phone(r["phone"] or "")) or "—",
            "has_email": bool((r["email"] or "").strip()),
            "has_phone": bool((r["phone"] or "").strip()),
        })

    sufficient = available_credits >= credits_required
    return {
        "total_cached_matches": total_cached,
        "already_unlocked_count": already_unlocked_in_match,
        "requested_limit": req_limit,
        "estimated_new_live_leads": extra_live,
        "credits_per_lead": credit_per_lead,
        "credits_required": credits_required,
        "available_credits": int(available_credits),
        "sufficient_balance": sufficient,
        "shortfall_credits": max(0, credits_required - int(available_credits)),
        "sample_previews": samples,
        "note": (
            "Cached matches show masked contact previews without spending credits. "
            "If requested limit exceeds cached matches, remaining leads are discovered live on confirmation."
        ),
    }


# =========================================================================
# Saved Lead Lists / Folders (User-Scoped CRUD)
# =========================================================================

def list_saved_lists(user_id: str, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            rows = conn.execute(
                """
                SELECT sl.*, COUNT(sli.company_id) AS item_count
                FROM saved_lists sl
                LEFT JOIN saved_list_items sli ON sl.list_id = sli.list_id
                WHERE sl.user_id = ?
                GROUP BY sl.list_id
                ORDER BY sl.updated_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def create_saved_list(user_id: str, name: str, description: str = "", db_path: str = DATABASE_PATH) -> dict[str, Any]:
    clean_name = (name or "").strip()[:100]
    if not clean_name:
        raise ValueError("List name is required.")
    init_db(db_path)
    list_id = f"lst_{uuid.uuid4().hex[:10]}"
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    "INSERT INTO saved_lists (list_id, user_id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (list_id, user_id, clean_name, (description or "").strip()[:300], now, now),
                )
        finally:
            conn.close()
    return {"list_id": list_id, "user_id": user_id, "name": clean_name, "description": (description or "").strip()[:300], "item_count": 0, "created_at": now, "updated_at": now}


def delete_saved_list(user_id: str, list_id: str, db_path: str = DATABASE_PATH) -> bool:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                own = conn.execute("SELECT 1 FROM saved_lists WHERE list_id = ? AND user_id = ?", (list_id, user_id)).fetchone()
                if not own:
                    return False
                conn.execute("DELETE FROM saved_list_items WHERE list_id = ? AND user_id = ?", (list_id, user_id))
                conn.execute("DELETE FROM saved_lists WHERE list_id = ? AND user_id = ?", (list_id, user_id))
            return True
        finally:
            conn.close()


def add_item_to_saved_list(user_id: str, list_id: str, company_id: str, notes: str = "", db_path: str = DATABASE_PATH) -> dict[str, Any]:
    init_db(db_path)
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            own = conn.execute("SELECT 1 FROM saved_lists WHERE list_id = ? AND user_id = ?", (list_id, user_id)).fetchone()
            if not own:
                raise LookupError("Saved list not found.")
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO saved_list_items (list_id, company_id, user_id, notes, added_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (list_id, company_id.strip(), user_id, (notes or "").strip()[:300], now),
                )
                conn.execute("UPDATE saved_lists SET updated_at = ? WHERE list_id = ?", (now, list_id))
        finally:
            conn.close()
    return {"list_id": list_id, "company_id": company_id.strip(), "notes": (notes or "").strip()[:300], "added_at": now}


def remove_item_from_saved_list(user_id: str, list_id: str, company_id: str, db_path: str = DATABASE_PATH) -> bool:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                cur = conn.execute(
                    "DELETE FROM saved_list_items WHERE list_id = ? AND company_id = ? AND user_id = ?",
                    (list_id, company_id, user_id),
                )
            return cur.rowcount > 0
        finally:
            conn.close()


def get_saved_list_items(user_id: str, list_id: str, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            own = conn.execute("SELECT 1 FROM saved_lists WHERE list_id = ? AND user_id = ?", (list_id, user_id)).fetchone()
            if not own:
                raise LookupError("Saved list not found.")
            rows = conn.execute(
                """
                SELECT i.list_id, i.company_id, i.notes, i.added_at,
                       c.company_name, c.city, c.state, c.industry_category,
                       c.phone, c.email, c.website, c.lead_quality_score
                FROM saved_list_items i
                LEFT JOIN companies c ON i.company_id = c.company_id
                WHERE i.list_id = ? AND i.user_id = ?
                ORDER BY i.added_at DESC
                """,
                (list_id, user_id),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# =========================================================================
# Export History & Free Re-Downloads
# =========================================================================

def record_export(
    *,
    user_id: str,
    export_type: str,
    city: str = "",
    category: str = "",
    row_count: int = 0,
    download_url: str,
    credits_charged: int = 0,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    eid = f"exp_{uuid.uuid4().hex[:10]}"
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO export_history (export_id, user_id, export_type, city, category, row_count, download_url, credits_charged, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (eid, user_id, export_type, city, category, int(row_count), download_url, int(credits_charged), now),
                )
        finally:
            conn.close()
    return {"export_id": eid, "export_type": export_type, "download_url": download_url, "credits_charged": credits_charged, "created_at": now}


def list_export_history(user_id: str, limit: int = 50, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            rows = conn.execute(
                "SELECT * FROM export_history WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, min(200, int(limit)))),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# =========================================================================
# Invalid / Bounced Lead Reporting & Atomic Refund Workflow
# =========================================================================

def flag_invalid_lead(
    *,
    user_id: str,
    company_id: str,
    field_type: str = "email",
    reason: str,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    clean_reason = (reason or "").strip()[:500]
    if not clean_reason:
        raise ValueError("Please provide a reason for reporting this lead.")
    ft = field_type if field_type in {"email", "phone", "website", "company", "other"} else "other"
    init_db(db_path)
    did = f"dsp_{uuid.uuid4().hex[:10]}"
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO lead_disputes (dispute_id, user_id, company_id, field_type, reason, status, refund_credits, resolution_note, created_at, resolved_at)
                    VALUES (?, ?, ?, ?, ?, 'open', 0, '', ?, '')
                    """,
                    (did, user_id, company_id.strip(), ft, clean_reason, now),
                )
        finally:
            conn.close()
    append_audit_event(
        category="dispute",
        action="lead_flagged",
        actor_user_id=user_id,
        subject_id=did,
        payload={"company_id": company_id, "field_type": ft},
        db_path=db_path,
    )
    return {"dispute_id": did, "user_id": user_id, "company_id": company_id, "field_type": ft, "reason": clean_reason, "status": "open", "refund_credits": 0, "created_at": now}


def list_lead_disputes(user_id: Optional[str] = None, limit: int = 50, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            if user_id:
                rows = conn.execute(
                    "SELECT * FROM lead_disputes WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, max(1, min(200, int(limit)))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM lead_disputes ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(200, int(limit))),),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def resolve_lead_dispute(
    *,
    dispute_id: str,
    admin_user_id: str,
    decision: str,
    refund_credits: int = 1,
    resolution_note: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Resolve dispute; if approved, atomically & idempotently credit user's wallet."""
    if decision not in {"approved_refund", "rejected"}:
        raise ValueError("Decision must be 'approved_refund' or 'rejected'.")
    credits = max(0, min(100, int(refund_credits))) if decision == "approved_refund" else 0
    now = _utcnow_iso()
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            ensure_product_feature_tables(conn)
            ensure_wallet_tables(conn)
            row = conn.execute("SELECT * FROM lead_disputes WHERE dispute_id = ?", (dispute_id,)).fetchone()
            if not row:
                conn.execute("ROLLBACK;")
                raise LookupError("Dispute not found.")
            if row["status"] != "open":
                conn.execute("COMMIT;")
                return {**dict(row), "already_resolved": True}
            uid = str(row["user_id"])
            conn.execute(
                """
                UPDATE lead_disputes
                SET status = ?, refund_credits = ?, resolution_note = ?, resolved_at = ?
                WHERE dispute_id = ?
                """,
                (decision, credits, (resolution_note or "").strip()[:300], now, dispute_id),
            )
            if decision == "approved_refund" and credits > 0:
                conn.execute(
                    """
                    INSERT INTO credit_wallets (user_id, balance_credits, lifetime_purchased, lifetime_consumed, updated_at)
                    VALUES (?, ?, 0, 0, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        balance_credits = balance_credits + excluded.balance_credits,
                        updated_at = excluded.updated_at
                    """,
                    (uid, credits, now),
                )
            updated = dict(conn.execute("SELECT * FROM lead_disputes WHERE dispute_id = ?", (dispute_id,)).fetchone())
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    if decision == "approved_refund" and credits > 0:
        create_notification(
            user_id=uid,
            kind="success",
            title="Lead dispute refunded",
            message=f"{credits} credit(s) refunded to your wallet for dispute {dispute_id}.",
            link_url="/credits",
            db_path=db_path,
        )
    append_audit_event(
        category="dispute",
        action=f"dispute_{decision}",
        actor_user_id=admin_user_id,
        subject_id=dispute_id,
        payload={"target_user_id": uid, "refund_credits": credits},
        db_path=db_path,
    )
    return updated


# =========================================================================
# Self-Service Hashed User API Keys
# =========================================================================

def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def create_user_api_key(user_id: str, name: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    clean_name = (name or "").strip()[:80] or "Default API Key"
    raw_key = f"dak_{secrets.token_urlsafe(24)}"
    prefix = raw_key[:10]
    key_hash = _hash_api_key(raw_key)
    key_id = f"key_{uuid.uuid4().hex[:10]}"
    now = _utcnow_iso()
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO user_api_keys (key_id, user_id, name, key_prefix, key_hash, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (key_id, user_id, clean_name, prefix, key_hash, now),
                )
        finally:
            conn.close()
    return {
        "key_id": key_id,
        "name": clean_name,
        "key_prefix": prefix,
        "api_key": raw_key,  # Returned ONCE on creation only!
        "created_at": now,
        "warning": "Store this API key safely — it will not be shown again.",
    }


def list_user_api_keys(user_id: str, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            rows = conn.execute(
                "SELECT key_id, user_id, name, key_prefix, is_active, last_used_at, created_at, revoked_at FROM user_api_keys WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
            return [{**dict(r), "is_active": bool(r["is_active"])} for r in rows]
        finally:
            conn.close()


def revoke_user_api_key(user_id: str, key_id: str, db_path: str = DATABASE_PATH) -> bool:
    init_db(db_path)
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                cur = conn.execute(
                    "UPDATE user_api_keys SET is_active = 0, revoked_at = ? WHERE key_id = ? AND user_id = ? AND is_active = 1",
                    (now, key_id, user_id),
                )
            return cur.rowcount > 0
        finally:
            conn.close()


# =========================================================================
# Credit Package Catalog & Checkout Order Summary (NO Payment Simulation!)
# =========================================================================

def get_credit_packages() -> dict[str, Any]:
    unit_price, currency = get_topup_unit_price()
    raw_override = (os.getenv("CREDIT_PACKAGES_JSON") or "").strip()
    packages: list[dict[str, Any]] = []
    pricing_finalized = False

    if raw_override:
        try:
            parsed = json.loads(raw_override)
            if isinstance(parsed, list) and parsed:
                packages = parsed
                pricing_finalized = True
        except Exception:
            packages = []

    if not packages:
        # Derived strictly from configured PAYG_CREDIT_UNIT_PRICE (never claims market-validated final pricing!)
        packages = [
            {
                "package_id": "pack_500",
                "name": "Starter Pack",
                "credits": 500,
                "base_price": round(500 * unit_price, 2),
                "price_per_credit": round(unit_price, 2),
                "currency": currency,
                "recommended": False,
                "description": "Light prospecting or quick campaign top-up.",
            },
            {
                "package_id": "pack_1500",
                "name": "Growth Pack",
                "credits": 1500,
                "base_price": round(1500 * unit_price, 2),
                "price_per_credit": round(unit_price, 2),
                "currency": currency,
                "recommended": True,
                "description": "Balanced allowance for active weekly lead discovery.",
            },
            {
                "package_id": "pack_5000",
                "name": "Agency Pack",
                "credits": 5000,
                "base_price": round(5000 * unit_price, 2),
                "price_per_credit": round(unit_price, 2),
                "currency": currency,
                "recommended": False,
                "description": "High-volume multi-city lead discovery credits.",
            },
            {
                "package_id": "pack_15000",
                "name": "Scale Pack",
                "credits": 15000,
                "base_price": round(15000 * unit_price, 2),
                "price_per_credit": round(unit_price, 2),
                "currency": currency,
                "recommended": False,
                "description": "Large agency campaigns (contact sales for custom volume terms).",
            },
        ]

    from app.services.payment import get_payment_status_summary
    gw = get_payment_status_summary()
    payment_connected = bool(gw.get("checkout_ready"))

    return {
        "currency": currency,
        "unit_price": unit_price,
        "pricing_finalized": pricing_finalized,
        "pricing_notice": (
            "Package totals are calculated from PAYG_CREDIT_UNIT_PRICE (.env). "
            "Final commercial pricing must be approved before accepting live payments."
            if not pricing_finalized
            else ""
        ),
        "payment_connected": payment_connected,
        "payment_provider": gw.get("provider", "none"),
        "payment_mode": gw.get("mode", "unconfigured"),
        "packages": packages,
    }


def build_checkout_summary(
    *,
    package_id: str,
    user: dict[str, Any],
    buyer_state: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Compute an accurate order & GST summary ONLY — NEVER charges or grants credits."""
    catalog = get_credit_packages()
    pkg = next((p for p in catalog["packages"] if p["package_id"] == package_id), None)
    if not pkg:
        raise LookupError("Credit package not found.")

    base_amount = float(pkg["base_price"])
    gst = calculate_gst_breakdown(
        base_amount,
        currency=pkg.get("currency", catalog["currency"]),
        customer_state=buyer_state,
    )
    wallet = get_wallet_summary(user["user_id"], db_path=db_path)

    from app.services.payment import get_payment_status_summary
    gw = get_payment_status_summary()
    payment_connected = bool(gw.get("checkout_ready"))
    mode = str(gw.get("mode") or "unconfigured")

    return {
        "package": pkg,
        "customer": {
            "user_id": user["user_id"],
            "full_name": user.get("full_name", ""),
            "email": user.get("email", ""),
            "buyer_state": buyer_state or "",
        },
        "wallet_balance_credits": wallet["balance_credits"],
        "tax_breakdown": gst,
        "currency": pkg.get("currency", catalog["currency"]),
        "total_payable": gst["total_amount"],
        "payment_connected": payment_connected,
        "payment_provider": gw.get("provider", "none"),
        "payment_mode": mode,
        "credits_granted": False,
        "notice": (
            f"Razorpay Standard Checkout is ready ({mode.upper()} mode). Credits are granted strictly after verified server-side payment confirmation."
            if payment_connected
            else "Checkout summary only — Razorpay credentials are not configured yet. No payment is collected and no credits are added until verified server-side confirmation."
        ),
    }


# =========================================================================
# In-App Notifications
# =========================================================================

def create_notification(
    *,
    user_id: str,
    title: str,
    message: str,
    kind: str = "info",
    link_url: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    if not user_id:
        return {}
    init_db(db_path)
    nid = f"ntf_{uuid.uuid4().hex[:10]}"
    now = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO user_notifications (notification_id, user_id, kind, title, message, link_url, is_read, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (nid, user_id, kind, title[:120], message[:500], link_url[:200], now),
                )
        finally:
            conn.close()
    return {"notification_id": nid, "title": title, "message": message, "kind": kind, "created_at": now}


def list_notifications(user_id: str, limit: int = 20, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            rows = conn.execute(
                "SELECT * FROM user_notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, min(100, int(limit)))),
            ).fetchall()
            items = [{**dict(r), "is_read": bool(r["is_read"])} for r in rows]
            unread = sum(1 for i in items if not i["is_read"])
            return {"notifications": items, "unread_count": unread}
        finally:
            conn.close()


def mark_notifications_read(user_id: str, notification_id: Optional[str] = None, db_path: str = DATABASE_PATH) -> int:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_product_feature_tables(conn)
            with conn:
                if notification_id:
                    cur = conn.execute(
                        "UPDATE user_notifications SET is_read = 1 WHERE user_id = ? AND notification_id = ?",
                        (user_id, notification_id),
                    )
                else:
                    cur = conn.execute("UPDATE user_notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0", (user_id,))
            return cur.rowcount
        finally:
            conn.close()
