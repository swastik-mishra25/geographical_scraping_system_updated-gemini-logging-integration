"""Centralized SaaS Subscription Plan Configuration (Single Source of Truth).

Design rules:
- Pricing is NEVER silently fabricated or claimed to be market-validated.
  Free is $0; Starter and Professional default to ``None`` (unconfigured placeholder)
  until the operator sets ``PLAN_STARTER_MONTHLY_PRICE`` / ``PLAN_PRO_MONTHLY_PRICE``
  (or overrides ``SAAS_PLANS_CONFIG_JSON``) in ``.env``. Enterprise is custom pricing.
- All quota numbers are application-enforced defaults that can be overridden via
  environment variables or updated in the ``subscription_plans`` database table
  without rewriting application logic.
- Both backend enforcement and frontend pricing/comparison views read exclusively
  from this module + database table.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import DATABASE_PATH
from app.services.persistence import _DB_LOCK, _get_connection

CREDIT_COSTS: dict[str, int] = {
    "scrape_per_lead": 1,
    "cde_per_company": 5,
    "client_discovery_per_scan": 3,
    "email_draft_per_message": 1,
    "export_csv": 0,
    "export_excel": 0,
}

CREDIT_POLICY_SUMMARY = (
    "One user action never multiplies charges across internal upstream providers. "
    "Geographical scraping reserves 1 credit per requested lead and settles strictly "
    "for delivered verified leads (unused/failed lead reservations are automatically refunded). "
    "CDE 6-stage research costs 5 credits per company dossier (flat across all stages & retries). "
    "Client Finder costs 3 credits per scan. AI email draft generation costs 1 credit per draft. "
    "CSV/Excel exports consume daily export allowance (0 scraping credits)."
)

# Verbatim reference pricing sourced from https://dakini-ai.com/ (verified 2026-12-22)
REFERENCE_PRICING: dict[str, Any] = {
    "source_url": "https://dakini-ai.com/",
    "operator": "White Mountain Techsoft Private Limited",
    "currency": "INR",
    "currency_symbol": "₹",
    "billing_model": "Pay-As-You-Go · Per Connected Minute",
    "payment_gateway": "Razorpay",
    "support_email": "support@dakini-ai.com",
    "verified_date": "2026-12-22",
    "tiers": [
        {
            "tier_id": "mini",
            "mapped_plan_id": "starter",
            "name": "Dakini Mini",
            "tagline": "Designed for focused teams",
            "rate": 3.1,
            "rate_display": "₹3.1",
            "unit": "per connected minute",
            "is_custom_pricing": False,
            "is_recommended": False,
            "features": [
                "Core natural voices",
                "Core speech recognition",
                "Call recordings and transcripts",
                "Core analytics",
                "Batch calling",
            ],
        },
        {
            "tier_id": "standard",
            "mapped_plan_id": "professional",
            "name": "Dakini Standard",
            "tagline": "Designed for growing operations",
            "rate": 4.5,
            "rate_display": "₹4.5",
            "unit": "per connected minute",
            "is_custom_pricing": False,
            "is_recommended": True,
            "features": [
                "Professional voices",
                "Standard speech recognition",
                "Call recordings and transcripts",
                "Advanced call analytics",
                "Lead qualification",
                "Voicemail detection",
                "Batch calling",
                "Priority support",
            ],
        },
        {
            "tier_id": "apex",
            "mapped_plan_id": "professional",
            "name": "Dakini Apex",
            "tagline": "Designed for outcome-focused teams",
            "rate": 7.8,
            "rate_display": "₹7.8",
            "unit": "per connected minute",
            "is_custom_pricing": False,
            "is_recommended": False,
            "features": [
                "Premium voices",
                "Premium speech recognition",
                "Call recordings and transcripts",
                "Advanced call analytics",
                "Lead qualification",
                "Voicemail detection",
                "Batch calling",
                "Priority support",
            ],
        },
        {
            "tier_id": "enterprise",
            "mapped_plan_id": "enterprise",
            "name": "Dakini Enterprise",
            "tagline": "Tailored pricing for high-volume enterprise needs",
            "rate": None,
            "rate_display": "Custom",
            "unit": "custom volume pricing",
            "is_custom_pricing": True,
            "is_recommended": False,
            "features": [
                "Everything in Apex",
                "Custom usage / volume pricing",
                "Webhook support & custom tools",
                "CRM & Shopify integrations",
                "WhatsApp support",
                "Automatic rescheduling",
                "Dedicated solution architect",
                "Enterprise onboarding & custom SLAs",
            ],
        },
    ],
    "policies": [
        {
            "title": "Cancel Anytime — No Lock-In",
            "detail": "Cancel recurring plans anytime from your account dashboard with zero cancellation penalties. Access continues through the end of the current billing period.",
        },
        {
            "title": "14-Day Money-Back Guarantee",
            "detail": "Newly registered paying customers may request a full refund on their initial subscription plan within 14 calendar days if performance does not meet operational expectations (subject to Acceptable Use Policy).",
        },
        {
            "title": "Outage & Downtime Credits",
            "detail": "Verified service downtime exceeding 24 continuous hours qualifies for proportional service credits or a prorated refund upon review.",
        },
        {
            "title": "Duplicate / Erroneous Charges",
            "detail": "Any duplicate charge caused by a payment gateway glitch or network error is refunded in full upon notification to support@dakini-ai.com (include Organization Name and Transaction ID).",
        },
    ],
}


def _opt_float_env(name: str) -> Optional[float]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
        return round(val, 2) if val >= 0 else None
    except ValueError:
        return None


def _int_env(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def get_default_currency() -> str:
    return (os.getenv("SAAS_BILLING_CURRENCY", "INR").strip().upper() or "INR")[:8]


def _build_default_plans() -> list[dict[str, Any]]:
    """Build baseline plan definitions hydrated from optional environment overrides."""
    currency = get_default_currency()
    starter_mo = _opt_float_env("PLAN_STARTER_MONTHLY_PRICE")
    starter_yr = _opt_float_env("PLAN_STARTER_ANNUAL_PRICE")
    pro_mo = _opt_float_env("PLAN_PRO_MONTHLY_PRICE")
    pro_yr = _opt_float_env("PLAN_PRO_ANNUAL_PRICE")

    defaults: list[dict[str, Any]] = [
        {
            "plan_id": "free",
            "name": "Free",
            "tagline": "Evaluate geographical lead discovery with starter quotas.",
            "monthly_price": 0.0,
            "annual_price": 0.0,
            "currency": currency,
            "is_custom_pricing": False,
            "price_configured": True,
            "is_highlighted": False,
            "is_active": True,
            "contact_sales_required": False,
            "reset_interval": "monthly",
            "monthly_credits": _int_env("PLAN_FREE_MONTHLY_CREDITS", 100, 0),
            "daily_request_limit": _int_env("PLAN_FREE_DAILY_REQUESTS", 10, 1),
            "max_results_per_request": _int_env("PLAN_FREE_MAX_RESULTS", 25, 1),
            "max_concurrent_jobs": _int_env("PLAN_FREE_MAX_CONCURRENT_JOBS", 1, 1),
            "max_cde_per_run": _int_env("PLAN_FREE_MAX_CDE_PER_RUN", 1, 0),
            "max_cities_per_job": 1,
            "max_ai_requests_per_month": _int_env("PLAN_FREE_MAX_AI_REQUESTS", 20, 0),
            "max_exports_per_day": _int_env("PLAN_FREE_MAX_EXPORTS_PER_DAY", 2, 0),
            "history_retention_days": 7,
            "requests_per_minute": _int_env("PLAN_FREE_RPM", 15, 1),
            "sort_order": 1,
            "features": {
                "basic_scraping": True,
                "multi_locality_enabled": False,
                "csv_export_enabled": True,
                "export_excel_enabled": False,
                "crm_sync_enabled": False,
                "email_outreach_enabled": False,
                "advanced_filters_enabled": False,
                "client_finder_enabled": False,
                "priority_processing": False,
                "custom_configuration": False,
                "dedicated_support": False,
                "usage_dashboard_tier": "basic",
                "feature_bullets": [
                    "Basic public-web geographical scraping",
                    "Single city per scraping job",
                    "CSV lead exports (daily cap)",
                    "Basic usage & credit dashboard",
                    "7-day scraping run history",
                ],
            },
        },
        {
            "plan_id": "starter",
            "name": "Starter",
            "tagline": "Higher allowances for growing sales & research teams.",
            "monthly_price": starter_mo,
            "annual_price": starter_yr,
            "currency": currency,
            "is_custom_pricing": False,
            "price_configured": starter_mo is not None,
            "is_highlighted": False,
            "is_active": True,
            "contact_sales_required": False,
            "reset_interval": "monthly",
            "monthly_credits": _int_env("PLAN_STARTER_MONTHLY_CREDITS", 1000, 0),
            "daily_request_limit": _int_env("PLAN_STARTER_DAILY_REQUESTS", 50, 1),
            "max_results_per_request": _int_env("PLAN_STARTER_MAX_RESULTS", 100, 1),
            "max_concurrent_jobs": _int_env("PLAN_STARTER_MAX_CONCURRENT_JOBS", 2, 1),
            "max_cde_per_run": _int_env("PLAN_STARTER_MAX_CDE_PER_RUN", 5, 0),
            "max_cities_per_job": 1,
            "max_ai_requests_per_month": _int_env("PLAN_STARTER_MAX_AI_REQUESTS", 250, 0),
            "max_exports_per_day": _int_env("PLAN_STARTER_MAX_EXPORTS_PER_DAY", 20, 0),
            "history_retention_days": 30,
            "requests_per_minute": _int_env("PLAN_STARTER_RPM", 30, 1),
            "sort_order": 2,
            "features": {
                "basic_scraping": True,
                "multi_locality_enabled": True,
                "csv_export_enabled": True,
                "export_excel_enabled": True,
                "crm_sync_enabled": True,
                "email_outreach_enabled": False,
                "advanced_filters_enabled": False,
                "client_finder_enabled": True,
                "priority_processing": False,
                "custom_configuration": False,
                "dedicated_support": False,
                "usage_dashboard_tier": "standard",
                "feature_bullets": [
                    "Multi-locality deep city campaigns",
                    "CSV & Excel (.xlsx) exports",
                    "CRM & webhook destination sync",
                    "Client Finder portfolio discovery",
                    "30-day scraping run history",
                ],
            },
        },
        {
            "plan_id": "professional",
            "name": "Professional",
            "tagline": "Full-scale discovery, deep CDE research & email outreach.",
            "monthly_price": pro_mo,
            "annual_price": pro_yr,
            "currency": currency,
            "is_custom_pricing": False,
            "price_configured": pro_mo is not None,
            "is_highlighted": True,
            "is_active": True,
            "contact_sales_required": False,
            "reset_interval": "monthly",
            "monthly_credits": _int_env("PLAN_PRO_MONTHLY_CREDITS", 5000, 0),
            "daily_request_limit": _int_env("PLAN_PRO_DAILY_REQUESTS", 250, 1),
            "max_results_per_request": _int_env("PLAN_PRO_MAX_RESULTS", 500, 1),
            "max_concurrent_jobs": _int_env("PLAN_PRO_MAX_CONCURRENT_JOBS", 5, 1),
            "max_cde_per_run": _int_env("PLAN_PRO_MAX_CDE_PER_RUN", 20, 0),
            "max_cities_per_job": 5,
            "max_ai_requests_per_month": _int_env("PLAN_PRO_MAX_AI_REQUESTS", 1500, 0),
            "max_exports_per_day": _int_env("PLAN_PRO_MAX_EXPORTS_PER_DAY", 100, 0),
            "history_retention_days": 180,
            "requests_per_minute": _int_env("PLAN_PRO_RPM", 60, 1),
            "sort_order": 3,
            "features": {
                "basic_scraping": True,
                "multi_locality_enabled": True,
                "csv_export_enabled": True,
                "export_excel_enabled": True,
                "crm_sync_enabled": True,
                "email_outreach_enabled": True,
                "advanced_filters_enabled": True,
                "client_finder_enabled": True,
                "priority_processing": True,
                "custom_configuration": False,
                "dedicated_support": False,
                "usage_dashboard_tier": "advanced",
                "feature_bullets": [
                    "Everything in Starter + higher concurrency",
                    "AI Personalized Email Outreach workspace",
                    "Advanced ICP & qualification filtering",
                    "Extended 180-day scraping history",
                    "Priority queue flag (single-node note documented)",
                ],
            },
        },
        {
            "plan_id": "enterprise",
            "name": "Enterprise",
            "tagline": "Custom allowances, SLA configuration & dedicated onboarding.",
            "monthly_price": None,
            "annual_price": None,
            "currency": currency,
            "is_custom_pricing": True,
            "price_configured": False,
            "is_highlighted": False,
            "is_active": True,
            "contact_sales_required": True,
            "reset_interval": "monthly",
            "monthly_credits": _int_env("PLAN_ENTERPRISE_MONTHLY_CREDITS", 25000, 0),
            "daily_request_limit": _int_env("PLAN_ENTERPRISE_DAILY_REQUESTS", 2000, 1),
            "max_results_per_request": _int_env("PLAN_ENTERPRISE_MAX_RESULTS", 2000, 1),
            "max_concurrent_jobs": _int_env("PLAN_ENTERPRISE_MAX_CONCURRENT_JOBS", 15, 1),
            "max_cde_per_run": _int_env("PLAN_ENTERPRISE_MAX_CDE_PER_RUN", 100, 0),
            "max_cities_per_job": 20,
            "max_ai_requests_per_month": _int_env("PLAN_ENTERPRISE_MAX_AI_REQUESTS", 10000, 0),
            "max_exports_per_day": _int_env("PLAN_ENTERPRISE_MAX_EXPORTS_PER_DAY", 1000, 0),
            "history_retention_days": 365,
            "requests_per_minute": _int_env("PLAN_ENTERPRISE_RPM", 180, 1),
            "sort_order": 4,
            "features": {
                "basic_scraping": True,
                "multi_locality_enabled": True,
                "csv_export_enabled": True,
                "export_excel_enabled": True,
                "crm_sync_enabled": True,
                "email_outreach_enabled": True,
                "advanced_filters_enabled": True,
                "client_finder_enabled": True,
                "priority_processing": True,
                "custom_configuration": True,
                "dedicated_support": True,
                "usage_dashboard_tier": "enterprise",
                "feature_bullets": [
                    "Custom monthly credits & daily request quotas",
                    "Custom pricing & invoicing terms",
                    "Dedicated onboarding & support option",
                    "Custom provider & webhook configuration",
                    "365-day scraping run history retention",
                ],
            },
        },
    ]

    # Optional full JSON override via SAAS_PLANS_CONFIG_JSON
    raw_override = os.getenv("SAAS_PLANS_CONFIG_JSON", "").strip()
    if raw_override:
        try:
            overrides = json.loads(raw_override)
            if isinstance(overrides, dict):
                for plan in defaults:
                    patch_data = overrides.get(plan["plan_id"])
                    if isinstance(patch_data, dict):
                        for k, v in patch_data.items():
                            if k == "features" and isinstance(v, dict):
                                plan["features"].update(v)
                            elif k in plan:
                                plan[k] = v
                        if plan["monthly_price"] is not None:
                            plan["price_configured"] = True
        except Exception:
            pass

    return defaults


def init_saas_tables_and_seed_plans(conn) -> None:
    """Create Stage 2 SaaS tables and seed default subscription plans idempotently."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS subscription_plans (
            plan_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tagline TEXT DEFAULT '',
            monthly_price REAL DEFAULT NULL,
            annual_price REAL DEFAULT NULL,
            currency TEXT NOT NULL DEFAULT 'INR',
            is_custom_pricing INTEGER NOT NULL DEFAULT 0,
            contact_sales_required INTEGER NOT NULL DEFAULT 0,
            is_highlighted INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            reset_interval TEXT NOT NULL DEFAULT 'monthly',
            monthly_credits INTEGER NOT NULL DEFAULT 100,
            daily_request_limit INTEGER NOT NULL DEFAULT 10,
            max_results_per_request INTEGER NOT NULL DEFAULT 25,
            max_concurrent_jobs INTEGER NOT NULL DEFAULT 1,
            max_cde_per_run INTEGER NOT NULL DEFAULT 1,
            max_cities_per_job INTEGER NOT NULL DEFAULT 1,
            max_ai_requests_per_month INTEGER NOT NULL DEFAULT 20,
            max_exports_per_day INTEGER NOT NULL DEFAULT 2,
            history_retention_days INTEGER NOT NULL DEFAULT 7,
            requests_per_minute INTEGER NOT NULL DEFAULT 15,
            features_json TEXT NOT NULL DEFAULT '{}',
            sort_order INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_subscriptions (
            subscription_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL UNIQUE,
            plan_id TEXT NOT NULL,
            billing_cycle TEXT NOT NULL DEFAULT 'monthly',
            status TEXT NOT NULL DEFAULT 'active',
            current_period_start TEXT NOT NULL,
            current_period_end TEXT NOT NULL,
            cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
            cancelled_at TEXT DEFAULT '',
            payment_provider TEXT NOT NULL DEFAULT 'none',
            external_subscription_id TEXT DEFAULT '',
            pending_plan_id TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY(plan_id) REFERENCES subscription_plans(plan_id)
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_user_subs_status ON user_subscriptions(status);")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS usage_periods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            period_type TEXT NOT NULL,
            period_key TEXT NOT NULL,
            credits_used INTEGER NOT NULL DEFAULT 0,
            credits_reserved INTEGER NOT NULL DEFAULT 0,
            requests_count INTEGER NOT NULL DEFAULT 0,
            ai_requests_count INTEGER NOT NULL DEFAULT 0,
            exports_count INTEGER NOT NULL DEFAULT 0,
            jobs_started INTEGER NOT NULL DEFAULT 0,
            jobs_succeeded INTEGER NOT NULL DEFAULT 0,
            jobs_failed INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            UNIQUE(user_id, period_type, period_key),
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_periods_lookup ON usage_periods(user_id, period_type, period_key);")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS usage_ledger (
            entry_id TEXT PRIMARY KEY,
            idempotency_key TEXT UNIQUE NOT NULL,
            user_id TEXT NOT NULL,
            job_id TEXT DEFAULT '',
            action_type TEXT NOT NULL,
            resource_type TEXT NOT NULL DEFAULT 'scraping_credit',
            credits_delta INTEGER NOT NULL DEFAULT 0,
            reserved_amount INTEGER NOT NULL DEFAULT 0,
            settled_amount INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'reserved',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_ledger_user ON usage_ledger(user_id, created_at DESC);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_ledger_job ON usage_ledger(job_id);")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS active_jobs (
            job_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            job_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'running',
            reserved_credits INTEGER NOT NULL DEFAULT 0,
            committed_credits INTEGER NOT NULL DEFAULT 0,
            requested_limit INTEGER NOT NULL DEFAULT 0,
            actual_results INTEGER NOT NULL DEFAULT 0,
            error_message TEXT DEFAULT '',
            started_at TEXT NOT NULL,
            completed_at TEXT DEFAULT '',
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_active_jobs_user_status ON active_jobs(user_id, status);")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS api_request_windows (
            bucket_key TEXT PRIMARY KEY,
            count INTEGER NOT NULL DEFAULT 0,
            window_start REAL NOT NULL DEFAULT 0.0
        );
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS payment_transactions (
            transaction_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            billing_cycle TEXT NOT NULL DEFAULT 'monthly',
            amount REAL DEFAULT NULL,
            currency TEXT NOT NULL DEFAULT 'INR',
            provider TEXT NOT NULL DEFAULT 'none',
            provider_reference TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_provider_setup',
            idempotency_key TEXT UNIQUE NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            buyer_state TEXT DEFAULT '',
            razorpay_order_id TEXT DEFAULT '',
            razorpay_payment_id TEXT DEFAULT '',
            failure_reason TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
    """)
    for col_ddl in (
        "ALTER TABLE payment_transactions ADD COLUMN buyer_state TEXT DEFAULT '';",
        "ALTER TABLE payment_transactions ADD COLUMN razorpay_order_id TEXT DEFAULT '';",
        "ALTER TABLE payment_transactions ADD COLUMN razorpay_payment_id TEXT DEFAULT '';",
        "ALTER TABLE payment_transactions ADD COLUMN failure_reason TEXT DEFAULT '';",
    ):
        try:
            conn.execute(col_ddl)
        except Exception:
            pass
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pay_tx_user ON payment_transactions(user_id, created_at DESC);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pay_tx_rzp_order ON payment_transactions(razorpay_order_id);")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_pay_tx_rzp_payment ON payment_transactions(razorpay_payment_id) WHERE razorpay_payment_id != '';"
    )

    conn.execute("""
        CREATE TABLE IF NOT EXISTS plan_change_requests (
            request_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            current_plan_id TEXT NOT NULL,
            requested_plan_id TEXT NOT NULL,
            billing_cycle TEXT NOT NULL DEFAULT 'monthly',
            request_type TEXT NOT NULL,
            status TEXT NOT NULL,
            notes TEXT DEFAULT '',
            contact_email TEXT DEFAULT '',
            organization TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_plan_req_user ON plan_change_requests(user_id, created_at DESC);")

    # Seed defaults idempotently only when missing (avoids write locks & preserves admin DB edits)
    existing_rows = {
        str(r["plan_id"]): (r["monthly_price"], r["annual_price"])
        for r in conn.execute("SELECT plan_id, monthly_price, annual_price FROM subscription_plans").fetchall()
    }
    defaults = _build_default_plans()
    now_iso = datetime.now(timezone.utc).isoformat()

    # Backfill NULL plan prices from .env without overwriting existing admin-configured prices
    for plan in defaults:
        pid = plan["plan_id"]
        if pid in existing_rows:
            cur_mo, cur_yr = existing_rows[pid]
            if cur_mo is None and plan["monthly_price"] is not None:
                conn.execute(
                    "UPDATE subscription_plans SET monthly_price = ?, updated_at = ? WHERE plan_id = ? AND monthly_price IS NULL",
                    (plan["monthly_price"], now_iso, pid),
                )
            if cur_yr is None and plan["annual_price"] is not None:
                conn.execute(
                    "UPDATE subscription_plans SET annual_price = ?, updated_at = ? WHERE plan_id = ? AND annual_price IS NULL",
                    (plan["annual_price"], now_iso, pid),
                )

    missing = [p for p in defaults if p["plan_id"] not in existing_rows]
    if not missing:
        return
    for plan in missing:
        conn.execute(
            """
            INSERT OR IGNORE INTO subscription_plans (
                plan_id, name, tagline, monthly_price, annual_price, currency,
                is_custom_pricing, contact_sales_required, is_highlighted, is_active,
                reset_interval, monthly_credits, daily_request_limit, max_results_per_request,
                max_concurrent_jobs, max_cde_per_run, max_cities_per_job,
                max_ai_requests_per_month, max_exports_per_day, history_retention_days,
                requests_per_minute, features_json, sort_order, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan["plan_id"],
                plan["name"],
                plan["tagline"],
                plan["monthly_price"],
                plan["annual_price"],
                plan["currency"],
                1 if plan["is_custom_pricing"] else 0,
                1 if plan["contact_sales_required"] else 0,
                1 if plan["is_highlighted"] else 0,
                1 if plan["is_active"] else 0,
                plan["reset_interval"],
                int(plan["monthly_credits"]),
                int(plan["daily_request_limit"]),
                int(plan["max_results_per_request"]),
                int(plan["max_concurrent_jobs"]),
                int(plan["max_cde_per_run"]),
                int(plan["max_cities_per_job"]),
                int(plan["max_ai_requests_per_month"]),
                int(plan["max_exports_per_day"]),
                int(plan["history_retention_days"]),
                int(plan["requests_per_minute"]),
                json.dumps(plan["features"]),
                int(plan["sort_order"]),
                now_iso,
            ),
        )


def _hydrate_plan(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        features = json.loads(d.pop("features_json", "{}") or "{}")
    except Exception:
        features = {}
    d["features"] = features
    d["is_custom_pricing"] = bool(d.get("is_custom_pricing", 0))
    d["contact_sales_required"] = bool(d.get("contact_sales_required", 0))
    d["is_highlighted"] = bool(d.get("is_highlighted", 0))
    d["is_active"] = bool(d.get("is_active", 1))
    d["price_configured"] = (d.get("monthly_price") is not None) and (not d["is_custom_pricing"])
    d["annual_price_configured"] = (d.get("annual_price") is not None) and (not d["is_custom_pricing"])
    return d


def list_plans(active_only: bool = True, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    from app.services.persistence import init_db
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            if active_only:
                rows = conn.execute(
                    "SELECT * FROM subscription_plans WHERE is_active = 1 ORDER BY sort_order ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM subscription_plans ORDER BY sort_order ASC"
                ).fetchall()
            return [_hydrate_plan(r) for r in rows]
        finally:
            conn.close()


def get_plan(plan_id: str, db_path: str = DATABASE_PATH) -> Optional[dict[str, Any]]:
    if not plan_id:
        return None
    from app.services.persistence import init_db
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT * FROM subscription_plans WHERE plan_id = ?",
                (plan_id.strip().lower(),),
            ).fetchone()
            return _hydrate_plan(row) if row else None
        finally:
            conn.close()


def update_plan_config(
    plan_id: str,
    updates: dict[str, Any],
    db_path: str = DATABASE_PATH,
) -> Optional[dict[str, Any]]:
    """Admin-only update to centralized plan pricing or quotas."""
    from app.services.persistence import init_db
    init_db(db_path)
    existing = get_plan(plan_id, db_path=db_path)
    if not existing:
        return None

    allowed = {
        "name", "tagline", "monthly_price", "annual_price", "currency",
        "is_custom_pricing", "contact_sales_required", "is_highlighted", "is_active",
        "reset_interval", "monthly_credits", "daily_request_limit", "max_results_per_request",
        "max_concurrent_jobs", "max_cde_per_run", "max_cities_per_job",
        "max_ai_requests_per_month", "max_exports_per_day", "history_retention_days",
        "requests_per_minute",
    }
    clean: dict[str, Any] = {}
    for k, v in updates.items():
        if k == "features" and isinstance(v, dict):
            merged_feat = {**existing.get("features", {}), **v}
            clean["features_json"] = json.dumps(merged_feat)
        elif k in allowed:
            if k in {"is_custom_pricing", "contact_sales_required", "is_highlighted", "is_active"}:
                clean[k] = 1 if v else 0
            else:
                clean[k] = v

    if not clean:
        return existing
    clean["updated_at"] = datetime.now(timezone.utc).isoformat()
    fields = [f"{k} = ?" for k in clean]
    vals = list(clean.values()) + [plan_id.strip().lower()]
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute(f"UPDATE subscription_plans SET {', '.join(fields)} WHERE plan_id = ?", vals)
        finally:
            conn.close()
    return get_plan(plan_id, db_path=db_path)
