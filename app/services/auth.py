"""Authentication, password hashing, session management, and brute-force protection.

Design notes:
- Password hashing uses Python stdlib ``hashlib.scrypt`` (memory-hard, per-user 16-byte salt,
  constant-time verification via ``hmac.compare_digest``). Zero third-party auth dependencies.
- Session tokens, password-reset tokens, and email-verification tokens are CSPRNG values
  generated with ``secrets.token_urlsafe(32)`` and stored strictly as SHA-256 hex digests.
- Rate limits for login, signup, and password-reset requests are persisted in SQLite
  (``auth_rate_limits``) so brute-force protection survives restarts.
- Email verification and password-reset emails integrate with the configured SMTP relay
  (``app.email_outreach.config``) when available and degrade honestly when unconfigured.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.config import DATABASE_PATH
from app.logging_config import log_execution
from app.services.persistence import _DB_LOCK, _get_connection, init_db

auth_logger = logging.getLogger("dakini.auth")

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9._%+-]{0,62}[A-Za-z0-9])?@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.[A-Za-z]{2,24}$"
)

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SESSION_COOKIE_NAME = "dakini_session"

# Pre-computed dummy hash for constant-time user-not-found login resistance.
_DUMMY_SALT = b"dakini-dummy-salt-01"
_DUMMY_HASH_B64 = base64.b64encode(
    hashlib.scrypt(b"dummy-password-value", salt=_DUMMY_SALT, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)
).decode("ascii")
_DUMMY_STORED_HASH = f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${base64.b64encode(_DUMMY_SALT).decode('ascii')}${_DUMMY_HASH_B64}"

# Optional hook registered by Stage 2 subscription service to provision a default plan on signup.
_ON_USER_CREATED_HOOK: Optional[Any] = None


def set_on_user_created_hook(hook: Any) -> None:
    """Register callback invoked as ``hook(user_id, db_path)`` after creating a new user."""
    global _ON_USER_CREATED_HOOK
    _ON_USER_CREATED_HOOK = hook


# =========================================================================
# Environment-driven Auth Configuration
# =========================================================================

def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def get_auth_config() -> dict[str, Any]:
    admin_emails_raw = os.getenv("AUTH_ADMIN_EMAILS", "")
    admin_emails = {e.strip().lower() for e in admin_emails_raw.split(",") if e.strip()}
    return {
        "session_ttl_hours": _int_env("AUTH_SESSION_TTL_HOURS", 24, 1),
        "remember_ttl_days": _int_env("AUTH_REMEMBER_TTL_DAYS", 30, 1),
        "password_min_length": _int_env("AUTH_PASSWORD_MIN_LENGTH", 8, 8),
        "reset_token_ttl_minutes": _int_env("AUTH_RESET_TOKEN_TTL_MINUTES", 30, 5),
        "verification_token_ttl_hours": _int_env("AUTH_VERIFICATION_TOKEN_TTL_HOURS", 24, 1),
        "rate_limit_max_attempts": _int_env("AUTH_RATE_LIMIT_MAX_ATTEMPTS", 10, 3),
        "rate_limit_window_seconds": _int_env("AUTH_RATE_LIMIT_WINDOW_SECONDS", 900, 60),
        "signup_rate_limit_max": _int_env("AUTH_SIGNUP_RATE_LIMIT_MAX", 10, 3),
        "signup_rate_limit_window_seconds": _int_env("AUTH_SIGNUP_RATE_LIMIT_WINDOW_SECONDS", 3600, 60),
        "cookie_secure": _bool_env("AUTH_COOKIE_SECURE", False),
        "cookie_samesite": (os.getenv("AUTH_COOKIE_SAMESITE", "lax").strip().lower() or "lax"),
        "public_base_url": (os.getenv("APP_PUBLIC_BASE_URL") or os.getenv("EMAIL_PUBLIC_BASE_URL") or "http://127.0.0.1:8000").strip().rstrip("/"),
        "admin_emails": admin_emails,
        "require_email_verification": _bool_env("AUTH_REQUIRE_EMAIL_VERIFICATION", False),
    }


def is_auth_email_configured() -> bool:
    """Return True if an SMTP relay is configured for verification / password-reset emails."""
    try:
        from app.email_outreach.config import get_email_settings
        return get_email_settings().is_smtp_configured
    except Exception:
        return False


# =========================================================================
# Exceptions
# =========================================================================

class AuthError(Exception):
    """Base authentication error carrying an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400, code: str = "auth_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class AuthRateLimitError(AuthError):
    def __init__(self, message: str, retry_after: int = 60):
        super().__init__(message, status_code=429, code="rate_limit_exceeded")
        self.retry_after = max(1, int(retry_after))


