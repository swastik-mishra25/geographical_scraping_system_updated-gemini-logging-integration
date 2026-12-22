"""Tamper-evident SHA-256 hash-chained audit log for security, billing, and subscription events (LG-06)."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Optional
import uuid

from app.config import DATABASE_PATH
from app.logging_config import _sanitize_value
from app.services.persistence import _DB_LOCK, _get_connection

GENESIS_HASH = "0" * 64


def ensure_audit_chain_table(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_chain (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT UNIQUE NOT NULL,
            category TEXT NOT NULL,
            action TEXT NOT NULL,
            actor_user_id TEXT DEFAULT '',
            subject_id TEXT DEFAULT '',
            payload_json TEXT NOT NULL DEFAULT '{}',
            prev_hash TEXT NOT NULL,
            entry_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_chain_cat ON audit_chain(category, seq DESC);")


def _compute_entry_hash(
    prev_hash: str,
    event_id: str,
    category: str,
    action: str,
    actor_user_id: str,
    subject_id: str,
    payload_json: str,
    created_at: str,
) -> str:
    material = "|".join([
        prev_hash,
        event_id,
        category,
        action,
        actor_user_id,
        subject_id,
        payload_json,
        created_at,
    ]).encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def append_audit_event(
    *,
    category: str,
    action: str,
    actor_user_id: str = "",
    subject_id: str = "",
    payload: Optional[dict[str, Any]] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Append an immutable hash-chained audit entry linked to the previous entry's SHA-256 digest."""
    now_iso = datetime.now(timezone.utc).isoformat()
    event_id = f"aud_{uuid.uuid4().hex[:16]}"
    safe_payload = _sanitize_value(payload or {})
    payload_json = json.dumps(safe_payload, sort_keys=True, default=str)

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            ensure_audit_chain_table(conn)
            last = conn.execute(
                "SELECT entry_hash FROM audit_chain ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            prev_hash = str(last["entry_hash"]) if last else GENESIS_HASH
            entry_hash = _compute_entry_hash(
                prev_hash, event_id, category, action, actor_user_id, subject_id, payload_json, now_iso
            )
            conn.execute(
                """
                INSERT INTO audit_chain (
                    event_id, category, action, actor_user_id, subject_id,
                    payload_json, prev_hash, entry_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, category, action, actor_user_id, subject_id, payload_json, prev_hash, entry_hash, now_iso),
            )
            conn.execute("COMMIT;")
            return {
                "event_id": event_id,
                "category": category,
                "action": action,
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
                "created_at": now_iso,
            }
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()


def verify_audit_chain(db_path: str = DATABASE_PATH) -> dict[str, Any]:
    """Recompute and verify every SHA-256 link in audit_chain to detect tampering or deletion."""
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_audit_chain_table(conn)
            rows = conn.execute("SELECT * FROM audit_chain ORDER BY seq ASC").fetchall()
        finally:
            conn.close()

    expected_prev = GENESIS_HASH
    for row in rows:
        actual_prev = str(row["prev_hash"])
        if actual_prev != expected_prev:
            return {
                "valid": False,
                "entries_checked": int(row["seq"]),
                "broken_seq": int(row["seq"]),
                "reason": "prev_hash_mismatch",
            }
        recomputed = _compute_entry_hash(
            actual_prev,
            str(row["event_id"]),
            str(row["category"]),
            str(row["action"]),
            str(row["actor_user_id"] or ""),
            str(row["subject_id"] or ""),
            str(row["payload_json"]),
            str(row["created_at"]),
        )
        if recomputed != str(row["entry_hash"]):
            return {
                "valid": False,
                "entries_checked": int(row["seq"]),
                "broken_seq": int(row["seq"]),
                "reason": "entry_hash_mismatch",
            }
        expected_prev = recomputed

    return {
        "valid": True,
        "entries_checked": len(rows),
        "broken_seq": None,
        "head_hash": expected_prev,
    }


def list_audit_events(limit: int = 100, category: str = "", db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_audit_chain_table(conn)
            if category:
                rows = conn.execute(
                    "SELECT * FROM audit_chain WHERE category = ? ORDER BY seq DESC LIMIT ?",
                    (category, max(1, min(500, int(limit)))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_chain ORDER BY seq DESC LIMIT ?",
                    (max(1, min(500, int(limit))),),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
