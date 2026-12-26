"""Centralized SaaS Subscription, Usage Tracking, Quota Enforcement & Credit Ledger Service.

All quota checks and credit reservations execute inside SQLite ``BEGIN IMMEDIATE``
transactions so concurrent requests cannot race past limits or double-spend credits.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.config import DATABASE_PATH
from app.logging_config import log_execution
from app.services.payment import get_payment_provider, get_payment_status_summary
from app.services.persistence import _DB_LOCK, _get_connection, init_db
from app.services.plans import CREDIT_COSTS, CREDIT_POLICY_SUMMARY, get_plan, list_plans

usage_logger = logging.getLogger("dakini.usage")


# =========================================================================
# Exceptions
# =========================================================================

class QuotaError(Exception):
    """Raised when a user's subscription plan or usage quota blocks an operation."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 429,
        code: str = "quota_exceeded",
        details: Optional[dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


# =========================================================================
# Period & Reset Helpers (UTC)
# =========================================================================

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _daily_period_key(dt: Optional[datetime] = None) -> str:
    d = dt or _utcnow()
    return d.strftime("%Y-%m-%d")


def _monthly_period_key(dt: Optional[datetime] = None) -> str:
    d = dt or _utcnow()
    return d.strftime("%Y-%m")


def _next_daily_reset_iso(dt: Optional[datetime] = None) -> str:
    d = dt or _utcnow()
    nxt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1)
    return nxt.isoformat()


def _next_monthly_reset_iso(dt: Optional[datetime] = None) -> str:
    d = dt or _utcnow()
    if d.month == 12:
        nxt = datetime(d.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        nxt = datetime(d.year, d.month + 1, 1, tzinfo=timezone.utc)
    return nxt.isoformat()


def _stale_job_minutes() -> int:
    raw = os.getenv("SAAS_STALE_JOB_MINUTES", "60").strip()
    try:
        return max(5, int(raw))
    except ValueError:
        return 60


def _ensure_period_row(conn: sqlite3.Connection, user_id: str, period_type: str, period_key: str, now_iso: str) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO usage_periods (
            user_id, period_type, period_key, updated_at
        ) VALUES (?, ?, ?, ?)
        """,
        (user_id, period_type, period_key, now_iso),
    )


def _cleanup_stale_jobs_tx(conn: sqlite3.Connection, user_id: str, now: datetime) -> None:
    """Release reservations from crashed jobs older than SAAS_STALE_JOB_MINUTES."""
    cutoff = (now - timedelta(minutes=_stale_job_minutes())).isoformat()
    stale_rows = conn.execute(
        """
        SELECT job_id, reserved_credits FROM active_jobs
        WHERE user_id = ? AND status = 'running' AND started_at < ?
        """,
        (user_id, cutoff),
    ).fetchall()
    if not stale_rows:
        return
    m_key = _monthly_period_key(now)
    now_iso = now.isoformat()
    _ensure_period_row(conn, user_id, "monthly", m_key, now_iso)
    for row in stale_rows:
        res_cred = int(row["reserved_credits"] or 0)
        conn.execute(
            "UPDATE active_jobs SET status = 'failed', error_message = 'Stale job expired and reservation released.', completed_at = ? WHERE job_id = ?",
            (now_iso, row["job_id"]),
        )
        if res_cred > 0:
            conn.execute(
                """
                UPDATE usage_periods
                SET credits_reserved = MAX(0, credits_reserved - ?),
                    jobs_failed = jobs_failed + 1,
                    updated_at = ?
                WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?
                """,
                (res_cred, now_iso, user_id, m_key),
            )
        conn.execute(
            "UPDATE usage_ledger SET status = 'refunded', credits_delta = 0, updated_at = ? WHERE job_id = ? AND status = 'reserved'",
            (now_iso, row["job_id"]),
        )


# =========================================================================
# Subscription Provisioning & Lifecycle
# =========================================================================

def ensure_user_subscription(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    """Ensure every user has a valid subscription row (defaults to ``free``)."""
    init_db(db_path)
    now = _utcnow()
    now_iso = now.isoformat()
    period_end = (now + timedelta(days=30)).isoformat()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT * FROM user_subscriptions WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if not row:
                sub_id = f"sub_{uuid.uuid4().hex[:14]}"
                with conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO user_subscriptions (
                            subscription_id, user_id, plan_id, billing_cycle, status,
                            current_period_start, current_period_end,
                            payment_provider, created_at, updated_at
                        ) VALUES (?, ?, 'free', 'monthly', 'active', ?, ?, 'none', ?, ?)
                        """,
                        (sub_id, user_id, now_iso, period_end, now_iso, now_iso),
                    )
                row = conn.execute(
                    "SELECT * FROM user_subscriptions WHERE user_id = ?",
                    (user_id,),
                ).fetchone()

            if not row:
                raise RuntimeError(f"Could not provision subscription for user {user_id}")

            sub = dict(row)
            # Check expiration on paid subscriptions & handle cancel_at_period_end / monthly rollover
            try:
                end_dt = datetime.fromisoformat(str(sub["current_period_end"]).replace("Z", "+00:00"))
                if end_dt.tzinfo is None:
                    end_dt = end_dt.replace(tzinfo=timezone.utc)
            except Exception:
                end_dt = now + timedelta(days=30)

            if end_dt <= now:
                if sub["plan_id"] == "free":
                    # Auto-roll free plan period forward
                    new_end = (now + timedelta(days=30)).isoformat()
                    with conn:
                        conn.execute(
                            "UPDATE user_subscriptions SET current_period_start = ?, current_period_end = ?, updated_at = ? WHERE user_id = ?",
                            (now_iso, new_end, now_iso, user_id),
                        )
                    sub["current_period_start"] = now_iso
                    sub["current_period_end"] = new_end
                elif bool(sub.get("cancel_at_period_end")):
                    # Downgrade to free cleanly at end of paid period
                    new_end = (now + timedelta(days=30)).isoformat()
                    with conn:
                        conn.execute(
                            """
                            UPDATE user_subscriptions
                            SET plan_id = 'free', status = 'active', cancel_at_period_end = 0,
                                current_period_start = ?, current_period_end = ?, updated_at = ?
                            WHERE user_id = ?
                            """,
                            (now_iso, new_end, now_iso, user_id),
                        )
                    sub.update({"plan_id": "free", "status": "active", "cancel_at_period_end": 0, "current_period_end": new_end})
                elif sub["status"] in ("active", "trialing"):
                    with conn:
                        conn.execute(
                            "UPDATE user_subscriptions SET status = 'expired', updated_at = ? WHERE user_id = ?",
                            (now_iso, user_id),
                        )
                    sub["status"] = "expired"
        finally:
            conn.close()

    plan = get_plan(sub["plan_id"], db_path=db_path) or get_plan("free", db_path=db_path)
    # Expired paid subscription safely drops effective enforcement back to Free allowances until renewed
    effective_plan = plan if sub["status"] in ("active", "trialing") else (get_plan("free", db_path=db_path) or plan)
    sub["cancel_at_period_end"] = bool(sub.get("cancel_at_period_end", 0))
    sub["plan_name"] = plan["name"] if plan else sub["plan_id"].title()
    sub["effective_plan_id"] = effective_plan["plan_id"] if effective_plan else "free"
    sub["effective_plan"] = effective_plan
    sub["plan"] = plan
    return sub