# =========================================================================
# Crypto & Validation Helpers
# =========================================================================

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def hash_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    try:
        scheme, n_s, r_s, p_s, salt_b64, hash_b64 = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(hash_b64.encode("ascii"))
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_email_address(email: str) -> str:
    clean = normalize_email(email)
    if not clean or len(clean) > 254 or not EMAIL_RE.fullmatch(clean):
        raise AuthError("Please enter a valid email address.", status_code=422, code="invalid_email")
    return clean


def validate_password_strength(password: str, *, min_length: Optional[int] = None) -> str:
    cfg_min = min_length or get_auth_config()["password_min_length"]
    if not isinstance(password, str) or len(password) < cfg_min:
        raise AuthError(
            f"Password must be at least {cfg_min} characters long.",
            status_code=422,
            code="weak_password",
        )
    if len(password) > 128:
        raise AuthError("Password must be 128 characters or fewer.", status_code=422, code="weak_password")
    if not re.search(r"[a-z]", password):
        raise AuthError("Password must include at least one lowercase letter.", status_code=422, code="weak_password")
    if not re.search(r"[A-Z]", password):
        raise AuthError("Password must include at least one uppercase letter.", status_code=422, code="weak_password")
    if not re.search(r"\d", password):
        raise AuthError("Password must include at least one number.", status_code=422, code="weak_password")
    return password


def validate_full_name(full_name: str) -> str:
    clean = re.sub(r"\s+", " ", (full_name or "")).strip()
    if len(clean) < 2 or len(clean) > 120:
        raise AuthError("Full name must be between 2 and 120 characters.", status_code=422, code="invalid_name")
    return clean


def public_user_dict(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    """Return safe user profile fields (never exposes password hashes or tokens)."""
    d = dict(row)
    return {
        "user_id": d["user_id"],
        "full_name": d["full_name"],
        "email": d["email"],
        "role": d.get("role") or "user",
        "is_active": bool(d.get("is_active", 1)),
        "email_verified": bool(d.get("email_verified", 0)),
        "terms_accepted_at": d.get("terms_accepted_at") or "",
        "created_at": d.get("created_at") or "",
        "updated_at": d.get("updated_at") or "",
        "last_login_at": d.get("last_login_at") or "",
    }


# =========================================================================
# Persistent Brute-Force Rate Limiting
# =========================================================================

def check_and_increment_rate_limit(
    bucket_key: str,
    *,
    max_attempts: int,
    window_seconds: int,
    db_path: str = DATABASE_PATH,
) -> None:
    """Enforce persistent sliding-window rate limit for auth actions."""
    init_db(db_path)
    now_ts = _now().timestamp()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT attempts, window_start, locked_until FROM auth_rate_limits WHERE bucket_key = ?",
                (bucket_key,),
            ).fetchone()
            if row:
                locked_until = float(row["locked_until"] or 0.0)
                if locked_until > now_ts:
                    retry_after = int(max(1, locked_until - now_ts))
                    conn.execute("COMMIT;")
                    raise AuthRateLimitError(
                        f"Too many attempts. Please wait {retry_after} seconds before trying again.",
                        retry_after=retry_after,
                    )
                window_start = float(row["window_start"] or 0.0)
                attempts = int(row["attempts"] or 0)
                if (now_ts - window_start) >= window_seconds:
                    attempts = 1
                    window_start = now_ts
                    locked_until = 0.0
                else:
                    attempts += 1
                    if attempts > max_attempts:
                        locked_until = now_ts + window_seconds
                        conn.execute(
                            "UPDATE auth_rate_limits SET attempts = ?, window_start = ?, locked_until = ? WHERE bucket_key = ?",
                            (attempts, window_start, locked_until, bucket_key),
                        )
                        conn.execute("COMMIT;")
                        raise AuthRateLimitError(
                            f"Too many attempts. Account action temporarily locked for {window_seconds} seconds.",
                            retry_after=window_seconds,
                        )
                conn.execute(
                    "UPDATE auth_rate_limits SET attempts = ?, window_start = ?, locked_until = ? WHERE bucket_key = ?",
                    (attempts, window_start, locked_until, bucket_key),
                )
            else:
                conn.execute(
                    "INSERT INTO auth_rate_limits (bucket_key, attempts, window_start, locked_until) VALUES (?, 1, ?, 0.0)",
                    (bucket_key, now_ts),
                )
            conn.execute("COMMIT;")
        except AuthRateLimitError:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()


