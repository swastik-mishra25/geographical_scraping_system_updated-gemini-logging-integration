"""FastAPI authentication dependencies and /api/auth/* router."""
from __future__ import annotations

import hmac
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from app.config import DATABASE_PATH
from app.logging_config import tenant_id_var, user_id_var
from app.services.auth import (
    SESSION_COOKIE_NAME,
    AuthError,
    AuthRateLimitError,
    authenticate_user,
    change_user_password,
    confirm_password_reset,
    get_auth_config,
    get_session_and_user,
    get_user_scraping_history,
    is_auth_email_configured,
    register_user,
    request_password_reset,
    resend_verification_email,
    revoke_session,
    update_user_profile,
    verify_email_token,
)
from app.services.supabase_auth import (
    REFRESH_COOKIE_NAME,
    get_auth_provider,
    is_supabase_auth_configured,
    supabase_change_password,
    supabase_forgot_password,
    supabase_get_user_from_token,
    supabase_login,
    supabase_logout,
    supabase_refresh_session,
    supabase_resend_verification,
    supabase_reset_password,
    supabase_signup,
    supabase_update_profile,
    supabase_verify_email,
)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


# =========================================================================
# Request / Response Models
# =========================================================================

class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)
    confirm_password: str = Field(..., min_length=1, max_length=128)
    terms_accepted: bool = Field(default=False)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=1, max_length=128)
    confirm_password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)
    new_password: str = Field(..., min_length=1, max_length=128)
    confirm_password: str = Field(..., min_length=1, max_length=128)
    email: str = Field(default="", max_length=254)


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)
    email: str = Field(default="", max_length=254)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(default="", max_length=2048)


# =========================================================================
# Token / Cookie / CSRF Helpers
# =========================================================================

def _client_ip(request: Request) -> str:
    # Only trust direct client host by default (avoid spoofable X-Forwarded-For unless proxy configured)
    return (request.client.host if request.client else "") or "unknown"


def extract_session_token(request: Request) -> tuple[str, str]:
    """Return ``(token, source)`` checking Bearer header first, then HttpOnly cookie."""
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        tok = auth_header[7:].strip()
        if tok:
            return tok, "bearer"
    cookie_tok = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip()
    if cookie_tok:
        return cookie_tok, "cookie"
    return "", "none"


def _check_csrf_origin(request: Request) -> None:
    """Block cross-origin state-changing cookie requests when Origin/Referer header is present."""
    if request.method.upper() in _SAFE_METHODS:
        return
    origin = (request.headers.get("Origin") or "").strip()
    if not origin:
        referer = (request.headers.get("Referer") or "").strip()
        if not referer:
            return
        origin = referer
    try:
        origin_host = (urlsplit(origin).netloc or "").lower()
        req_host = (request.headers.get("Host") or "").lower()
        if origin_host and req_host and origin_host != req_host:
            # Allow testserver / loopback dev mismatch if same port? No, keep strict host equality.
            raise HTTPException(status_code=403, detail="Cross-origin request blocked (CSRF protection).")
    except HTTPException:
        raise
    except Exception:
        return


def _set_session_cookie(response: Response, token: str, max_age_seconds: int) -> None:
    cfg = get_auth_config()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=max_age_seconds,
        httponly=True,
        samesite=cfg["cookie_samesite"] if cfg["cookie_samesite"] in {"lax", "strict", "none"} else "lax",
        secure=bool(cfg["cookie_secure"]),
        path="/",
    )


def _set_refresh_cookie(response: Response, refresh_token: str, max_age_seconds: int) -> None:
    if not refresh_token:
        return
    cfg = get_auth_config()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max(max_age_seconds, cfg["remember_ttl_days"] * 86400),
        httponly=True,
        samesite=cfg["cookie_samesite"] if cfg["cookie_samesite"] in {"lax", "strict", "none"} else "lax",
        secure=bool(cfg["cookie_secure"]),
        path="/api/auth",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/auth")


def _auth_error_to_http(exc: AuthError) -> HTTPException:
    headers = {"Retry-After": str(exc.retry_after)} if isinstance(exc, AuthRateLimitError) else None
    return HTTPException(status_code=exc.status_code, detail=exc.message, headers=headers)


def _db_path() -> str:
    import os
    return os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH


# =========================================================================
# FastAPI Dependencies
# =========================================================================

