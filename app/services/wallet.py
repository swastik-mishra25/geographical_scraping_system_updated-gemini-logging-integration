"""PAYG Credit Wallet & Top-Up Purchase Ledger (PR-03).

Never grants top-up credits until payment is cryptographically verified via
Razorpay Checkout signature verification or signed webhook.
"""
from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
from typing import Any, Optional
import uuid

from app.config import DATABASE_PATH
from app.services.audit_log import append_audit_event
from app.services.invoices import calculate_gst_breakdown, create_gst_invoice_for_transaction
from app.services.payment import get_payment_provider
from app.services.persistence import _DB_LOCK, _get_connection, init_db

wallet_logger = logging.getLogger("dakini.wallet")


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
            package_id TEXT DEFAULT '',
            package_name TEXT DEFAULT '',
            buyer_state TEXT DEFAULT '',
            tax_amount REAL NOT NULL DEFAULT 0.0,
            razorpay_order_id TEXT DEFAULT '',
            razorpay_payment_id TEXT DEFAULT '',
            failure_reason TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
    """)
    for col_ddl in (
        "ALTER TABLE credit_topups ADD COLUMN package_id TEXT DEFAULT '';",
        "ALTER TABLE credit_topups ADD COLUMN package_name TEXT DEFAULT '';",
        "ALTER TABLE credit_topups ADD COLUMN buyer_state TEXT DEFAULT '';",
        "ALTER TABLE credit_topups ADD COLUMN tax_amount REAL NOT NULL DEFAULT 0.0;",
        "ALTER TABLE credit_topups ADD COLUMN razorpay_order_id TEXT DEFAULT '';",
        "ALTER TABLE credit_topups ADD COLUMN razorpay_payment_id TEXT DEFAULT '';",
        "ALTER TABLE credit_topups ADD COLUMN failure_reason TEXT DEFAULT '';",
    ):
        try:
            conn.execute(col_ddl)
        except Exception:
            pass
    conn.execute("CREATE INDEX IF NOT EXISTS idx_topups_user ON credit_topups(user_id, created_at DESC);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_topups_rzp_order ON credit_topups(razorpay_order_id);")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_topups_rzp_payment ON credit_topups(razorpay_payment_id) WHERE razorpay_payment_id != '';"
    )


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


def get_topup_by_order_or_tx(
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
            ensure_wallet_tables(conn)
            row = None
            if oid:
                row = conn.execute("SELECT * FROM credit_topups WHERE razorpay_order_id = ? LIMIT 1", (oid,)).fetchone()
            if not row and tid:
                row = conn.execute("SELECT * FROM credit_topups WHERE transaction_id = ? LIMIT 1", (tid,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def create_credit_topup_checkout(
    user_id: str,
    *,
    credits: Optional[int] = None,
    package_id: str = "",
    buyer_state: str = "",
    return_url: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Create a pending PAYG top-up order (credits unlock strictly after verified payment)."""
    init_db(db_path)
    unit_price, currency = get_topup_unit_price()
    clean_pkg_id = (package_id or "").strip()
    clean_state = (buyer_state or "").strip()[:80]
    pkg_name = ""

    if clean_pkg_id:
        from app.services.product_features import get_credit_packages
        catalog = get_credit_packages()
        pkg = next((p for p in catalog.get("packages", []) if p.get("package_id") == clean_pkg_id), None)
        if not pkg:
            raise LookupError(f"Credit package '{clean_pkg_id}' not found.")
        qty = max(10, min(1_000_000, int(pkg["credits"])))
        base_amount = round(float(pkg["base_price"]), 2)
        currency = str(pkg.get("currency") or currency).upper()
        pkg_name = str(pkg.get("name") or clean_pkg_id)
    else:
        if credits is None:
            raise ValueError("Either package_id or credits must be provided.")
        qty = max(10, min(1_000_000, int(credits)))
        base_amount = round(qty * unit_price, 2)
        pkg_name = f"{qty:,} Credits Pack"

    gst = calculate_gst_breakdown(base_amount, currency=currency, customer_state=clean_state)
    total_payable = float(gst["total_amount"])
    tax_amount = float(gst["tax_amount"])

    topup_id = f"top_{uuid.uuid4().hex[:12]}"
    tx_id = f"tx_top_{uuid.uuid4().hex[:12]}"
    now_iso = _utcnow_iso()

    provider = get_payment_provider()
    plan_stub = {
        "plan_id": clean_pkg_id or f"payg_{qty}_credits",
        "monthly_price": total_payable,
        "currency": currency,
    }
    extra_notes = {
        "purpose": "wallet_topup",
        "package_id": clean_pkg_id or f"payg_{qty}_credits",
        "package_name": pkg_name,
        "credits": str(qty),
        "buyer_state": clean_state,
    }
    try:
        checkout = provider.create_checkout(
            user_id=user_id,
            plan=plan_stub,
            billing_cycle="one_time",
            transaction_id=tx_id,
            return_url=return_url,
            amount_override=total_payable,
            extra_notes=extra_notes,
        )
    except TypeError:
        checkout = provider.create_checkout(
            user_id=user_id,
            plan=plan_stub,
            billing_cycle="one_time",
            transaction_id=tx_id,
            return_url=return_url,
        )

    tx_status = str(checkout.get("status") or "pending_provider_setup")
    rzp_order_id = str(checkout.get("order_id") or "").strip()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_wallet_tables(conn)
            with conn:
                conn.execute(
                    """
                    INSERT INTO credit_topups (
                        topup_id, transaction_id, user_id, credits, amount, currency,
                        status, provider, provider_reference, package_id, package_name,
                        buyer_state, tax_amount, razorpay_order_id, razorpay_payment_id,
                        failure_reason, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?, '', '', ?, ?)
                    """,
                    (
                        topup_id, tx_id, user_id, qty, total_payable, currency,
                        tx_status, provider.name, clean_pkg_id, pkg_name,
                        clean_state, tax_amount, rzp_order_id, now_iso, now_iso,
                    ),
                )
        finally:
            conn.close()

    append_audit_event(
        category="wallet",
        action="topup_requested",
        actor_user_id=user_id,
        subject_id=topup_id,
        payload={
            "transaction_id": tx_id,
            "package_id": clean_pkg_id,
            "credits": qty,
            "amount": total_payable,
            "currency": currency,
            "razorpay_order_id": rzp_order_id,
            "status": tx_status,
        },
        db_path=db_path,
    )
    return {
        "topup_id": topup_id,
        "transaction_id": tx_id,
        "package_id": clean_pkg_id,
        "package_name": pkg_name,
        "credits": qty,
        "base_amount": base_amount,
        "tax_amount": tax_amount,
        "tax_breakdown": gst,
        "amount": total_payable,
        "currency": currency,
        "status": tx_status,
        "credited": False,
        "payment_gateway_configured": bool(checkout.get("configured")),
        "mode": checkout.get("mode", "unconfigured"),
        "http_status": int(checkout.get("http_status") or 200),
        "order_id": rzp_order_id or None,
        "amount_paise": checkout.get("amount_paise"),
        "key_id": checkout.get("key_id"),
        "message": checkout.get("message"),
    }