def clear_rate_limit(bucket_key: str, db_path: str = DATABASE_PATH) -> None:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute("DELETE FROM auth_rate_limits WHERE bucket_key = ?", (bucket_key,))
        finally:
            conn.close()


# =========================================================================
# Auth Email Dispatch Integration Point
# =========================================================================

def _send_auth_email_if_configured(to_email: str, subject: str, body_text: str) -> dict[str, Any]:
    """Send transactional auth email through configured SMTP relay, or report unconfigured."""
    try:
        from app.email_outreach.config import get_email_settings
        from app.email_outreach.email_provider import OutboundEmailPayload
        from app.email_outreach.smtp_provider import SMTPProvider

        cfg = get_email_settings()
        if not cfg.is_smtp_configured:
            return {"sent": False, "delivery_mode": "smtp_not_configured"}

        prov = SMTPProvider(cfg)
        payload = OutboundEmailPayload(
            email_id=f"auth_{uuid.uuid4().hex[:10]}",
            campaign_id="auth_system",
            from_email=cfg.from_address,
            from_name=cfg.from_name or "Dakini AI Security",
            to_email=to_email,
            to_name="",
            subject=subject,
            body_text=body_text,
            body_html="",
        )
        res = prov.send_email(payload)
        return {
            "sent": bool(res.outcome == "accepted"),
            "delivery_mode": "smtp" if res.outcome == "accepted" else f"smtp_{res.outcome}",
            "error": res.error or "",
        }
    except Exception as exc:
        log_execution(
            auth_logger,
            "AUTH_EMAIL_DISPATCH_ERROR",
            f"Transactional auth email failed: {type(exc).__name__}",
            level=logging.WARNING,
            error=str(exc)[:160],
        )
        return {"sent": False, "delivery_mode": "smtp_error", "error": type(exc).__name__}


# =========================================================================
# User Registration, Login, Sessions, Logout
# =========================================================================

