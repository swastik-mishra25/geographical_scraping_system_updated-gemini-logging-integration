"""Failed-renewal dunning schedule, grace window handling & audit trail (PR-06).

Declined or failed payment webhooks NEVER unlock paid plans; existing paid subscriptions
transition to ``past_due`` with a configurable retry/grace window.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from typing import Any
import uuid

from app.config import DATABASE_PATH
from app.services.audit_log import append_audit_event
from app.services.persistence import _DB_LOCK, _get_connection, init_db

DUNNING_RETRY_DAYS = (1, 3, 7)


def ensure_dunning_table(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS dunning_events (
            dunning_id TEXT PRIMARY KEY,
            transaction_id TEXT DEFAULT '',
            user_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            provider_reference TEXT DEFAULT '',
            attempt_number INTEGER NOT NULL DEFAULT 1,
            reason TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'past_due',
            next_retry_at TEXT NOT NULL,
            grace_until TEXT NOT NULL,
            notification_status TEXT NOT NULL DEFAULT 'pending_smtp',
            created_at TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_dunning_user ON dunning_events(user_id, created_at DESC);")


def process_failed_payment_event(
    *,
    transaction_id: str,
    user_id: str = "",
    provider: str,
    provider_reference: str = "",
    reason: str = "Payment failed or declined",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Record a failed payment/renewal event idempotently without activating paid access."""
    init_db(db_path)
    grace_days = max(1, int(os.getenv("DUNNING_GRACE_DAYS", "7") or "7"))
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            ensure_dunning_table(conn)

            # Resolve user_id from payment_transactions if omitted
            resolved_uid = (user_id or "").strip()
            if transaction_id:
                tx = conn.execute(
                    "SELECT user_id, plan_id, status FROM payment_transactions WHERE transaction_id = ?",
                    (transaction_id,),
                ).fetchone()
                if tx:
                    resolved_uid = resolved_uid or str(tx["user_id"])
                    if tx["status"] != "verified":
                        conn.execute(
                            "UPDATE payment_transactions SET status = 'failed', provider_reference = ?, updated_at = ? WHERE transaction_id = ?",
                            (provider_reference, now_iso, transaction_id),
                        )

            if not resolved_uid:
                conn.execute("ROLLBACK;")
                return {"recorded": False, "reason": "unable_to_resolve_user"}

            # Dedupe repeated identical failure webhook
            if provider_reference:
                dup = conn.execute(
                    "SELECT dunning_id, attempt_number, next_retry_at, grace_until FROM dunning_events WHERE provider_reference = ? AND user_id = ? LIMIT 1",
                    (provider_reference, resolved_uid),
                ).fetchone()
                if dup:
                    conn.execute("COMMIT;")
                    return {"recorded": True, "already_processed": True, **dict(dup)}

            cnt_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM dunning_events WHERE user_id = ? AND status = 'past_due'",
                (resolved_uid,),
            ).fetchone()
            attempt_num = int(cnt_row["cnt"] if cnt_row else 0) + 1
            retry_idx = min(attempt_num - 1, len(DUNNING_RETRY_DAYS) - 1)
            next_retry_at = (now + timedelta(days=DUNNING_RETRY_DAYS[retry_idx])).isoformat()
            grace_until = (now + timedelta(days=grace_days)).isoformat()

            # Mark existing PAID subscription as past_due; NEVER upgrade a Free user!
            sub = conn.execute(
                "SELECT plan_id FROM user_subscriptions WHERE user_id = ?",
                (resolved_uid,),
            ).fetchone()
            new_sub_status = "unchanged"
            if sub and str(sub["plan_id"]) != "free":
                conn.execute(
                    "UPDATE user_subscriptions SET status = 'past_due', updated_at = ? WHERE user_id = ?",
                    (now_iso, resolved_uid),
                )
                new_sub_status = "past_due"

            dunning_id = f"dun_{uuid.uuid4().hex[:12]}"
            smtp_ready = bool((os.getenv("SMTP_HOST") or "").strip() and (os.getenv("SMTP_USERNAME") or "").strip())
            notif_status = "queued_for_email" if smtp_ready else "smtp_not_configured"

            conn.execute(
                """
                INSERT INTO dunning_events (
                    dunning_id, transaction_id, user_id, provider, provider_reference,
                    attempt_number, reason, status, next_retry_at, grace_until,
                    notification_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'past_due', ?, ?, ?, ?)
                """,
                (
                    dunning_id, transaction_id, resolved_uid, provider, provider_reference,
                    attempt_num, reason[:400], next_retry_at, grace_until, notif_status, now_iso,
                ),
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    append_audit_event(
        category="dunning",
        action="payment_failed_recorded",
        actor_user_id=resolved_uid,
        subject_id=dunning_id,
        payload={
            "transaction_id": transaction_id,
            "provider": provider,
            "attempt_number": attempt_num,
            "subscription_status": new_sub_status,
            "next_retry_at": next_retry_at,
        },
        db_path=db_path,
    )
    return {
        "recorded": True,
        "activated": False,
        "dunning_id": dunning_id,
        "user_id": resolved_uid,
        "attempt_number": attempt_num,
        "subscription_status": new_sub_status,
        "next_retry_at": next_retry_at,
        "grace_until": grace_until,
        "notification_status": notif_status,
    }


def list_dunning_events(user_id: str, limit: int = 20, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_dunning_table(conn)
            rows = conn.execute(
                "SELECT * FROM dunning_events WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, min(100, int(limit)))),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
