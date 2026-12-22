"""Supabase Auth (GoTrue REST API) adapter for Dakini AI SaaS.

Communicates directly with ``{SUPABASE_URL}/auth/v1/*`` using ``httpx`` (zero new
dependencies), validates Bearer/cookie JWTs against Supabase Auth, and mirrors a
non-password shadow row into local SQLite ``users`` so existing SaaS foreign keys
(subscriptions, usage ledger, active jobs, scraping history, tenant isolation) work
identically without storing passwords locally.

Never silently falls back to local password auth when ``AUTH_PROVIDER=supabase``.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.config import DATABASE_PATH
from app.logging_config import log_execution
from app.services.auth import (
    AuthError,
    AuthRateLimitError,
    _ON_USER_CREATED_HOOK,
    get_auth_config,
    get_user_by_id,
    validate_email,
    validate_full_name,
    validate_password_strength,
)
from app.services.persistence import _DB_LOCK, _get_connection, init_db

sb_auth_logger = logging.getLogger("dakini.auth.supabase")

REFRESH_COOKIE_NAME = "dakini_refresh"
_PLACEHOLDER_PREFIXES = ("https://your-project-id.supabase.co", "your-supabase-")

# Test hook allowing httpx.MockTransport injection without touching live network
_HTTP_TRANSPORT: Optional[httpx.BaseTransport] = None


def set_supabase_auth_transport(transport: Optional[httpx.BaseTransport]) -> None:
    """Inject an httpx transport (used exclusively in offline tests)."""
    global _HTTP_TRANSPORT
    _HTTP_TRANSPORT = transport


def get_auth_provider() -> str:
    """Return configured auth provider: ``supabase`` or ``local``."""
    raw = os.getenv("AUTH_PROVIDER", "local").strip().lower()
    if raw == "supabase":
        return "supabase"
    return "local"


def get_supabase_auth_config() -> dict[str, Any]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    anon_key = (
        os.getenv("SUPABASE_ANON_KEY", "").strip()
        or os.getenv("SUPABASE_KEY", "").strip()
    )
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    url_ok = bool(url and url.startswith(("https://", "http://")) and not url.lower().startswith(_PLACEHOLDER_PREFIXES))
    key_ok = bool(anon_key and not anon_key.lower().startswith(_PLACEHOLDER_PREFIXES))
    return {
        "url": url,
        "anon_key": anon_key,
        "service_role_key": service_role_key,
        "configured": bool(url_ok and key_ok),
        "redirect_base_url": get_auth_config()["public_base_url"],
    }


def is_supabase_auth_configured() -> bool:
    return bool(get_supabase_auth_config()["configured"])


def _require_configured() -> dict[str, Any]:
    cfg = get_supabase_auth_config()
    if not cfg["configured"]:
        raise AuthError(
            "Supabase Auth is enabled (AUTH_PROVIDER=supabase), but SUPABASE_URL and "
            "SUPABASE_ANON_KEY (or SUPABASE_KEY) are not configured in .env.",
            status_code=503,
            code="supabase_auth_not_configured",
        )
    return cfg


def _headers(cfg: dict[str, Any], *, bearer_token: str = "", use_service_role: bool = False) -> dict[str, str]:
    api_key = cfg["service_role_key"] if (use_service_role and cfg["service_role_key"]) else cfg["anon_key"]
    h = {
        "apikey": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if bearer_token:
        h["Authorization"] = f"Bearer {bearer_token}"
    elif use_service_role and cfg["service_role_key"]:
        h["Authorization"] = f"Bearer {cfg['service_role_key']}"
    return h


def _extract_error_message(resp: httpx.Response, default_msg: str) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            return str(
                data.get("msg")
                or data.get("error_description")
                or data.get("message")
                or data.get("error")
                or default_msg
            )
    except Exception:
        pass
    return default_msg


def _request(
    method: str,
    path: str,
    *,
    cfg: dict[str, Any],
    json_body: Optional[dict[str, Any]] = None,
    params: Optional[dict[str, str]] = None,
    bearer_token: str = "",
    use_service_role: bool = False,
) -> httpx.Response:
    url = f"{cfg['url']}{path}"
    try:
        with httpx.Client(transport=_HTTP_TRANSPORT, timeout=10.0) as client:
            return client.request(
                method,
                url,
                headers=_headers(cfg, bearer_token=bearer_token, use_service_role=use_service_role),
                json=json_body,
                params=params,
            )
    except httpx.HTTPError as exc:
        log_execution(
            sb_auth_logger,
            "SUPABASE_AUTH_NETWORK_ERROR",
            f"Supabase Auth request failed ({method} {path}): {type(exc).__name__}",
            level=logging.ERROR,
            error=type(exc).__name__,
        )
        raise AuthError(
            "Unable to reach Supabase Auth service. Verify SUPABASE_URL and network connectivity.",
            status_code=502,
            code="supabase_auth_unreachable",
        ) from exc


def _raise_for_gotrue_error(resp: httpx.Response, *, context: str) -> None:
    if resp.is_success:
        return
    msg = _extract_error_message(resp, f"Supabase Auth {context} failed (HTTP {resp.status_code}).")
    low = msg.lower()
    if resp.status_code == 429:
        retry_after = 60
        try:
            retry_after = max(1, int(resp.headers.get("Retry-After", "60")))
        except ValueError:
            retry_after = 60
        raise AuthRateLimitError(msg, retry_after=retry_after)
    if context == "signup" and ("already registered" in low or "already exists" in low or resp.status_code == 422 and "exist" in low):
        raise AuthError("An account with this email address already exists.", status_code=409, code="email_already_exists")
    if context == "login" and resp.status_code in (400, 401):
        if "email not confirmed" in low:
            raise AuthError("Please verify your email address before logging in.", status_code=403, code="email_not_confirmed")
        raise AuthError("Invalid email or password.", status_code=401, code="invalid_credentials")
    if resp.status_code == 401:
        raise AuthError("Session is invalid or has expired. Please log in again.", status_code=401, code="invalid_session")
    if resp.status_code == 403:
        raise AuthError(msg, status_code=403, code="forbidden")
    if 400 <= resp.status_code < 500:
        raise AuthError(msg, status_code=resp.status_code, code=f"supabase_{context}_error")
    raise AuthError(msg, status_code=502, code="supabase_auth_error")


def sync_supabase_user_shadow(
    sb_user: dict[str, Any],
    *,
    fallback_full_name: str = "",
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Ensure a passwordless shadow profile exists in SQLite ``users`` for SaaS FKs."""
    init_db(db_path)
    uid = str(sb_user.get("id") or "").strip()
    email = str(sb_user.get("email") or "").strip().lower()
    if not uid or not email:
        raise AuthError("Supabase user response missing id or email.", status_code=502, code="invalid_supabase_user")

    meta = sb_user.get("user_metadata") if isinstance(sb_user.get("user_metadata"), dict) else {}
    full_name = str(meta.get("full_name") or meta.get("name") or fallback_full_name or email.split("@")[0]).strip()[:120]
    verified_at = str(sb_user.get("email_confirmed_at") or sb_user.get("confirmed_at") or "").strip()
    is_verified = 1 if verified_at else 0
    cfg = get_auth_config()
    role = "admin" if email in cfg["admin_emails"] else "user"
    now_iso = datetime.now(timezone.utc).isoformat()
    created_new = False

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            with conn:
                existing = conn.execute("SELECT user_id, role, full_name FROM users WHERE user_id = ?", (uid,)).fetchone()
                if existing:
                    eff_role = "admin" if (role == "admin" or existing["role"] == "admin") else "user"
                    eff_name = full_name or existing["full_name"]
                    conn.execute(
                        """
                        UPDATE users
                        SET email = ?, full_name = ?, role = ?, email_verified = ?,
                            email_verified_at = CASE WHEN ? != '' THEN ? ELSE email_verified_at END,
                            last_login_at = ?, updated_at = ?
                        WHERE user_id = ?
                        """,
                        (email, eff_name, eff_role, is_verified, verified_at, verified_at, now_iso, now_iso, uid),
                    )
                else:
                    # Insert new shadow user with unmatchable password_hash placeholder
                    conn.execute(
                        """
                        INSERT INTO users (
                            user_id, full_name, email, password_hash, role,
                            is_active, email_verified, email_verified_at,
                            terms_accepted_at, last_login_at, created_at, updated_at
                        ) VALUES (?, ?, ?, 'supabase_managed', ?, 1, ?, ?, ?, ?, ?, ?)
                        """,
                        (uid, full_name, email, role, is_verified, verified_at, now_iso, now_iso, now_iso, now_iso),
                    )
                    created_new = True
        finally:
            conn.close()

    if created_new and callable(_ON_USER_CREATED_HOOK):
        try:
            _ON_USER_CREATED_HOOK(uid, db_path)
        except Exception as exc:
            log_execution(
                sb_auth_logger,
                "USER_PROVISION_HOOK_ERROR",
                f"Failed running post-signup hook for Supabase user {uid}: {type(exc).__name__}",
                level=logging.ERROR,
                user_id=uid,
                error=str(exc)[:200],
            )

    user = get_user_by_id(uid, db_path=db_path)
    if not user:
        raise AuthError("Unable to load synchronized user profile.", status_code=500, code="shadow_sync_failed")
    user["auth_provider"] = "supabase"
    return user