def register_user(
    *,
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    terms_accepted: bool,
    ip_address: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Validate and register a new user with scrypt hashing and default subscription hook."""
    init_db(db_path)
    cfg = get_auth_config()

    # Rate limit signup per IP
    if ip_address:
        check_and_increment_rate_limit(
            f"signup:{ip_address}",
            max_attempts=cfg["signup_rate_limit_max"],
            window_seconds=cfg["signup_rate_limit_window_seconds"],
            db_path=db_path,
        )

    clean_name = validate_full_name(full_name)
    clean_email = validate_email_address(email)
    if not terms_accepted:
        raise AuthError(
            "You must accept the Terms and Conditions to create an account.",
            status_code=422,
            code="terms_not_accepted",
        )
    validate_password_strength(password, min_length=cfg["password_min_length"])
    if not hmac.compare_digest(password, confirm_password or ""):
        raise AuthError("Password and confirm password do not match.", status_code=422, code="password_mismatch")

    now = _now()
    now_iso = now.isoformat()
    user_id = f"usr_{uuid.uuid4().hex[:16]}"
    pw_hash = hash_password(password)
    role = "admin" if clean_email in cfg["admin_emails"] else "user"

    raw_verify_token = secrets.token_urlsafe(32)
    verify_hash = hash_token(raw_verify_token)
    verify_expires = (now + timedelta(hours=cfg["verification_token_ttl_hours"])).isoformat()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            existing = conn.execute(
                "SELECT user_id FROM users WHERE LOWER(email) = LOWER(?)",
                (clean_email,),
            ).fetchone()
            if existing:
                raise AuthError(
                    "An account with this email address already exists.",
                    status_code=409,
                    code="email_already_exists",
                )
            with conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        user_id, full_name, email, password_hash, role,
                        is_active, email_verified, terms_accepted_at,
                        verification_token_hash, verification_token_expires_at,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        clean_name,
                        clean_email,
                        pw_hash,
                        role,
                        now_iso,
                        verify_hash,
                        verify_expires,
                        now_iso,
                        now_iso,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise AuthError(
                "An account with this email address already exists.",
                status_code=409,
                code="email_already_exists",
            ) from exc
        finally:
            conn.close()

    # Provision default subscription plan (Stage 2 hook)
    if callable(_ON_USER_CREATED_HOOK):
        try:
            _ON_USER_CREATED_HOOK(user_id, db_path)
        except Exception as exc:
            log_execution(
                auth_logger,
                "USER_PROVISION_HOOK_ERROR",
                f"Failed running post-signup hook for {user_id}: {type(exc).__name__}",
                level=logging.ERROR,
                user_id=user_id,
                error=str(exc)[:200],
            )

    verify_url = f"{cfg['public_base_url']}/verify-email?token={raw_verify_token}"
    email_result = _send_auth_email_if_configured(
        clean_email,
        "Verify your Dakini AI account",
        f"Hello {clean_name},\n\nPlease verify your email address by visiting:\n{verify_url}\n\n"
        f"This link expires in {cfg['verification_token_ttl_hours']} hours.\n",
    )
    if not email_result.get("sent"):
        log_execution(
            auth_logger,
            "AUTH_VERIFICATION_EMAIL_PENDING_CONFIG",
            f"Verification email integration ready for {user_id}; SMTP relay not configured",
            user_id=user_id,
            delivery_mode=email_result.get("delivery_mode"),
        )

    user = get_user_by_id(user_id, db_path=db_path)
    log_execution(auth_logger, "AUTH_SIGNUP_SUCCESS", f"Registered new user {user_id}", user_id=user_id, role=role)
    return {
        "user": user,
        "email_verification": {
            "verified": False,
            "required": cfg["require_email_verification"],
            "sent": bool(email_result.get("sent")),
            "delivery_mode": email_result.get("delivery_mode"),
        },
    }


def create_session(
    user_id: str,
    *,
    remember_me: bool = False,
    ip_address: str = "",
    user_agent: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Create a persisted opaque session and return raw token (only once) + metadata."""
    init_db(db_path)
    cfg = get_auth_config()
    now = _now()
    ttl = timedelta(days=cfg["remember_ttl_days"]) if remember_me else timedelta(hours=cfg["session_ttl_hours"])
    expires_at = now + ttl
    raw_token = secrets.token_urlsafe(32)
    token_hash_val = hash_token(raw_token)
    csrf_token = secrets.token_urlsafe(24)
    session_id = f"ses_{uuid.uuid4().hex[:16]}"

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO user_sessions (
                        session_id, user_id, token_hash, csrf_token, remember_me,
                        ip_address, user_agent, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        user_id,
                        token_hash_val,
                        csrf_token,
                        1 if remember_me else 0,
                        (ip_address or "")[:120],
                        (user_agent or "")[:250],
                        now.isoformat(),
                        expires_at.isoformat(),
                    ),
                )
                conn.execute(
                    "UPDATE users SET last_login_at = ?, updated_at = ? WHERE user_id = ?",
                    (now.isoformat(), now.isoformat(), user_id),
                )
        finally:
            conn.close()

    return {
        "session_id": session_id,
        "access_token": raw_token,
        "token_type": "bearer",
        "csrf_token": csrf_token,
        "remember_me": bool(remember_me),
        "expires_at": expires_at.isoformat(),
        "max_age_seconds": int(ttl.total_seconds()),
    }