def _resolve_token_user(token: str) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    if get_auth_provider() == "supabase":
        return supabase_get_user_from_token(token, db_path=_db_path())
    return get_session_and_user(token, db_path=_db_path())


def get_optional_user(request: Request) -> Optional[dict[str, Any]]:
    token, _source = extract_session_token(request)
    if not token:
        return None
    try:
        resolved = _resolve_token_user(token)
    except AuthError:
        return None
    if not resolved:
        return None
    user, session_meta = resolved
    return {**user, "_session": session_meta}


def get_current_user(request: Request) -> dict[str, Any]:
    """Enforce authenticated session via Bearer token or HttpOnly session cookie."""
    token, source = extract_session_token(request)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please log in to access this resource.",
        )
    if source == "cookie":
        _check_csrf_origin(request)
    try:
        resolved = _resolve_token_user(token)
    except AuthError as exc:
        raise _auth_error_to_http(exc) from exc
    if not resolved:
        raise HTTPException(
            status_code=401,
            detail="Session is invalid or has expired. Please log in again.",
        )
    user, session_meta = resolved
    request.state.user = user
    request.state.session = session_meta
    uid = str(user.get("user_id") or "-")
    tid = str(user.get("tenant_id") or uid or "-")
    user_id_var.set(uid)
    tenant_id_var.set(tid)
    return {**user, "_session": session_meta}


def require_admin_or_api_key(request: Request) -> dict[str, Any]:
    """Allow authenticated admin users OR valid EMAIL_OUTREACH_API_KEY machine callers."""
    from app.email_outreach.config import get_email_settings

    cfg = get_email_settings()
    header_key = (request.headers.get("X-Outreach-API-Key") or "").strip()
    auth_header = (request.headers.get("Authorization") or "").strip()
    bearer_val = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""

    if cfg.outreach_api_key:
        candidate = header_key or bearer_val
        if candidate and hmac.compare_digest(candidate, cfg.outreach_api_key):
            return {"user_id": "system_api_key", "email": "admin@system.local", "role": "admin", "full_name": "Admin API Key"}

    user = get_current_user(request)
    if (user.get("role") or "user") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges required to access global server configuration or system logs.",
        )
    return user


# =========================================================================
# Profile Enrichment Hook (Stage 2 attaches subscription & usage summary)
# =========================================================================

_ACCOUNT_SUMMARY_BUILDER: Optional[Any] = None


def set_account_summary_builder(builder: Any) -> None:
    global _ACCOUNT_SUMMARY_BUILDER
    _ACCOUNT_SUMMARY_BUILDER = builder


def _build_me_payload(user: dict[str, Any]) -> dict[str, Any]:
    clean_user = {k: v for k, v in user.items() if not k.startswith("_")}
    payload: dict[str, Any] = {"user": clean_user}
    if callable(_ACCOUNT_SUMMARY_BUILDER):
        try:
            extra = _ACCOUNT_SUMMARY_BUILDER(clean_user["user_id"], _db_path())
            if isinstance(extra, dict):
                payload.update(extra)
        except Exception:
            pass
    return payload


# =========================================================================
# Router Factory
# =========================================================================