def get_subscription_details(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    sub = ensure_user_subscription(user_id, db_path=db_path)
    requests = list_plan_change_requests(user_id, limit=20, db_path=db_path)
    txs = list_payment_transactions(user_id, limit=20, db_path=db_path)
    return {
        "subscription": {k: v for k, v in sub.items() if k not in ("plan", "effective_plan")},
        "plan": sub["plan"],
        "effective_plan": sub["effective_plan"],
        "payment_gateway": get_payment_status_summary(),
        "pending_requests": [r for r in requests if r["status"] in ("pending_payment", "scheduled", "contact_requested")],
        "recent_requests": requests,
        "transactions": txs,
    }


def request_plan_change(
    user_id: str,
    *,
    requested_plan_id: str,
    billing_cycle: str = "monthly",
    notes: str = "",
    contact_email: str = "",
    organization: str = "",
    buyer_state: str = "",
    return_url: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Handle Free activation, downgrades, Enterprise inquiries, and paid upgrade requests safely.

    CRITICAL: Never activates a paid subscription without verified payment confirmation.
    """
    init_db(db_path)
    target_id = (requested_plan_id or "").strip().lower()
    cycle = (billing_cycle or "monthly").strip().lower()
    if cycle not in ("monthly", "annual", "custom"):
        raise QuotaError("Invalid billing cycle. Choose 'monthly' or 'annual'.", status_code=422, code="invalid_billing_cycle")

    target_plan = get_plan(target_id, db_path=db_path)
    if not target_plan or not target_plan.get("is_active"):
        raise QuotaError(f"Subscription plan '{requested_plan_id}' was not found.", status_code=404, code="plan_not_found")

    sub = ensure_user_subscription(user_id, db_path=db_path)
    curr_plan_id = sub["plan_id"]
    now = _utcnow()
    now_iso = now.isoformat()
    req_id = f"preq_{uuid.uuid4().hex[:12]}"

    # 1. Enterprise Contact Sales inquiry
    if target_plan.get("is_custom_pricing") or target_plan.get("contact_sales_required"):
        with _DB_LOCK:
            conn = _get_connection(db_path)
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO plan_change_requests (
                            request_id, user_id, current_plan_id, requested_plan_id,
                            billing_cycle, request_type, status, notes, contact_email,
                            organization, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 'custom', 'enterprise_inquiry', 'contact_requested', ?, ?, ?, ?, ?)
                        """,
                        (req_id, user_id, curr_plan_id, target_id, notes[:1000], contact_email[:254], organization[:200], now_iso, now_iso),
                    )
            finally:
                conn.close()
        return {
            "request_id": req_id,
            "status": "contact_requested",
            "activated": False,
            "message": "Enterprise inquiry submitted. Our sales team will follow up to configure custom pricing and limits.",
            "subscription": get_subscription_details(user_id, db_path=db_path)["subscription"],
        }

    # 2. Already on requested active plan
    if curr_plan_id == target_id and sub["status"] == "active" and sub["billing_cycle"] == cycle and not sub["cancel_at_period_end"]:
        return {
            "request_id": "",
            "status": "unchanged",
            "activated": False,
            "message": f"You are already on the {target_plan['name']} ({cycle}) plan.",
            "subscription": get_subscription_details(user_id, db_path=db_path)["subscription"],
        }

    # 3. Downgrade to Free (always allowed without payment!)
    if target_id == "free":
        with _DB_LOCK:
            conn = _get_connection(db_path)
            try:
                with conn:
                    if curr_plan_id == "free":
                        conn.execute(
                            "UPDATE user_subscriptions SET cancel_at_period_end = 0, pending_plan_id = '', updated_at = ? WHERE user_id = ?",
                            (now_iso, user_id),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE user_subscriptions
                            SET plan_id = 'free', billing_cycle = 'monthly', status = 'active',
                                cancel_at_period_end = 0, cancelled_at = ?, pending_plan_id = '',
                                current_period_start = ?, current_period_end = ?, updated_at = ?
                            WHERE user_id = ?
                            """,
                            (now_iso, now_iso, (now + timedelta(days=30)).isoformat(), now_iso, user_id),
                        )
                    conn.execute(
                        """
                        INSERT INTO plan_change_requests (
                            request_id, user_id, current_plan_id, requested_plan_id,
                            billing_cycle, request_type, status, notes, created_at, updated_at
                        ) VALUES (?, ?, ?, 'free', 'monthly', 'downgrade', 'applied', ?, ?, ?)
                        """,
                        (req_id, user_id, curr_plan_id, notes[:1000] or "Downgraded to Free plan", now_iso, now_iso),
                    )
            finally:
                conn.close()
        log_execution(usage_logger, "SUBSCRIPTION_DOWNGRADED", f"User {user_id} switched to free", user_id=user_id, from_plan=curr_plan_id)
        return {
            "request_id": req_id,
            "status": "applied",
            "activated": True,
            "message": "Your account has been moved to the Free plan.",
            "subscription": get_subscription_details(user_id, db_path=db_path)["subscription"],
        }

    # 4. Paid plan (Starter / Professional): NEVER activate without verified payment confirmation!
    from app.services.invoices import calculate_gst_breakdown

    curr_plan = get_plan(curr_plan_id, db_path=db_path) or {"sort_order": 0}
    req_type = "upgrade" if target_plan.get("sort_order", 0) >= curr_plan.get("sort_order", 0) else "downgrade"
    base_amount = target_plan.get("annual_price") if cycle == "annual" else target_plan.get("monthly_price")
    currency = str(target_plan.get("currency") or "INR").upper()
    clean_state = (buyer_state or "").strip()[:80]
    tax_breakdown: Optional[dict[str, Any]] = None
    payable_amount = base_amount
    if base_amount is not None and float(base_amount) > 0:
        tax_breakdown = calculate_gst_breakdown(
            float(base_amount),
            currency=currency,
            customer_state=clean_state,
        )
        payable_amount = float(tax_breakdown["total_amount"])

    provider = get_payment_provider()
    tx_id = f"tx_{uuid.uuid4().hex[:14]}"
    idem_key = f"subchg:{user_id}:{target_id}:{cycle}:{req_id}"

    extra_notes = {
        "purpose": "subscription",
        "buyer_state": clean_state,
        "plan_name": str(target_plan.get("name") or target_id),
    }
    try:
        checkout = provider.create_checkout(
            user_id=user_id,
            plan=target_plan,
            billing_cycle=cycle,
            transaction_id=tx_id,
            return_url=return_url,
            amount_override=payable_amount if (payable_amount is not None and float(payable_amount) > 0) else None,
            extra_notes=extra_notes,
        )
    except TypeError:
        checkout = provider.create_checkout(
            user_id=user_id,
            plan=target_plan,
            billing_cycle=cycle,
            transaction_id=tx_id,
            return_url=return_url,
        )
    tx_status = str(checkout.get("status") or "pending_provider_setup")
    rzp_order_id = str(checkout.get("order_id") or "").strip()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO payment_transactions (
                        transaction_id, user_id, plan_id, billing_cycle, amount,
                        currency, provider, status, idempotency_key, metadata_json,
                        buyer_state, razorpay_order_id, razorpay_payment_id, failure_reason,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', ?, ?)
                    """,
                    (
                        tx_id, user_id, target_id, cycle, payable_amount,
                        currency, provider.name,
                        tx_status, idem_key, json.dumps({"request_id": req_id, "base_amount": base_amount}),
                        clean_state, rzp_order_id,
                        now_iso, now_iso,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO plan_change_requests (
                        request_id, user_id, current_plan_id, requested_plan_id,
                        billing_cycle, request_type, status, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'pending_payment', ?, ?, ?)
                    """,
                    (req_id, user_id, curr_plan_id, target_id, cycle, req_type, notes[:1000], now_iso, now_iso),
                )
                conn.execute(
                    "UPDATE user_subscriptions SET pending_plan_id = ?, updated_at = ? WHERE user_id = ?",
                    (target_id, now_iso, user_id),
                )
        finally:
            conn.close()

    log_execution(
        usage_logger,
        "SUBSCRIPTION_PAYMENT_REQUIRED",
        f"Paid plan request {target_id} ({cycle}) recorded pending verified payment for {user_id}",
        user_id=user_id,
        target_plan=target_id,
        provider=provider.name,
        status=tx_status,
    )
    return {
        "request_id": req_id,
        "transaction_id": tx_id,
        "plan_id": target_id,
        "plan_name": target_plan.get("name", target_id.title()),
        "billing_cycle": cycle,
        "base_amount": base_amount,
        "total_payable": payable_amount,
        "tax_breakdown": tax_breakdown,
        "status": "pending_payment",
        "activated": False,
        "payment_required": True,
        "payment_gateway_configured": bool(checkout.get("configured")),
        "provider": checkout.get("provider", provider.name),
        "mode": checkout.get("mode", "unconfigured"),
        "checkout_status": tx_status,
        "checkout_http_status": int(checkout.get("http_status") or 200),
        "order_id": rzp_order_id or None,
        "amount_paise": checkout.get("amount_paise"),
        "currency": checkout.get("currency") or currency,
        "key_id": checkout.get("key_id"),
        "checkout_url": checkout.get("checkout_url"),
        "message": checkout.get("message"),
        "subscription": get_subscription_details(user_id, db_path=db_path)["subscription"],
    }


def get_payment_tx_by_order_or_tx(
    *,
    razorpay_order_id: str = "",
    transaction_id: str = "",
    db_path: str = DATABASE_PATH,
) -> Optional[dict[str, Any]]:
    oid = (razorpay_order_id or "").strip()
    tid = (transaction_id or "").strip()
    if not oid and not tid:
        return None
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = None
            if oid:
                row = conn.execute(
                    "SELECT * FROM payment_transactions WHERE razorpay_order_id = ? LIMIT 1",
                    (oid,),
                ).fetchone()
            if not row and tid:
                row = conn.execute(
                    "SELECT * FROM payment_transactions WHERE transaction_id = ? LIMIT 1",
                    (tid,),
                ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def mark_subscription_tx_status(
    *,
    transaction_id: str = "",
    razorpay_order_id: str = "",
    user_id: str = "",
    new_status: str = "cancelled",
    failure_reason: str = "",
    provider_reference: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Mark a non-verified subscription payment transaction as cancelled or failed."""
    target_status = "failed" if str(new_status).strip().lower() == "failed" else "cancelled"
    tid = (transaction_id or "").strip()
    oid = (razorpay_order_id or "").strip()
    if not tid and not oid:
        return {"found": False, "updated": False}
    init_db(db_path)
    now_iso = _utcnow().isoformat()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            tx = None
            if oid:
                tx = conn.execute(
                    "SELECT * FROM payment_transactions WHERE razorpay_order_id = ? LIMIT 1",
                    (oid,),
                ).fetchone()
            if not tx and tid:
                tx = conn.execute(
                    "SELECT * FROM payment_transactions WHERE transaction_id = ? LIMIT 1",
                    (tid,),
                ).fetchone()
            if not tx:
                conn.execute("ROLLBACK;")
                return {"found": False, "updated": False}
            if user_id and str(tx["user_id"]) != str(user_id):
                conn.execute("ROLLBACK;")
                return {"found": False, "forbidden": True, "updated": False}
            if tx["status"] == "verified":
                conn.execute("COMMIT;")
                return {
                    "found": True,
                    "updated": False,
                    "already_verified": True,
                    "transaction_id": str(tx["transaction_id"]),
                    "status": "verified",
                }
            resolved_tid = str(tx["transaction_id"])
            uid = str(tx["user_id"])
            conn.execute(
                """
                UPDATE payment_transactions
                SET status = ?, failure_reason = ?,
                    provider_reference = CASE WHEN ? != '' THEN ? ELSE provider_reference END,
                    updated_at = ?
                WHERE transaction_id = ?
                """,
                (target_status, (failure_reason or "")[:400], provider_reference, provider_reference, now_iso, resolved_tid),
            )
            conn.execute(
                """
                UPDATE plan_change_requests
                SET status = ?, updated_at = ?
                WHERE user_id = ? AND requested_plan_id = ? AND status = 'pending_payment'
                """,
                (target_status, now_iso, uid, tx["plan_id"]),
            )
            conn.execute(
                "UPDATE user_subscriptions SET pending_plan_id = '', updated_at = ? WHERE user_id = ? AND pending_plan_id = ?",
                (now_iso, uid, tx["plan_id"]),
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    try:
        from app.services.audit_log import append_audit_event
        append_audit_event(
            category="billing",
            action=f"subscription_payment_{target_status}",
            actor_user_id=uid,
            subject_id=resolved_tid,
            payload={"plan_id": str(tx["plan_id"]), "razorpay_order_id": oid, "reason": failure_reason[:200]},
            db_path=db_path,
        )
    except Exception:
        pass
    return {
        "found": True,
        "updated": True,
        "activated": False,
        "transaction_id": resolved_tid,
        "plan_id": str(tx["plan_id"]),
        "status": target_status,
        "reason": failure_reason,
    }


def apply_verified_payment_activation(
    *,
    transaction_id: str = "",
    razorpay_order_id: str = "",
    provider: str,
    provider_reference: str,
    event_metadata: Optional[dict[str, Any]] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Activate a paid subscription ONLY after verified payment confirmation."""
    init_db(db_path)
    now = _utcnow()
    now_iso = now.isoformat()
    tid_in = (transaction_id or "").strip()
    oid_in = (razorpay_order_id or "").strip()
    pay_ref = (provider_reference or "").strip()
    already_processed = False
    period_end = ""

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            tx = None
            if tid_in:
                tx = conn.execute(
                    "SELECT * FROM payment_transactions WHERE transaction_id = ?",
                    (tid_in,),
                ).fetchone()
            if not tx and oid_in:
                tx = conn.execute(
                    "SELECT * FROM payment_transactions WHERE razorpay_order_id = ? LIMIT 1",
                    (oid_in,),
                ).fetchone()
            if not tx:
                conn.execute("ROLLBACK;")
                raise QuotaError("Transaction not found.", status_code=404, code="tx_not_found")

            resolved_tid = str(tx["transaction_id"])
            if tx["status"] == "verified":
                already_processed = True
                sub_row = conn.execute(
                    "SELECT current_period_end FROM user_subscriptions WHERE user_id = ?",
                    (tx["user_id"],),
                ).fetchone()
                period_end = str(sub_row["current_period_end"]) if sub_row else ""
                conn.execute("COMMIT;")
            else:
                if pay_ref:
                    dup_pay = conn.execute(
                        "SELECT transaction_id FROM payment_transactions WHERE razorpay_payment_id = ? AND transaction_id != ? LIMIT 1",
                        (pay_ref, resolved_tid),
                    ).fetchone()
                    if dup_pay:
                        already_processed = True
                        conn.execute("COMMIT;")
                if not already_processed:
                    period_days = 365 if tx["billing_cycle"] == "annual" else 30
                    period_end = (now + timedelta(days=period_days)).isoformat()

                    conn.execute(
                        """
                        UPDATE payment_transactions
                        SET status = 'verified', provider = ?, provider_reference = ?,
                            razorpay_payment_id = CASE WHEN ? != '' THEN ? ELSE razorpay_payment_id END,
                            failure_reason = '',
                            metadata_json = ?, updated_at = ?
                        WHERE transaction_id = ?
                        """,
                        (provider, pay_ref, pay_ref, pay_ref, json.dumps(event_metadata or {}), now_iso, resolved_tid),
                    )
                    conn.execute(
                        """
                        UPDATE user_subscriptions
                        SET plan_id = ?, billing_cycle = ?, status = 'active',
                            current_period_start = ?, current_period_end = ?,
                            cancel_at_period_end = 0, cancelled_at = '',
                            payment_provider = ?, external_subscription_id = ?,
                            pending_plan_id = '', updated_at = ?
                        WHERE user_id = ?
                        """,
                        (
                            tx["plan_id"], tx["billing_cycle"], now_iso, period_end,
                            provider, pay_ref, now_iso, tx["user_id"],
                        ),
                    )
                    conn.execute(
                        """
                        UPDATE plan_change_requests
                        SET status = 'applied', updated_at = ?
                        WHERE user_id = ? AND requested_plan_id = ? AND status = 'pending_payment'
                        """,
                        (now_iso, tx["user_id"], tx["plan_id"]),
                    )
                    conn.execute("COMMIT;")
        except QuotaError:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    # Generate GST invoice idempotently after verified payment commit
    invoice: Optional[dict[str, Any]] = None
    try:
        from app.services.invoices import create_gst_invoice_for_transaction
        meta = event_metadata or {}
        stored_state = ""
        try:
            stored_state = str(tx["buyer_state"] or "")
        except Exception:
            stored_state = ""
        invoice = create_gst_invoice_for_transaction(
            transaction_id=resolved_tid,
            user_id=str(tx["user_id"]),
            plan_id=str(tx["plan_id"]),
            billing_cycle=str(tx["billing_cycle"]),
            amount=meta.get("amount_paid") if meta.get("amount_paid") is not None else tx["amount"],
            currency=str(meta.get("currency") or tx["currency"] or "INR"),
            provider=provider,
            provider_reference=pay_ref,
            customer_email=str(meta.get("customer_email") or ""),
            customer_state=str(meta.get("customer_state") or stored_state),
            purchase_type="subscription",
            prices_include_gst=True,
            db_path=db_path,
        )
    except Exception as inv_exc:
        usage_logger.warning("Failed to generate GST invoice for %s: %s", resolved_tid, inv_exc)

    if already_processed:
        return {
            "already_processed": True,
            "activated": False,
            "transaction_id": resolved_tid,
            "user_id": tx["user_id"],
            "plan_id": tx["plan_id"],
            "current_period_end": period_end,
            "invoice_id": (invoice or {}).get("invoice_id"),
            "invoice_number": (invoice or {}).get("invoice_number"),
        }

    try:
        from app.services.audit_log import append_audit_event
        append_audit_event(
            category="billing",
            action="subscription_activated_verified",
            actor_user_id=str(tx["user_id"]),
            subject_id=resolved_tid,
            payload={
                "plan_id": str(tx["plan_id"]),
                "provider": provider,
                "provider_reference": pay_ref,
                "invoice_number": (invoice or {}).get("invoice_number"),
            },
            db_path=db_path,
        )
    except Exception as aud_exc:
        usage_logger.warning("Failed to append audit chain event for %s: %s", resolved_tid, aud_exc)

    try:
        from app.services.product_features import create_notification
        create_notification(
            user_id=str(tx["user_id"]),
            kind="success",
            title=f"{str(tx['plan_id']).title()} plan activated",
            message=f"Your {str(tx['plan_id']).title()} ({tx['billing_cycle']}) subscription is now active. Invoice: {(invoice or {}).get('invoice_number') or 'issued'}.",
            link_url="/subscription",
            db_path=db_path,
        )
    except Exception:
        pass

    log_execution(
        usage_logger,
        "SUBSCRIPTION_ACTIVATED_VERIFIED",
        f"Activated plan {tx['plan_id']} for {tx['user_id']} after verified payment",
        user_id=tx["user_id"],
        plan_id=tx["plan_id"],
        provider=provider,
        invoice_number=(invoice or {}).get("invoice_number"),
    )
    return {
        "activated": True,
        "transaction_id": resolved_tid,
        "user_id": tx["user_id"],
        "plan_id": tx["plan_id"],
        "current_period_end": period_end,
        "invoice_id": (invoice or {}).get("invoice_id"),
        "invoice_number": (invoice or {}).get("invoice_number"),
    }


def cancel_user_subscription(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    sub = ensure_user_subscription(user_id, db_path=db_path)
    now_iso = _utcnow().isoformat()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute(
                    "UPDATE plan_change_requests SET status = 'cancelled', updated_at = ? WHERE user_id = ? AND status = 'pending_payment'",
                    (now_iso, user_id),
                )
                if sub["plan_id"] == "free":
                    conn.execute(
                        "UPDATE user_subscriptions SET pending_plan_id = '', updated_at = ? WHERE user_id = ?",
                        (now_iso, user_id),
                    )
                    msg = "Any pending upgrade requests have been cancelled. You remain on the Free plan."
                else:
                    conn.execute(
                        """
                        UPDATE user_subscriptions
                        SET cancel_at_period_end = 1, cancelled_at = ?, pending_plan_id = '', updated_at = ?
                        WHERE user_id = ?
                        """,
                        (now_iso, now_iso, user_id),
                    )
                    msg = "Subscription scheduled to cancel at end of the current billing period."
        finally:
            conn.close()
    return {
        "success": True,
        "message": msg,
        "subscription": get_subscription_details(user_id, db_path=db_path)["subscription"],
    }


def list_plan_change_requests(user_id: str, limit: int = 20, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM plan_change_requests WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def list_payment_transactions(user_id: str, limit: int = 20, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM payment_transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# =========================================================================
# Per-Minute API Rate Limiting
# =========================================================================

def check_per_minute_rate_limit(
    user_id: str,
    rpm_limit: int,
    *,
    bucket_scope: str = "api",
    db_path: str = DATABASE_PATH,
) -> None:
    if rpm_limit <= 0:
        return
    now_ts = _utcnow().timestamp()
    bucket_key = f"rpm:{bucket_scope}:{user_id}"
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT count, window_start FROM api_request_windows WHERE bucket_key = ?",
                (bucket_key,),
            ).fetchone()
            if row:
                ws = float(row["window_start"] or 0.0)
                cnt = int(row["count"] or 0)
                if (now_ts - ws) >= 60.0:
                    conn.execute(
                        "UPDATE api_request_windows SET count = 1, window_start = ? WHERE bucket_key = ?",
                        (now_ts, bucket_key),
                    )
                elif cnt >= rpm_limit:
                    retry_after = max(1, int(60.0 - (now_ts - ws)))
                    conn.execute("COMMIT;")
                    raise QuotaError(
                        f"Rate limit exceeded ({rpm_limit} requests/minute for your plan). Retry in {retry_after}s.",
                        status_code=429,
                        code="rate_limit_exceeded",
                        details={"limit_rpm": rpm_limit, "retry_after": retry_after},
                    )
                else:
                    conn.execute(
                        "UPDATE api_request_windows SET count = count + 1 WHERE bucket_key = ?",
                        (bucket_key,),
                    )
            else:
                conn.execute(
                    "INSERT INTO api_request_windows (bucket_key, count, window_start) VALUES (?, 1, ?)",
                    (bucket_key, now_ts),
                )
            conn.execute("COMMIT;")
        except QuotaError:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()


# =========================================================================
# Atomic Quota Reservation, Settlement & Refund
# =========================================================================

def check_feature_access(user_id: str, feature_key: str, *, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    sub = ensure_user_subscription(user_id, db_path=db_path)
    plan = sub["effective_plan"]
    features = plan.get("features") or {}
    if not features.get(feature_key, False):
        label = feature_key.replace("_enabled", "").replace("_", " ").title()
        raise QuotaError(
            f"{label} is not included in your current {plan['name']} plan. Please upgrade on the Pricing page.",
            status_code=403,
            code="feature_not_in_plan",
            details={"feature": feature_key, "current_plan": plan["plan_id"], "upgrade_url": "/pricing"},
        )
    return plan


def consume_export_quota(user_id: str, *, export_format: str = "csv", db_path: str = DATABASE_PATH) -> dict[str, Any]:
    sub = ensure_user_subscription(user_id, db_path=db_path)
    plan = sub["effective_plan"]
    features = plan.get("features") or {}
    if export_format == "xlsx" and not features.get("export_excel_enabled", False):
        raise QuotaError(
            f"Excel (.xlsx) export is not available on the {plan['name']} plan. Upgrade to Starter or higher.",
            status_code=403,
            code="feature_not_in_plan",
            details={"feature": "export_excel_enabled", "current_plan": plan["plan_id"], "upgrade_url": "/pricing"},
        )
    if export_format == "csv" and not features.get("csv_export_enabled", True):
        raise QuotaError(
            f"CSV export is not available on the {plan['name']} plan.",
            status_code=403,
            code="feature_not_in_plan",
            details={"feature": "csv_export_enabled", "current_plan": plan["plan_id"], "upgrade_url": "/pricing"},
        )

    now = _utcnow()
    now_iso = now.isoformat()
    d_key = _daily_period_key(now)
    m_key = _monthly_period_key(now)
    limit_exports = int(plan["max_exports_per_day"])

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            _ensure_period_row(conn, user_id, "daily", d_key, now_iso)
            _ensure_period_row(conn, user_id, "monthly", m_key, now_iso)
            d_row = conn.execute(
                "SELECT exports_count FROM usage_periods WHERE user_id = ? AND period_type = 'daily' AND period_key = ?",
                (user_id, d_key),
            ).fetchone()
            used = int(d_row["exports_count"] or 0)
            if used >= limit_exports:
                conn.execute("COMMIT;")
                raise QuotaError(
                    f"Daily export limit reached ({used}/{limit_exports}) for the {plan['name']} plan. Resets at 00:00 UTC.",
                    status_code=429,
                    code="daily_export_limit_exceeded",
                    details={"used": used, "limit": limit_exports, "plan_id": plan["plan_id"], "reset_at": _next_daily_reset_iso(now)},
                )
            conn.execute(
                "UPDATE usage_periods SET exports_count = exports_count + 1, updated_at = ? WHERE user_id = ? AND period_type = 'daily' AND period_key = ?",
                (now_iso, user_id, d_key),
            )
            conn.execute(
                "UPDATE usage_periods SET exports_count = exports_count + 1, updated_at = ? WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?",
                (now_iso, user_id, m_key),
            )
            conn.execute("COMMIT;")
            return {"used": used + 1, "limit": limit_exports, "format": export_format}
        except QuotaError:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()


def reserve_job_quota(
    user_id: str,
    *,
    job_type: str,
    requested_limit: int = 1,
    credits_to_reserve: Optional[int] = None,
    count_as_request: bool = True,
    ai_requests_estimate: int = 0,
    multi_locality: bool = False,
    cde_top_n: int = 0,
    idempotency_key: str = "",
    metadata: Optional[dict[str, Any]] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Atomically validate plan limits, concurrency, daily requests, and reserve monthly credits."""
    sub = ensure_user_subscription(user_id, db_path=db_path)
    plan = sub["effective_plan"]
    features = plan.get("features") or {}

    # 1. Per-minute rate limit
    check_per_minute_rate_limit(user_id, int(plan["requests_per_minute"]), bucket_scope="jobs", db_path=db_path)

    # 2. Plan feature & max-result validations
    if job_type in ("scrape", "campaign"):
        max_res = int(plan["max_results_per_request"])
        if requested_limit > max_res:
            raise QuotaError(
                f"Requested limit ({requested_limit}) exceeds your {plan['name']} plan maximum of {max_res} results per request.",
                status_code=403,
                code="max_results_exceeded",
                details={"requested": requested_limit, "max_results_per_request": max_res, "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
            )
        if multi_locality and not features.get("multi_locality_enabled", False):
            raise QuotaError(
                f"Multi-locality deep campaigns require Starter plan or higher (current plan: {plan['name']}).",
                status_code=403,
                code="feature_not_in_plan",
                details={"feature": "multi_locality_enabled", "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
            )
        max_cde = int(plan["max_cde_per_run"])
        if cde_top_n > max_cde:
            raise QuotaError(
                f"Auto-CDE top-N ({cde_top_n}) exceeds your {plan['name']} plan limit of {max_cde} per run.",
                status_code=403,
                code="max_cde_per_run_exceeded",
                details={"requested": cde_top_n, "max_cde_per_run": max_cde, "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
            )
    elif job_type == "client_discovery":
        if not features.get("client_finder_enabled", False):
            raise QuotaError(
                f"Client Finder requires Starter plan or higher (current plan: {plan['name']}).",
                status_code=403,
                code="feature_not_in_plan",
                details={"feature": "client_finder_enabled", "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
            )
    elif job_type == "email_generate":
        if not features.get("email_outreach_enabled", False):
            raise QuotaError(
                f"AI Personalized Email Outreach requires Professional plan or higher (current plan: {plan['name']}).",
                status_code=403,
                code="feature_not_in_plan",
                details={"feature": "email_outreach_enabled", "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
            )

    if credits_to_reserve is None:
        if job_type in ("scrape", "campaign"):
            credits_to_reserve = max(1, int(requested_limit)) * CREDIT_COSTS["scrape_per_lead"]
        elif job_type in ("cde_run", "cde_batch"):
            credits_to_reserve = max(1, int(requested_limit)) * CREDIT_COSTS["cde_per_company"]
        elif job_type == "client_discovery":
            credits_to_reserve = CREDIT_COSTS["client_discovery_per_scan"]
        elif job_type == "email_generate":
            credits_to_reserve = max(0, int(requested_limit)) * CREDIT_COSTS["email_draft_per_message"]
        else:
            credits_to_reserve = 0

    reserve_amt = max(0, int(credits_to_reserve))
    monthly_limit = int(plan["monthly_credits"])
    daily_limit = int(plan["daily_request_limit"])
    max_conc = int(plan["max_concurrent_jobs"])
    max_ai = int(plan["max_ai_requests_per_month"])

    now = _utcnow()
    now_iso = now.isoformat()
    d_key = _daily_period_key(now)
    m_key = _monthly_period_key(now)
    job_id = f"job_{uuid.uuid4().hex[:14]}"
    idem = idempotency_key or f"{job_type}:{user_id}:{job_id}"

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            _cleanup_stale_jobs_tx(conn, user_id, now)
            _ensure_period_row(conn, user_id, "daily", d_key, now_iso)
            _ensure_period_row(conn, user_id, "monthly", m_key, now_iso)

            # Check concurrent running jobs
            running_count = conn.execute(
                "SELECT COUNT(*) FROM active_jobs WHERE user_id = ? AND status = 'running'",
                (user_id,),
            ).fetchone()[0]
            if running_count >= max_conc:
                conn.execute("COMMIT;")
                raise QuotaError(
                    f"Concurrent job limit reached ({running_count}/{max_conc}) for the {plan['name']} plan. Wait for an active job to finish or upgrade.",
                    status_code=429,
                    code="concurrent_jobs_exceeded",
                    details={"running": running_count, "max_concurrent_jobs": max_conc, "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
                )

            d_row = conn.execute(
                "SELECT requests_count FROM usage_periods WHERE user_id = ? AND period_type = 'daily' AND period_key = ?",
                (user_id, d_key),
            ).fetchone()
            daily_used = int(d_row["requests_count"] or 0)
            if count_as_request and daily_used >= daily_limit:
                conn.execute("COMMIT;")
                raise QuotaError(
                    f"Daily request limit reached ({daily_used}/{daily_limit}) for the {plan['name']} plan. Resets at 00:00 UTC.",
                    status_code=429,
                    code="daily_request_limit_exceeded",
                    details={"used": daily_used, "limit": daily_limit, "plan_id": plan["plan_id"], "reset_at": _next_daily_reset_iso(now), "upgrade_url": "/pricing"},
                )

            m_row = conn.execute(
                "SELECT credits_used, credits_reserved, ai_requests_count FROM usage_periods WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?",
                (user_id, m_key),
            ).fetchone()
            m_used = int(m_row["credits_used"] or 0)
            m_reserved = int(m_row["credits_reserved"] or 0)
            m_ai = int(m_row["ai_requests_count"] or 0)
            remaining = max(0, monthly_limit - m_used - m_reserved)

            if reserve_amt > 0 and (m_used + m_reserved + reserve_amt) > monthly_limit:
                conn.execute("COMMIT;")
                raise QuotaError(
                    f"Insufficient monthly scraping credits: need {reserve_amt}, have {remaining} remaining ({m_used} used, {m_reserved} reserved of {monthly_limit}). Upgrade on /pricing.",
                    status_code=429,
                    code="monthly_credits_exhausted",
                    details={
                        "required": reserve_amt,
                        "remaining": remaining,
                        "used": m_used,
                        "reserved": m_reserved,
                        "limit": monthly_limit,
                        "plan_id": plan["plan_id"],
                        "reset_at": _next_monthly_reset_iso(now),
                        "upgrade_url": "/pricing",
                    },
                )

            if ai_requests_estimate > 0 and (m_ai + ai_requests_estimate) > max_ai:
                conn.execute("COMMIT;")
                raise QuotaError(
                    f"Monthly AI request allowance reached ({m_ai}/{max_ai}) for the {plan['name']} plan.",
                    status_code=429,
                    code="ai_quota_exceeded",
                    details={"used": m_ai, "limit": max_ai, "plan_id": plan["plan_id"], "reset_at": _next_monthly_reset_iso(now)},
                )

            # Commit reservation atomically
            conn.execute(
                """
                INSERT INTO active_jobs (
                    job_id, user_id, job_type, status, reserved_credits,
                    committed_credits, requested_limit, started_at
                ) VALUES (?, ?, ?, 'running', ?, 0, ?, ?)
                """,
                (job_id, user_id, job_type, reserve_amt, int(requested_limit), now_iso),
            )
            conn.execute(
                """
                UPDATE usage_periods
                SET credits_reserved = credits_reserved + ?,
                    requests_count = requests_count + ?,
                    ai_requests_count = ai_requests_count + ?,
                    jobs_started = jobs_started + 1,
                    updated_at = ?
                WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?
                """,
                (reserve_amt, 1 if count_as_request else 0, max(0, int(ai_requests_estimate)), now_iso, user_id, m_key),
            )
            conn.execute(
                """
                UPDATE usage_periods
                SET requests_count = requests_count + ?,
                    jobs_started = jobs_started + 1,
                    updated_at = ?
                WHERE user_id = ? AND period_type = 'daily' AND period_key = ?
                """,
                (1 if count_as_request else 0, now_iso, user_id, d_key),
            )
            conn.execute(
                """
                INSERT INTO usage_ledger (
                    entry_id, idempotency_key, user_id, job_id, action_type,
                    resource_type, credits_delta, reserved_amount, settled_amount,
                    status, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'scraping_credit', 0, ?, 0, 'reserved', ?, ?, ?)
                """,
                (f"ldg_{uuid.uuid4().hex[:14]}", idem, user_id, job_id, job_type, reserve_amt, json.dumps(metadata or {}), now_iso, now_iso),
            )
            conn.execute("COMMIT;")
        except QuotaError:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    return {
        "job_id": job_id,
        "user_id": user_id,
        "job_type": job_type,
        "period_key_monthly": m_key,
        "period_key_daily": d_key,
        "reserved_credits": reserve_amt,
        "plan_id": plan["plan_id"],
        "plan_name": plan["name"],
    }


def settle_job_quota(
    reservation: dict[str, Any],
    *,
    actual_results: int = 0,
    actual_credits: Optional[int] = None,
    status: str = "completed",
    error_message: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Finalize a reserved job atomically: commit actual credits & refund unused reservation.

    Idempotent: calling settle twice on the same job_id is a safe no-op.
    """
    job_id = str(reservation.get("job_id") or "")
    user_id = str(reservation.get("user_id") or "")
    if not job_id or not user_id:
        return {}

    now_iso = _utcnow().isoformat()
    m_key = str(reservation.get("period_key_monthly") or _monthly_period_key())
    d_key = str(reservation.get("period_key_daily") or _daily_period_key())

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            job = conn.execute("SELECT * FROM active_jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not job or job["status"] != "running":
                conn.execute("COMMIT;")
                return {"already_settled": True, "job_id": job_id}

            reserved = int(job["reserved_credits"] or 0)
            if status == "failed":
                committed = 0
                ledger_status = "refunded"
            elif status == "partial":
                raw_c = actual_credits if actual_credits is not None else max(0, int(actual_results))
                committed = max(0, min(reserved, int(raw_c)))
                ledger_status = "partial" if committed < reserved else "committed"
            else:
                raw_c = actual_credits if actual_credits is not None else max(0, int(actual_results))
                committed = max(0, min(reserved, int(raw_c)))
                if committed == 0 and reserved > 0:
                    ledger_status = "refunded"
                elif committed < reserved:
                    ledger_status = "partial"
                else:
                    ledger_status = "committed"

            refunded = max(0, reserved - committed)
            final_job_status = "failed" if status == "failed" else ("cancelled" if status == "cancelled" else "completed")
            succ_inc = 1 if final_job_status == "completed" else 0
            fail_inc = 1 if final_job_status == "failed" else 0

            _ensure_period_row(conn, user_id, "monthly", m_key, now_iso)
            _ensure_period_row(conn, user_id, "daily", d_key, now_iso)

            conn.execute(
                """
                UPDATE active_jobs
                SET status = ?, committed_credits = ?, actual_results = ?,
                    error_message = ?, completed_at = ?
                WHERE job_id = ?
                """,
                (final_job_status, committed, max(0, int(actual_results)), error_message[:500], now_iso, job_id),
            )
            conn.execute(
                """
                UPDATE usage_periods
                SET credits_reserved = MAX(0, credits_reserved - ?),
                    credits_used = credits_used + ?,
                    jobs_succeeded = jobs_succeeded + ?,
                    jobs_failed = jobs_failed + ?,
                    updated_at = ?
                WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?
                """,
                (reserved, committed, succ_inc, fail_inc, now_iso, user_id, m_key),
            )
            conn.execute(
                """
                UPDATE usage_periods
                SET credits_used = credits_used + ?,
                    jobs_succeeded = jobs_succeeded + ?,
                    jobs_failed = jobs_failed + ?,
                    updated_at = ?
                WHERE user_id = ? AND period_type = 'daily' AND period_key = ?
                """,
                (committed, succ_inc, fail_inc, now_iso, user_id, d_key),
            )
            conn.execute(
                """
                UPDATE usage_ledger
                SET credits_delta = ?, settled_amount = ?, status = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (-committed, committed, ledger_status, now_iso, job_id),
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    log_execution(
        usage_logger,
        "USAGE_JOB_SETTLED",
        f"Settled job {job_id} ({ledger_status}): committed={committed}, refunded={refunded}",
        job_id=job_id,
        user_id=user_id,
        status=ledger_status,
        reserved=reserved,
        committed=committed,
        refunded=refunded,
    )
    return {
        "job_id": job_id,
        "status": ledger_status,
        "reserved_credits": reserved,
        "committed_credits": committed,
        "refunded_credits": refunded,
    }


def reset_user_usage(user_id: str, *, period_type: str = "all", db_path: str = DATABASE_PATH) -> dict[str, Any]:
    """Reset current daily and/or monthly usage counters (admin support / test helper)."""
    now = _utcnow()
    now_iso = now.isoformat()
    d_key = _daily_period_key(now)
    m_key = _monthly_period_key(now)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                if period_type in ("daily", "all"):
                    conn.execute(
                        "DELETE FROM usage_periods WHERE user_id = ? AND period_type = 'daily' AND period_key = ?",
                        (user_id, d_key),
                    )
                if period_type in ("monthly", "all"):
                    conn.execute(
                        "DELETE FROM usage_periods WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?",
                        (user_id, m_key),
                    )
                    conn.execute(
                        "UPDATE active_jobs SET status = 'cancelled', completed_at = ? WHERE user_id = ? AND status = 'running'",
                        (now_iso, user_id),
                    )
                conn.execute(
                    "DELETE FROM api_request_windows WHERE bucket_key LIKE ?",
                    (f"rpm:%:{user_id}",),
                )
        finally:
            conn.close()
    return get_usage_summary(user_id, db_path=db_path)


# =========================================================================
# Usage Summary & Ledger Queries
# =========================================================================

def get_usage_summary(user_id: str, *, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    sub = ensure_user_subscription(user_id, db_path=db_path)
    plan = sub["effective_plan"]
    now = _utcnow()
    d_key = _daily_period_key(now)
    m_key = _monthly_period_key(now)

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            m_row = conn.execute(
                "SELECT * FROM usage_periods WHERE user_id = ? AND period_type = 'monthly' AND period_key = ?",
                (user_id, m_key),
            ).fetchone()
            d_row = conn.execute(
                "SELECT * FROM usage_periods WHERE user_id = ? AND period_type = 'daily' AND period_key = ?",
                (user_id, d_key),
            ).fetchone()
            running_jobs = conn.execute(
                "SELECT COUNT(*) FROM active_jobs WHERE user_id = ? AND status = 'running'",
                (user_id,),
            ).fetchone()[0]
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_jobs,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS succeeded_jobs,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_jobs
                FROM active_jobs WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
        finally:
            conn.close()

    credits_limit = int(plan["monthly_credits"])
    credits_used = int(m_row["credits_used"] or 0) if m_row else 0
    credits_reserved = int(m_row["credits_reserved"] or 0) if m_row else 0
    credits_remaining = max(0, credits_limit - credits_used - credits_reserved)
    credits_pct = round(((credits_used + credits_reserved) / credits_limit * 100.0), 1) if credits_limit > 0 else 100.0

    daily_limit = int(plan["daily_request_limit"])
    daily_used = int(d_row["requests_count"] or 0) if d_row else 0
    daily_pct = round((daily_used / daily_limit * 100.0), 1) if daily_limit > 0 else 100.0

    exports_limit = int(plan["max_exports_per_day"])
    exports_used = int(d_row["exports_count"] or 0) if d_row else 0

    ai_limit = int(plan["max_ai_requests_per_month"])
    ai_used = int(m_row["ai_requests_count"] or 0) if m_row else 0

    warnings: list[dict[str, str]] = []
    if credits_limit > 0 and credits_remaining == 0:
        warnings.append({"level": "critical", "code": "credits_exhausted", "message": "Monthly scraping credits are exhausted. Upgrade your plan or wait until monthly reset."})
    elif credits_pct >= 80.0:
        warnings.append({"level": "warning", "code": "credits_low", "message": f"You have used {credits_pct}% of your monthly scraping credits."})
    if daily_used >= daily_limit:
        warnings.append({"level": "critical", "code": "daily_limit_exhausted", "message": "Daily request limit reached. Resets at 00:00 UTC."})
    elif daily_pct >= 80.0:
        warnings.append({"level": "warning", "code": "daily_limit_high", "message": f"You have used {daily_pct}% of your daily request allowance."})

    return {
        "plan_id": plan["plan_id"],
        "plan_name": plan["name"],
        "subscription_status": sub["status"],
        "monthly": {
            "period_key": m_key,
            "credits_limit": credits_limit,
            "credits_used": credits_used,
            "credits_reserved": credits_reserved,
            "credits_remaining": credits_remaining,
            "percent_used": min(100.0, credits_pct),
            "ai_requests_used": ai_used,
            "ai_requests_limit": ai_limit,
            "reset_at": _next_monthly_reset_iso(now),
        },
        "daily": {
            "period_key": d_key,
            "requests_used": daily_used,
            "requests_limit": daily_limit,
            "requests_remaining": max(0, daily_limit - daily_used),
            "percent_used": min(100.0, daily_pct),
            "exports_used": exports_used,
            "exports_limit": exports_limit,
            "reset_at": _next_daily_reset_iso(now),
        },
        "jobs": {
            "running": int(running_jobs or 0),
            "max_concurrent": int(plan["max_concurrent_jobs"]),
            "total": int((totals["total_jobs"] if totals else 0) or 0),
            "succeeded": int((totals["succeeded_jobs"] if totals else 0) or 0),
            "failed": int((totals["failed_jobs"] if totals else 0) or 0),
        },
        "limits": {
            "max_results_per_request": int(plan["max_results_per_request"]),
            "max_concurrent_jobs": int(plan["max_concurrent_jobs"]),
            "max_cde_per_run": int(plan["max_cde_per_run"]),
            "max_cities_per_job": int(plan["max_cities_per_job"]),
            "requests_per_minute": int(plan["requests_per_minute"]),
            "history_retention_days": int(plan["history_retention_days"]),
        },
        "features": plan.get("features") or {},
        "warnings": warnings,
        "credit_costs": CREDIT_COSTS,
        "credit_policy": CREDIT_POLICY_SUMMARY,
    }


def list_usage_ledger(user_id: str, limit: int = 50, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM usage_ledger WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, min(200, int(limit)))),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
                except Exception:
                    d["metadata"] = {}
                out.append(d)
            return out
        finally:
            conn.close()


def build_account_summary(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    """Compact enrichment payload appended to ``GET /api/auth/me``."""
    sub = ensure_user_subscription(user_id, db_path=db_path)
    usage = get_usage_summary(user_id, db_path=db_path)
    return {
        "subscription": {k: v for k, v in sub.items() if k not in ("plan", "effective_plan")},
        "plan": sub["effective_plan"],
        "usage": usage,
    }