def authenticate_user(
    *,
    email: str,
    password: str,
    remember_me: bool = False,
    ip_address: str = "",
    user_agent: str = "",
    db_path: str = DATABASE_PATH,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify credentials with brute-force rate limiting and constant-time comparison."""
    init_db(db_path)
    cfg = get_auth_config()
    clean_email = normalize_email(email)

    if not clean_email or not password:
        raise AuthError("Email and password are required.", status_code=422, code="missing_credentials")

    acct_bucket = f"login:{ip_address or 'unknown'}:{clean_email}"
    check_and_increment_rate_limit(
        acct_bucket,
        max_attempts=cfg["rate_limit_max_attempts"],
        window_seconds=cfg["rate_limit_window_seconds"],
        db_path=db_path,
    )

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
                (clean_email,),
            ).fetchone()
        finally:
            conn.close()

    if not row:
        # Constant-time dummy verify to avoid timing-based email enumeration
        verify_password(password, _DUMMY_STORED_HASH)
        log_execution(auth_logger, "AUTH_LOGIN_FAILED", "Login rejected (invalid credentials)", level=logging.WARNING)
        raise AuthError("Invalid email or password.", status_code=401, code="invalid_credentials")

    if not verify_password(password, row["password_hash"]):
        log_execution(
            auth_logger,
            "AUTH_LOGIN_FAILED",
            "Login rejected (invalid password)",
            level=logging.WARNING,
            user_id=row["user_id"],
        )
        raise AuthError("Invalid email or password.", status_code=401, code="invalid_credentials")

    if not bool(row["is_active"]):
        raise AuthError("Your account has been deactivated. Contact support.", status_code=403, code="account_inactive")

    if cfg["require_email_verification"] and not bool(row["email_verified"]):
        raise AuthError(
            "Please verify your email address before logging in.",
            status_code=403,
            code="email_not_verified",
        )

    clear_rate_limit(acct_bucket, db_path=db_path)
    session = create_session(
        row["user_id"],
        remember_me=remember_me,
        ip_address=ip_address,
        user_agent=user_agent,
        db_path=db_path,
    )
    user = get_user_by_id(row["user_id"], db_path=db_path)
    log_execution(auth_logger, "AUTH_LOGIN_SUCCESS", f"User logged in ({row['user_id']})", user_id=row["user_id"])
    return user, session


def get_session_and_user(raw_token: str, db_path: str = DATABASE_PATH) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    """Validate raw bearer/cookie token and return ``(user, session_meta)`` if active and unexpired."""
    if not raw_token or len(raw_token) < 16:
        return None
    init_db(db_path)
    t_hash = hash_token(raw_token)
    now = _now()

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                """
                SELECT s.session_id, s.user_id, s.csrf_token, s.remember_me,
                       s.created_at AS session_created_at, s.expires_at, s.revoked_at,
                       u.full_name, u.email, u.role, u.is_active, u.email_verified,
                       u.terms_accepted_at, u.created_at, u.updated_at, u.last_login_at
                FROM user_sessions s
                INNER JOIN users u ON u.user_id = s.user_id
                WHERE s.token_hash = ?
                """,
                (t_hash,),
            ).fetchone()
        finally:
            conn.close()

    if not row:
        return None
    if row["revoked_at"]:
        return None
    if not bool(row["is_active"]):
        return None
    try:
        exp_dt = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
        if exp_dt.tzinfo is None:
            exp_dt = exp_dt.replace(tzinfo=timezone.utc)
        if exp_dt <= now:
            return None
    except Exception:
        return None

    user = public_user_dict(row)
    session_meta = {
        "session_id": row["session_id"],
        "csrf_token": row["csrf_token"],
        "remember_me": bool(row["remember_me"]),
        "expires_at": row["expires_at"],
    }
    return user, session_meta


def revoke_session(raw_token: str, db_path: str = DATABASE_PATH) -> bool:
    """Revoke a session token immediately (logout)."""
    if not raw_token:
        return False
    init_db(db_path)
    t_hash = hash_token(raw_token)
    now_iso = _now_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                cur = conn.execute(
                    "UPDATE user_sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                    (now_iso, t_hash),
                )
                return cur.rowcount > 0
        finally:
            conn.close()


def revoke_all_user_sessions(user_id: str, db_path: str = DATABASE_PATH) -> int:
    init_db(db_path)
    now_iso = _now_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                cur = conn.execute(
                    "UPDATE user_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now_iso, user_id),
                )
                return cur.rowcount
        finally:
            conn.close()


# =========================================================================
# Profile & Password Management
# =========================================================================

def get_user_by_id(user_id: str, db_path: str = DATABASE_PATH) -> Optional[dict[str, Any]]:
    if not user_id:
        return None
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return public_user_dict(row) if row else None
        finally:
            conn.close()


def update_user_profile(user_id: str, *, full_name: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    clean_name = validate_full_name(full_name)
    now_iso = _now_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                cur = conn.execute(
                    "UPDATE users SET full_name = ?, updated_at = ? WHERE user_id = ?",
                    (clean_name, now_iso, user_id),
                )
                if cur.rowcount == 0:
                    raise AuthError("User not found.", status_code=404, code="user_not_found")
        finally:
            conn.close()
    return get_user_by_id(user_id, db_path=db_path) or {}


def change_user_password(
    user_id: str,
    *,
    current_password: str,
    new_password: str,
    confirm_password: str,
    keep_session_id: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute("SELECT password_hash FROM users WHERE user_id = ?", (user_id,)).fetchone()
        finally:
            conn.close()
    if not row:
        raise AuthError("User not found.", status_code=404, code="user_not_found")
    if not verify_password(current_password, row["password_hash"]):
        raise AuthError("Current password is incorrect.", status_code=401, code="invalid_current_password")
    validate_password_strength(new_password)
    if not hmac.compare_digest(new_password, confirm_password or ""):
        raise AuthError("New password and confirm password do not match.", status_code=422, code="password_mismatch")

    new_hash = hash_password(new_password)
    now_iso = _now_iso()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute(
                    "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                    (new_hash, now_iso, user_id),
                )
                if keep_session_id:
                    conn.execute(
                        "UPDATE user_sessions SET revoked_at = ? WHERE user_id = ? AND session_id != ? AND revoked_at IS NULL",
                        (now_iso, user_id, keep_session_id),
                    )
                else:
                    conn.execute(
                        "UPDATE user_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                        (now_iso, user_id),
                    )
        finally:
            conn.close()
    log_execution(auth_logger, "AUTH_PASSWORD_CHANGED", f"Password changed for {user_id}", user_id=user_id)
    return {"success": True, "message": "Password updated successfully."}


# =========================================================================
# Password Reset & Email Verification Integration Points
# =========================================================================

def request_password_reset(
    email: str,
    *,
    ip_address: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Generate a reset token for an existing account without revealing whether the email exists."""
    init_db(db_path)
    cfg = get_auth_config()
    if ip_address:
        check_and_increment_rate_limit(
            f"forgot:{ip_address}",
            max_attempts=cfg["rate_limit_max_attempts"],
            window_seconds=cfg["rate_limit_window_seconds"],
            db_path=db_path,
        )
    clean_email = validate_email_address(email)

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT user_id, full_name, is_active FROM users WHERE LOWER(email) = LOWER(?)",
                (clean_email,),
            ).fetchone()
        finally:
            conn.close()

    smtp_ready = is_auth_email_configured()
    delivery_mode = "smtp" if smtp_ready else "smtp_not_configured"
    if row and bool(row["is_active"]):
        raw_token = secrets.token_urlsafe(32)
        expires = (_now() + timedelta(minutes=cfg["reset_token_ttl_minutes"])).isoformat()
        with _DB_LOCK:
            conn = _get_connection(db_path)
            try:
                with conn:
                    conn.execute(
                        "UPDATE users SET reset_token_hash = ?, reset_token_expires_at = ?, updated_at = ? WHERE user_id = ?",
                        (hash_token(raw_token), expires, _now_iso(), row["user_id"]),
                    )
            finally:
                conn.close()

        reset_url = f"{cfg['public_base_url']}/reset-password?token={raw_token}"
        send_res = _send_auth_email_if_configured(
            clean_email,
            "Reset your Dakini AI password",
            f"Hello {row['full_name']},\n\nUse this link to reset your password:\n{reset_url}\n\n"
            f"This link expires in {cfg['reset_token_ttl_minutes']} minutes. If you did not request this, ignore this email.\n",
        )
        delivery_mode = str(send_res.get("delivery_mode") or delivery_mode)
        log_execution(
            auth_logger,
            "AUTH_PASSWORD_RESET_REQUESTED",
            f"Password reset token issued for {row['user_id']}",
            user_id=row["user_id"],
            delivery_mode=delivery_mode,
        )

    msg = (
        "If an account exists for that email, a password reset link has been sent."
        if smtp_ready
        else (
            "Password reset request recorded. Note: outbound email delivery (SMTP) is not currently "
            "configured on this server — ask an administrator to configure SMTP_HOST, SMTP_USERNAME, "
            "SMTP_PASSWORD, and EMAIL_FROM_ADDRESS in .env to deliver reset emails."
        )
    )
    return {
        "accepted": True,
        "email_delivery_configured": smtp_ready,
        "delivery_mode": delivery_mode,
        "message": msg,
    }


