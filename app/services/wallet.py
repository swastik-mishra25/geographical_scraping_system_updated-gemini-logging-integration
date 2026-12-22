"""PAYG Credit Wallet & Top-Up Purchase Ledger (PR-03).

Never grants top-up credits until payment is cryptographically verified via webhook.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from typing import Any, Optional
import uuid

from app.config import DATABASE_PATH
from app.services.audit_log import append_audit_event
from app.services.payment import get_payment_provider
from app.services.persistence import _DB_LOCK, _get_connection, init_db


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_wallet_tables(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS credit_wallets (
            user_id TEXT PRIMARY KEY,
            balance_credits INTEGER NOT NULL DEFAULT 0,
            lifetime_purchased INTEGER NOT NULL DEFAULT 0,
            lifetime_consumed INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS credit_topups (
            topup_id TEXT PRIMARY KEY,
            transaction_id TEXT UNIQUE NOT NULL,
            user_id TEXT NOT NULL,
            credits INTEGER NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'INR',
            status TEXT NOT NULL DEFAULT 'pending_payment',
            provider TEXT NOT NULL DEFAULT 'none',
            provider_reference TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_topups_user ON credit_topups(user_id, created_at DESC);")


def get_topup_unit_price() -> tuple[float, str]:
    raw_rate = (os.getenv("PAYG_CREDIT_UNIT_PRICE") or "1.0").strip()
    try:
        rate = max(0.01, float(raw_rate))
    except ValueError:
        rate = 1.0
    curr = (os.getenv("SAAS_BILLING_CURRENCY") or "INR").strip().upper()
    return rate, curr


def get_wallet_summary(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    init_db(db_path)
    unit_price, currency = get_topup_unit_price()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_wallet_tables(conn)
            row = conn.execute("SELECT * FROM credit_wallets WHERE user_id = ?", (user_id,)).fetchone()
            topups = conn.execute(
                "SELECT * FROM credit_topups WHERE user_id = ? ORDER BY created_at DESC LIMIT 20",
                (user_id,),
            ).fetchall()
            bal = int(row["balance_credits"]) if row else 0
            purchased = int(row["lifetime_purchased"]) if row else 0
            consumed = int(row["lifetime_consumed"]) if row else 0
            return {
                "user_id": user_id,
                "balance_credits": bal,
                "lifetime_purchased": purchased,
                "lifetime_consumed": consumed,
                "unit_price": unit_price,
                "currency": currency,
                "recent_topups": [dict(t) for t in topups],
            }
        finally:
            conn.close()


def create_credit_topup_checkout(
    user_id: str,
    *,
    credits: int,
    return_url: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Create a pending PAYG top-up order (credits unlock strictly after verified webhook)."""
    init_db(db_path)
    qty = max(10, min(1_000_000, int(credits)))
    unit_price, currency = get_topup_unit_price()
    amount = round(qty * unit_price, 2)
    topup_id = f"top_{uuid.uuid4().hex[:12]}"
    tx_id = f"tx_top_{uuid.uuid4().hex[:12]}"
    now_iso = _utcnow_iso()

    provider = get_payment_provider()
    checkout = provider.create_checkout(
        user_id=user_id,
        plan={
            "plan_id": f"payg_{qty}_credits",
            "monthly_price": amount,
            "currency": currency,
        },
        billing_cycle="one_time",
        transaction_id=tx_id,
        return_url=return_url,
    )
    tx_status = str(checkout.get("status") or "pending_provider_setup")

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_wallet_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO credit_topups (
                        topup_id, transaction_id, user_id, credits, amount, currency,
                        status, provider, provider_reference, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
                    """,
                    (topup_id, tx_id, user_id, qty, amount, currency, tx_status, provider.name, now_iso, now_iso),
                )
        finally:
            conn.close()

    append_audit_event(
        category="wallet",
        action="topup_requested",
        actor_user_id=user_id,
        subject_id=topup_id,
        payload={"transaction_id": tx_id, "credits": qty, "amount": amount, "currency": currency, "status": tx_status},
        db_path=db_path,
    )
    return {
        "topup_id": topup_id,
        "transaction_id": tx_id,
        "credits": qty,
        "amount": amount,
        "currency": currency,
        "status": tx_status,
        "credited": False,
        "payment_gateway_configured": bool(checkout.get("configured")),
        "http_status": int(checkout.get("http_status") or 200),
        "order_id": checkout.get("order_id"),
        "amount_paise": checkout.get("amount_paise"),
        "key_id": checkout.get("key_id"),
        "message": checkout.get("message"),
    }


def apply_verified_topup_activation(
    *,
    transaction_id: str,
    provider: str,
    provider_reference: str,
    event_metadata: Optional[dict[str, Any]] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Credit user's wallet atomically & idempotently ONLY after verified payment webhook."""
    init_db(db_path)
    now_iso = _utcnow_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            ensure_wallet_tables(conn)
            row = conn.execute(
                "SELECT * FROM credit_topups WHERE transaction_id = ?",
                (transaction_id,),
            ).fetchone()
            if not row:
                conn.execute("ROLLBACK;")
                return {"found": False, "credited": False}
            if row["status"] == "credited":
                conn.execute("COMMIT;")
                return {"found": True, "already_processed": True, "transaction_id": transaction_id}

            uid = str(row["user_id"])
            qty = int(row["credits"])
            conn.execute(
                """
                UPDATE credit_topups
                SET status = 'credited', provider = ?, provider_reference = ?, updated_at = ?
                WHERE transaction_id = ?
                """,
                (provider, provider_reference, now_iso, transaction_id),
            )
            conn.execute(
                """
                INSERT INTO credit_wallets (user_id, balance_credits, lifetime_purchased, lifetime_consumed, updated_at)
                VALUES (?, ?, ?, 0, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    balance_credits = balance_credits + excluded.balance_credits,
                    lifetime_purchased = lifetime_purchased + excluded.lifetime_purchased,
                    updated_at = excluded.updated_at
                """,
                (uid, qty, qty, now_iso),
            )
            bal_row = conn.execute("SELECT balance_credits FROM credit_wallets WHERE user_id = ?", (uid,)).fetchone()
            new_balance = int(bal_row["balance_credits"]) if bal_row else qty
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    append_audit_event(
        category="wallet",
        action="topup_credited_verified",
        actor_user_id=uid,
        subject_id=str(row["topup_id"]),
        payload={"transaction_id": transaction_id, "credits": qty, "provider": provider, "new_balance": new_balance},
        db_path=db_path,
    )
    return {
        "found": True,
        "credited": True,
        "transaction_id": transaction_id,
        "user_id": uid,
        "credits_added": qty,
        "balance_credits": new_balance,
    }