def _build_session_dict(data: dict[str, Any], *, remember_me: bool = False) -> Optional[dict[str, Any]]:
    access_token = str(data.get("access_token") or "").strip()
    if not access_token:
        return None
    expires_in = int(data.get("expires_in") or 3600)
    expires_at_ts = data.get("expires_at")
    if expires_at_ts:
        try:
            expires_at_iso = datetime.fromtimestamp(int(expires_at_ts), tz=timezone.utc).isoformat()
        except Exception:
            expires_at_iso = datetime.now(timezone.utc).isoformat()
    else:
        from datetime import timedelta
        expires_at_iso = (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()

    cookie_max_age = max(expires_in, get_auth_config()["remember_ttl_days"] * 86400) if remember_me else expires_in
    return {
        "session_id": f"sb_{access_token[-12:]}",
        "access_token": access_token,
        "refresh_token": str(data.get("refresh_token") or "").strip(),
        "token_type": str(data.get("token_type") or "bearer").lower(),
        "expires_at": expires_at_iso,
        "expires_in": expires_in,
        "max_age_seconds": cookie_max_age,
        "remember_me": bool(remember_me),
        "csrf_token": "",
    }


def supabase_signup(
    *,
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    terms_accepted: bool,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    cfg = _require_configured()
    clean_name = validate_full_name(full_name)
    clean_email = validate_email(email)
    if password != confirm_password:
        raise AuthError("Password and confirm password do not match.", status_code=400, code="password_mismatch")
    validate_password_strength(password)
    if not terms_accepted:
        raise AuthError("You must accept the Terms and Conditions to register.", status_code=400, code="terms_required")

    resp = _request(
        "POST",
        "/auth/v1/signup",
        cfg=cfg,
        params={"redirect_to": f"{cfg['redirect_base_url']}/verify-email"},
        json_body={
            "email": clean_email,
            "password": password,
            "data": {"full_name": clean_name},
        },
    )
    _raise_for_gotrue_error(resp, context="signup")
    data = resp.json() if resp.content else {}
    sb_user = data.get("user") if isinstance(data.get("user"), dict) else data
    # Supabase returns an empty identities array for duplicate emails when email confirmation is enabled
    if isinstance(sb_user, dict) and sb_user.get("identities") == []:
        raise AuthError("An account with this email address already exists.", status_code=409, code="email_already_exists")

    user = sync_supabase_user_shadow(sb_user, fallback_full_name=clean_name, db_path=db_path)
    session = _build_session_dict(data, remember_me=False)
    verified = bool(user.get("email_verified"))
    log_execution(sb_auth_logger, "SUPABASE_SIGNUP_SUCCESS", f"Supabase user registered: {user['user_id']}", user_id=user["user_id"])
    return {
        "user": user,
        "session": session,
        "email_verification": {
            "verified": verified,
            "required": not verified and session is None,
            "sent": not verified,
            "delivery_mode": "supabase_auth",
        },
    }


def supabase_login(
    *,
    email: str,
    password: str,
    remember_me: bool = False,
    db_path: str = DATABASE_PATH,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg = _require_configured()
    clean_email = (email or "").strip().lower()
    if not clean_email or not password:
        raise AuthError("Email and password are required.", status_code=400, code="missing_credentials")

    resp = _request(
        "POST",
        "/auth/v1/token",
        cfg=cfg,
        params={"grant_type": "password"},
        json_body={"email": clean_email, "password": password},
    )
    _raise_for_gotrue_error(resp, context="login")
    data = resp.json() if resp.content else {}
    sb_user = data.get("user") if isinstance(data.get("user"), dict) else {}
    session = _build_session_dict(data, remember_me=remember_me)
    if not session or not sb_user:
        raise AuthError("Supabase Auth did not return a valid session.", status_code=502, code="supabase_invalid_session")
    user = sync_supabase_user_shadow(sb_user, db_path=db_path)
    log_execution(sb_auth_logger, "SUPABASE_LOGIN_SUCCESS", f"Supabase login succeeded for {user['user_id']}", user_id=user["user_id"])
    return user, session


def supabase_refresh_session(
    refresh_token: str,
    *,
    db_path: str = DATABASE_PATH,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg = _require_configured()
    if not refresh_token:
        raise AuthError("Refresh token is required.", status_code=401, code="missing_refresh_token")
    resp = _request(
        "POST",
        "/auth/v1/token",
        cfg=cfg,
        params={"grant_type": "refresh_token"},
        json_body={"refresh_token": refresh_token},
    )
    _raise_for_gotrue_error(resp, context="refresh")
    data = resp.json() if resp.content else {}
    sb_user = data.get("user") if isinstance(data.get("user"), dict) else {}
    session = _build_session_dict(data, remember_me=True)
    if not session or not sb_user:
        raise AuthError("Unable to refresh Supabase session.", status_code=401, code="refresh_failed")
    user = sync_supabase_user_shadow(sb_user, db_path=db_path)
    return user, session


def supabase_get_user_from_token(
    access_token: str,
    *,
    db_path: str = DATABASE_PATH,
) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    """Validate an access token directly with Supabase GoTrue ``GET /auth/v1/user``."""
    cfg = _require_configured()
    if not access_token:
        return None
    resp = _request("GET", "/auth/v1/user", cfg=cfg, bearer_token=access_token)
    if resp.status_code in (401, 403):
        return None
    if not resp.is_success:
        _raise_for_gotrue_error(resp, context="get_user")
    sb_user = resp.json() if resp.content else {}
    if not isinstance(sb_user, dict) or not sb_user.get("id"):
        return None
    user = sync_supabase_user_shadow(sb_user, db_path=db_path)
    return user, {"session_id": f"sb_{access_token[-12:]}", "auth_provider": "supabase", "access_token": access_token}


def supabase_logout(access_token: str) -> bool:
    if not access_token or not is_supabase_auth_configured():
        return False
    cfg = get_supabase_auth_config()
    try:
        resp = _request("POST", "/auth/v1/logout", cfg=cfg, bearer_token=access_token)
        return resp.is_success
    except AuthError:
        return False


def supabase_update_profile(
    access_token: str,
    user_id: str,
    *,
    full_name: str,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    cfg = _require_configured()
    clean_name = validate_full_name(full_name)
    resp = _request(
        "PUT",
        "/auth/v1/user",
        cfg=cfg,
        bearer_token=access_token,
        json_body={"data": {"full_name": clean_name}},
    )
    _raise_for_gotrue_error(resp, context="update_profile")
    sb_user = resp.json() if resp.content else {}
    return sync_supabase_user_shadow(sb_user, fallback_full_name=clean_name, db_path=db_path)


def supabase_change_password(
    access_token: str,
    *,
    email: str,
    current_password: str,
    new_password: str,
    confirm_password: str,
) -> dict[str, Any]:
    cfg = _require_configured()
    if new_password != confirm_password:
        raise AuthError("New password and confirmation do not match.", status_code=400, code="password_mismatch")
    validate_password_strength(new_password)

    # Re-verify current password against Supabase before changing it
    check_resp = _request(
        "POST",
        "/auth/v1/token",
        cfg=cfg,
        params={"grant_type": "password"},
        json_body={"email": email, "password": current_password},
    )
    if check_resp.status_code in (400, 401):
        raise AuthError("Current password is incorrect.", status_code=401, code="invalid_current_password")
    _raise_for_gotrue_error(check_resp, context="change_password_verify")

    resp = _request(
        "PUT",
        "/auth/v1/user",
        cfg=cfg,
        bearer_token=access_token,
        json_body={"password": new_password},
    )
    _raise_for_gotrue_error(resp, context="change_password")
    return {"success": True, "message": "Password updated successfully in Supabase Auth."}


def supabase_forgot_password(email: str) -> dict[str, Any]:
    cfg = _require_configured()
    clean_email = validate_email(email)
    resp = _request(
        "POST",
        "/auth/v1/recover",
        cfg=cfg,
        params={"redirect_to": f"{cfg['redirect_base_url']}/reset-password"},
        json_body={"email": clean_email},
    )
    _raise_for_gotrue_error(resp, context="recover")
    return {
        "success": True,
        "email_delivery_configured": True,
        "delivery_mode": "supabase_auth",
        "message": "If an account exists for that email, Supabase Auth has sent password recovery instructions.",
    }


def supabase_reset_password(
    *,
    token: str,
    new_password: str,
    confirm_password: str,
    email: str = "",
) -> dict[str, Any]:
    cfg = _require_configured()
    if new_password != confirm_password:
        raise AuthError("New password and confirmation do not match.", status_code=400, code="password_mismatch")
    validate_password_strength(new_password)
    tok = (token or "").strip()
    if not tok:
        raise AuthError("Recovery token is required.", status_code=400, code="missing_token")

    # If caller pasted a JWT access_token from the Supabase recovery link fragment, use it directly.
    # Otherwise exchange a token_hash via /auth/v1/verify.
    access_token = tok
    if tok.count(".") != 2:
        body: dict[str, Any] = {"type": "recovery", "token_hash": tok}
        if email.strip():
            body = {"type": "recovery", "token": tok, "email": email.strip().lower()}
        v_resp = _request("POST", "/auth/v1/verify", cfg=cfg, json_body=body)
        _raise_for_gotrue_error(v_resp, context="verify_recovery")
        v_data = v_resp.json() if v_resp.content else {}
        access_token = str(v_data.get("access_token") or "").strip()
        if not access_token:
            raise AuthError("Recovery token did not yield a valid session.", status_code=400, code="invalid_recovery_token")

    resp = _request("PUT", "/auth/v1/user", cfg=cfg, bearer_token=access_token, json_body={"password": new_password})
    _raise_for_gotrue_error(resp, context="reset_password")
    return {"success": True, "message": "Password has been reset via Supabase Auth. Please log in with your new password."}


def supabase_verify_email(*, token: str, email: str = "") -> dict[str, Any]:
    cfg = _require_configured()
    tok = (token or "").strip()
    if not tok:
        raise AuthError("Verification token is required.", status_code=400, code="missing_token")
    body: dict[str, Any] = {"type": "signup", "token_hash": tok}
    if email.strip():
        body = {"type": "signup", "token": tok, "email": email.strip().lower()}
    resp = _request("POST", "/auth/v1/verify", cfg=cfg, json_body=body)
    _raise_for_gotrue_error(resp, context="verify_email")
    return {"verified": True, "message": "Email address verified successfully via Supabase Auth."}


def supabase_resend_verification(email: str) -> dict[str, Any]:
    cfg = _require_configured()
    clean_email = validate_email(email)
    resp = _request(
        "POST",
        "/auth/v1/resend",
        cfg=cfg,
        json_body={"type": "signup", "email": clean_email},
    )
    _raise_for_gotrue_error(resp, context="resend_verification")
    return {
        "sent": True,
        "delivery_mode": "supabase_auth",
        "message": "Verification email resent via Supabase Auth.",
    }