def confirm_password_reset(
    *,
    token: str,
    new_password: str,
    confirm_password: str,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    clean_tok = (token or "").strip()
    if len(clean_tok) < 16:
        raise AuthError("Invalid or expired password reset token.", status_code=400, code="invalid_reset_token")
    validate_password_strength(new_password)
    if not hmac.compare_digest(new_password, confirm_password or ""):
        raise AuthError("Password and confirm password do not match.", status_code=422, code="password_mismatch")

    t_hash = hash_token(clean_tok)
    now = _now()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT user_id, reset_token_expires_at FROM users WHERE reset_token_hash = ?",
                (t_hash,),
            ).fetchone()
            if not row:
                raise AuthError("Invalid or expired password reset token.", status_code=400, code="invalid_reset_token")
            try:
                exp = datetime.fromisoformat(str(row["reset_token_expires_at"]).replace("Z", "+00:00"))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
            except Exception:
                exp = now - timedelta(seconds=1)
            if exp <= now:
                raise AuthError("Password reset token has expired.", status_code=400, code="reset_token_expired")

            new_hash = hash_password(new_password)
            now_iso = now.isoformat()
            with conn:
                conn.execute(
                    """
                    UPDATE users
                    SET password_hash = ?, reset_token_hash = '', reset_token_expires_at = '', updated_at = ?
                    WHERE user_id = ?
                    """,
                    (new_hash, now_iso, row["user_id"]),
                )
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now_iso, row["user_id"]),
                )
        finally:
            conn.close()

    log_execution(auth_logger, "AUTH_PASSWORD_RESET_COMPLETED", f"Password reset for {row['user_id']}", user_id=row["user_id"])
    return {"success": True, "message": "Password has been reset. Please log in with your new password."}