def mark_topup_status(
    *,
    transaction_id: str = "",
    razorpay_order_id: str = "",
    user_id: str = "",
    new_status: str = "cancelled",
    failure_reason: str = "",
    provider_reference: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Mark a non-credited top-up order as cancelled or failed (never overwrites credited orders)."""
    target_status = "failed" if str(new_status).strip().lower() == "failed" else "cancelled"
    tid = (transaction_id or "").strip()
    oid = (razorpay_order_id or "").strip()
    if not tid and not oid:
        return {"found": False, "updated": False}
    init_db(db_path)
    now_iso = _utcnow_iso()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            ensure_wallet_tables(conn)
            row = None
            if oid:
                row = conn.execute("SELECT * FROM credit_topups WHERE razorpay_order_id = ? LIMIT 1", (oid,)).fetchone()
            if not row and tid:
                row = conn.execute("SELECT * FROM credit_topups WHERE transaction_id = ? LIMIT 1", (tid,)).fetchone()
            if not row:
                conn.execute("ROLLBACK;")
                return {"found": False, "updated": False}
            if user_id and str(row["user_id"]) != str(user_id):
                conn.execute("ROLLBACK;")
                return {"found": False, "forbidden": True, "updated": False}
            if row["status"] == "credited":
                conn.execute("COMMIT;")
                return {
                    "found": True,
                    "updated": False,
                    "already_credited": True,
                    "transaction_id": str(row["transaction_id"]),
                    "status": "credited",
                }
            conn.execute(
                """
                UPDATE credit_topups
                SET status = ?, failure_reason = ?, provider_reference = CASE WHEN ? != '' THEN ? ELSE provider_reference END, updated_at = ?
                WHERE transaction_id = ?
                """,
                (target_status, (failure_reason or "")[:400], provider_reference, provider_reference, now_iso, row["transaction_id"]),
            )
            conn.execute("COMMIT;")
            uid = str(row["user_id"])
            resolved_tid = str(row["transaction_id"])
            topup_id = str(row["topup_id"])
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    append_audit_event(
        category="wallet",
        action=f"topup_{target_status}",
        actor_user_id=uid,
        subject_id=topup_id,
        payload={"transaction_id": resolved_tid, "razorpay_order_id": oid, "reason": failure_reason[:200]},
        db_path=db_path,
    )
    return {
        "found": True,
        "updated": True,
        "credited": False,
        "transaction_id": resolved_tid,
        "status": target_status,
        "reason": failure_reason,
    }


def apply_verified_topup_activation(
    *,
    transaction_id: str = "",
    razorpay_order_id: str = "",
    provider: str,
    provider_reference: str,
    event_metadata: Optional[dict[str, Any]] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Credit user's wallet atomically & idempotently ONLY after verified payment."""
    init_db(db_path)
    now_iso = _utcnow_iso()
    tid_in = (transaction_id or "").strip()
    oid_in = (razorpay_order_id or "").strip()
    pay_ref = (provider_reference or "").strip()
    already_processed = False
    existing_balance = 0

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            ensure_wallet_tables(conn)
            row = None
            if tid_in:
                row = conn.execute("SELECT * FROM credit_topups WHERE transaction_id = ?", (tid_in,)).fetchone()
            if not row and oid_in:
                row = conn.execute("SELECT * FROM credit_topups WHERE razorpay_order_id = ? LIMIT 1", (oid_in,)).fetchone()
            if not row:
                conn.execute("ROLLBACK;")
                return {"found": False, "credited": False}

            uid = str(row["user_id"])
            qty = int(row["credits"])
            resolved_tid = str(row["transaction_id"])

            if row["status"] == "credited":
                bal_row = conn.execute("SELECT balance_credits FROM credit_wallets WHERE user_id = ?", (uid,)).fetchone()
                existing_balance = int(bal_row["balance_credits"]) if bal_row else 0
                already_processed = True
                conn.execute("COMMIT;")
            else:
                if pay_ref:
                    dup_pay = conn.execute(
                        "SELECT transaction_id FROM credit_topups WHERE razorpay_payment_id = ? AND transaction_id != ? LIMIT 1",
                        (pay_ref, resolved_tid),
                    ).fetchone()
                    if dup_pay:
                        bal_row = conn.execute("SELECT balance_credits FROM credit_wallets WHERE user_id = ?", (uid,)).fetchone()
                        existing_balance = int(bal_row["balance_credits"]) if bal_row else 0
                        already_processed = True
                        conn.execute("COMMIT;")
                if not already_processed:
                    conn.execute(
                        """
                        UPDATE credit_topups
                        SET status = 'credited', provider = ?, provider_reference = ?,
                            razorpay_payment_id = CASE WHEN ? != '' THEN ? ELSE razorpay_payment_id END,
                            failure_reason = '', updated_at = ?
                        WHERE transaction_id = ?
                        """,
                        (provider, pay_ref, pay_ref, pay_ref, now_iso, resolved_tid),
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

    meta = event_metadata or {}
    pkg_label = str(row["package_name"] or row["package_id"] or f"{qty:,} Credits Pack")
    buyer_state = str(meta.get("customer_state") or row["buyer_state"] or "")
    amount_paid = meta.get("amount_paid") if meta.get("amount_paid") is not None else row["amount"]

    # Always ensure GST invoice exists (idempotent per transaction_id)
    invoice: Optional[dict[str, Any]] = None
    try:
        invoice = create_gst_invoice_for_transaction(
            transaction_id=resolved_tid,
            user_id=uid,
            plan_id=str(row["package_id"] or f"payg_{qty}_credits"),
            billing_cycle="one_time",
            amount=float(amount_paid) if amount_paid is not None else 0.0,
            currency=str(meta.get("currency") or row["currency"] or "INR"),
            provider=provider,
            provider_reference=pay_ref,
            customer_email=str(meta.get("customer_email") or ""),
            customer_state=buyer_state,
            purchase_type="credit_topup",
            item_description=f"Dakini AI Credit Package - {pkg_label} ({qty:,} credits)",
            prices_include_gst=True,
            db_path=db_path,
        )
    except Exception as inv_exc:
        wallet_logger.warning("Failed to generate GST invoice for topup %s: %s", resolved_tid, inv_exc)

    if already_processed:
        return {
            "found": True,
            "already_processed": True,
            "credited": False,
            "transaction_id": resolved_tid,
            "user_id": uid,
            "balance_credits": existing_balance,
            "invoice_id": (invoice or {}).get("invoice_id"),
            "invoice_number": (invoice or {}).get("invoice_number"),
        }

    append_audit_event(
        category="wallet",
        action="topup_credited_verified",
        actor_user_id=uid,
        subject_id=str(row["topup_id"]),
        payload={
            "transaction_id": resolved_tid,
            "credits": qty,
            "provider": provider,
            "provider_reference": pay_ref,
            "new_balance": new_balance,
            "invoice_number": (invoice or {}).get("invoice_number"),
        },
        db_path=db_path,
    )
    try:
        from app.services.product_features import create_notification
        create_notification(
            user_id=uid,
            kind="success",
            title="Credits added to your wallet",
            message=f"{qty:,} credits added via {provider.title()}. Invoice: {(invoice or {}).get('invoice_number') or 'issued'}.",
            link_url="/usage",
            db_path=db_path,
        )
    except Exception:
        pass

    return {
        "found": True,
        "credited": True,
        "transaction_id": resolved_tid,
        "user_id": uid,
        "credits_added": qty,
        "balance_credits": new_balance,
        "invoice_id": (invoice or {}).get("invoice_id"),
        "invoice_number": (invoice or {}).get("invoice_number"),
    }