def build_auth_router() -> APIRouter:
    router = APIRouter()

    @router.get("/config")
    def auth_config():
        cfg = get_auth_config()
        provider = get_auth_provider()
        if provider == "supabase":
            sb_ready = is_supabase_auth_configured()
            return {
                "auth_provider": "supabase",
                "supabase_configured": sb_ready,
                "password_min_length": cfg["password_min_length"],
                "session_ttl_hours": cfg["session_ttl_hours"],
                "remember_ttl_days": cfg["remember_ttl_days"],
                "email_verification_required": cfg["require_email_verification"],
                "email_verification_configured": sb_ready,
                "password_reset_email_configured": sb_ready,
            }
        smtp_ready = is_auth_email_configured()
        return {
            "auth_provider": "local",
            "supabase_configured": is_supabase_auth_configured(),
            "password_min_length": cfg["password_min_length"],
            "session_ttl_hours": cfg["session_ttl_hours"],
            "remember_ttl_days": cfg["remember_ttl_days"],
            "email_verification_required": cfg["require_email_verification"],
            "email_verification_configured": smtp_ready,
            "password_reset_email_configured": smtp_ready,
        }

    @router.post("/signup", status_code=201)
    def signup(payload: SignupRequest, request: Request, response: Response):
        if get_auth_provider() == "supabase":
            try:
                result = supabase_signup(
                    full_name=payload.full_name,
                    email=payload.email,
                    password=payload.password,
                    confirm_password=payload.confirm_password,
                    terms_accepted=payload.terms_accepted,
                    db_path=_db_path(),
                )
            except AuthError as exc:
                raise _auth_error_to_http(exc) from exc
            user = result["user"]
            try:
                from app.services.product_features import record_policy_consent
                record_policy_consent(user["user_id"], db_path=_db_path())
            except Exception:
                pass
            session = result.get("session")
            if session:
                _set_session_cookie(response, session["access_token"], session["max_age_seconds"])
                _set_refresh_cookie(response, session.get("refresh_token", ""), session["max_age_seconds"])
            out: dict[str, Any] = {
                "message": "Account created successfully." if session else "Account created. Please check your email to confirm your account.",
                "auth_provider": "supabase",
                "email_verification": result["email_verification"],
                **_build_me_payload(user),
            }
            if session:
                out["access_token"] = session["access_token"]
                out["refresh_token"] = session.get("refresh_token", "")
                out["token_type"] = session["token_type"]
                out["expires_at"] = session["expires_at"]
            return out

        try:
            result = register_user(
                full_name=payload.full_name,
                email=payload.email,
                password=payload.password,
                confirm_password=payload.confirm_password,
                terms_accepted=payload.terms_accepted,
                ip_address=_client_ip(request),
                db_path=_db_path(),
            )
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

        user = result["user"]
        try:
            from app.services.product_features import record_policy_consent
            record_policy_consent(user["user_id"], db_path=_db_path())
        except Exception:
            pass
        session = None
        cfg = get_auth_config()
        if not cfg["require_email_verification"]:
            from app.services.auth import create_session
            session = create_session(
                user["user_id"],
                remember_me=False,
                ip_address=_client_ip(request),
                user_agent=request.headers.get("User-Agent", ""),
                db_path=_db_path(),
            )
            _set_session_cookie(response, session["access_token"], session["max_age_seconds"])

        out = {
            "message": "Account created successfully.",
            "auth_provider": "local",
            "email_verification": result["email_verification"],
            **_build_me_payload(user),
        }
        if session:
            out["access_token"] = session["access_token"]
            out["token_type"] = session["token_type"]
            out["expires_at"] = session["expires_at"]
            out["csrf_token"] = session["csrf_token"]
        return out

    @router.post("/login")
    def login(payload: LoginRequest, request: Request, response: Response):
        if get_auth_provider() == "supabase":
            try:
                user, session = supabase_login(
                    email=payload.email,
                    password=payload.password,
                    remember_me=payload.remember_me,
                    db_path=_db_path(),
                )
            except AuthError as exc:
                raise _auth_error_to_http(exc) from exc
            _set_session_cookie(response, session["access_token"], session["max_age_seconds"])
            _set_refresh_cookie(response, session.get("refresh_token", ""), session["max_age_seconds"])
            return {
                "message": "Logged in successfully.",
                "auth_provider": "supabase",
                "access_token": session["access_token"],
                "refresh_token": session.get("refresh_token", ""),
                "token_type": session["token_type"],
                "expires_at": session["expires_at"],
                "remember_me": session["remember_me"],
                **_build_me_payload(user),
            }

        try:
            user, session = authenticate_user(
                email=payload.email,
                password=payload.password,
                remember_me=payload.remember_me,
                ip_address=_client_ip(request),
                user_agent=request.headers.get("User-Agent", ""),
                db_path=_db_path(),
            )
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

        _set_session_cookie(response, session["access_token"], session["max_age_seconds"])
        return {
            "message": "Logged in successfully.",
            "auth_provider": "local",
            "access_token": session["access_token"],
            "token_type": session["token_type"],
            "expires_at": session["expires_at"],
            "remember_me": session["remember_me"],
            "csrf_token": session["csrf_token"],
            **_build_me_payload(user),
        }

    @router.post("/refresh")
    def refresh_session(payload: RefreshTokenRequest, request: Request, response: Response):
        if get_auth_provider() != "supabase":
            raise HTTPException(status_code=400, detail="Token refresh endpoint is only used when AUTH_PROVIDER=supabase.")
        rt = (payload.refresh_token or request.cookies.get(REFRESH_COOKIE_NAME) or "").strip()
        try:
            user, session = supabase_refresh_session(rt, db_path=_db_path())
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc
        _set_session_cookie(response, session["access_token"], session["max_age_seconds"])
        _set_refresh_cookie(response, session.get("refresh_token", ""), session["max_age_seconds"])
        return {
            "message": "Session refreshed.",
            "auth_provider": "supabase",
            "access_token": session["access_token"],
            "refresh_token": session.get("refresh_token", ""),
            "token_type": session["token_type"],
            "expires_at": session["expires_at"],
            **_build_me_payload(user),
        }

    @router.post("/logout")
    def logout(request: Request, response: Response):
        token, _source = extract_session_token(request)
        if get_auth_provider() == "supabase":
            revoked = supabase_logout(token) if token else False
        else:
            revoked = revoke_session(token, db_path=_db_path()) if token else False
        _clear_session_cookie(response)
        return {"success": True, "session_revoked": revoked, "message": "Logged out successfully."}

    @router.get("/me")
    def get_me(current_user: dict[str, Any] = Depends(get_current_user)):
        return _build_me_payload(current_user)

    @router.put("/me")
    def update_me(payload: ProfileUpdateRequest, current_user: dict[str, Any] = Depends(get_current_user)):
        try:
            if get_auth_provider() == "supabase":
                tok = (current_user.get("_session") or {}).get("access_token", "")
                updated = supabase_update_profile(tok, current_user["user_id"], full_name=payload.full_name, db_path=_db_path())
            else:
                updated = update_user_profile(current_user["user_id"], full_name=payload.full_name, db_path=_db_path())
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc
        return {"message": "Profile updated.", **_build_me_payload(updated)}

    @router.post("/change-password")
    def change_password_route(payload: ChangePasswordRequest, current_user: dict[str, Any] = Depends(get_current_user)):
        try:
            if get_auth_provider() == "supabase":
                tok = (current_user.get("_session") or {}).get("access_token", "")
                return supabase_change_password(
                    tok,
                    email=current_user["email"],
                    current_password=payload.current_password,
                    new_password=payload.new_password,
                    confirm_password=payload.confirm_password,
                )
            sess_id = (current_user.get("_session") or {}).get("session_id", "")
            return change_user_password(
                current_user["user_id"],
                current_password=payload.current_password,
                new_password=payload.new_password,
                confirm_password=payload.confirm_password,
                keep_session_id=sess_id,
                db_path=_db_path(),
            )
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

    @router.get("/history")
    def scraping_history(
        limit: int = Query(default=50, ge=1, le=500),
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        runs = get_user_scraping_history(current_user["user_id"], limit=limit, db_path=_db_path())
        return {"count": len(runs), "runs": runs}

    @router.post("/forgot-password")
    def forgot_password(payload: ForgotPasswordRequest, request: Request):
        try:
            if get_auth_provider() == "supabase":
                return supabase_forgot_password(payload.email)
            return request_password_reset(payload.email, ip_address=_client_ip(request), db_path=_db_path())
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

    @router.post("/reset-password")
    def reset_password(payload: ResetPasswordRequest):
        try:
            if get_auth_provider() == "supabase":
                return supabase_reset_password(
                    token=payload.token,
                    new_password=payload.new_password,
                    confirm_password=payload.confirm_password,
                    email=payload.email,
                )
            return confirm_password_reset(
                token=payload.token,
                new_password=payload.new_password,
                confirm_password=payload.confirm_password,
                db_path=_db_path(),
            )
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

    @router.post("/verify-email")
    def verify_email(payload: VerifyEmailRequest):
        try:
            if get_auth_provider() == "supabase":
                return supabase_verify_email(token=payload.token, email=payload.email)
            return verify_email_token(payload.token, db_path=_db_path())
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

    @router.post("/resend-verification")
    def resend_verification(current_user: dict[str, Any] = Depends(get_current_user)):
        try:
            if get_auth_provider() == "supabase":
                return supabase_resend_verification(current_user["email"])
            return resend_verification_email(current_user["user_id"], db_path=_db_path())
        except AuthError as exc:
            raise _auth_error_to_http(exc) from exc

    return router