def verify_email_token(token: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    init_db(db_path)
    clean_tok = (token or "").strip()
    if len(clean_tok) < 16:
        raise AuthError("Invalid verification token.", status_code=400, code="invalid_verification_token")
    t_hash = hash_token(clean_tok)
    now = _now()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT user_id, verification_token_expires_at FROM users WHERE verification_token_hash = ?",
                (t_hash,),
            ).fetchone()
            if not row:
                raise AuthError("Invalid or already-used verification token.", status_code=400, code="invalid_verification_token")
            try:
                exp = datetime.fromisoformat(str(row["verification_token_expires_at"]).replace("Z", "+00:00"))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
            except Exception:
                exp = now - timedelta(seconds=1)
            if exp <= now:
                raise AuthError("Verification token has expired. Request a new one.", status_code=400, code="verification_token_expired")
            with conn:
                conn.execute(
                    """
                    UPDATE users
                    SET email_verified = 1, verification_token_hash = '', verification_token_expires_at = '', updated_at = ?
                    WHERE user_id = ?
                    """,
                    (now.isoformat(), row["user_id"]),
                )
        finally:
            conn.close()
    log_execution(auth_logger, "AUTH_EMAIL_VERIFIED", f"Verified email for {row['user_id']}", user_id=row["user_id"])
    return {"verified": True, "message": "Email address verified successfully."}


def resend_verification_email(user_id: str, db_path: str = DATABASE_PATH) -> dict[str, Any]:
    init_db(db_path)
    cfg = get_auth_config()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            row = conn.execute(
                "SELECT user_id, full_name, email, email_verified FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        finally:
            conn.close()
    if not row:
        raise AuthError("User not found.", status_code=404, code="user_not_found")
    if bool(row["email_verified"]):
        return {"sent": False, "already_verified": True, "delivery_mode": "already_verified", "message": "Email is already verified."}

    raw_token = secrets.token_urlsafe(32)
    expires = (_now() + timedelta(hours=cfg["verification_token_ttl_hours"])).isoformat()
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                conn.execute(
                    "UPDATE users SET verification_token_hash = ?, verification_token_expires_at = ?, updated_at = ? WHERE user_id = ?",
                    (hash_token(raw_token), expires, _now_iso(), user_id),
                )
        finally:
            conn.close()
    verify_url = f"{cfg['public_base_url']}/verify-email?token={raw_token}"
    res = _send_auth_email_if_configured(
        row["email"],
        "Verify your Dakini AI account",
        f"Hello {row['full_name']},\n\nVerify your email address:\n{verify_url}\n\n"
        f"Expires in {cfg['verification_token_ttl_hours']} hours.\n",
    )
    msg = (
        "Verification email sent."
        if res.get("sent")
        else "Verification token regenerated. Outbound SMTP email is not configured on this server."
    )
    return {
        "sent": bool(res.get("sent")),
        "already_verified": False,
        "delivery_mode": res.get("delivery_mode"),
        "email_delivery_configured": is_auth_email_configured(),
        "message": msg,
    }


def get_user_scraping_history(user_id: str, limit: int = 50, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    """Return research runs belonging strictly to the authenticated user."""
    init_db(db_path)
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            rows = conn.execute(
                """
                SELECT * FROM research_runs
                WHERE COALESCE(owner_user_id, '') = ? OR COALESCE(tenant_id, '') = ?
                ORDER BY started_at DESC
                LIMIT ?
                """,
                (user_id, user_id, max(1, min(500, int(limit)))),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
