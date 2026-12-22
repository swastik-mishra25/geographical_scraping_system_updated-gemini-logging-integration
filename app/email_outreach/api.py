"""FastAPI router for AI-Powered Personalized Email Outreach (/api/email/*)."""
from __future__ import annotations

import hmac
import html
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from .email_campaign import (
    approve_or_reject_campaign_emails,
    approve_or_reject_message,
    create_outreach_campaign,
    edit_email_message_content,
    generate_emails_for_campaign,
    regenerate_single_email,
)
from .email_service import EmailOutreachService, get_email_service
from .email_suppression import add_suppression, list_suppressions, process_unsubscribe_token, remove_suppression
from .email_tracking import export_campaign_results_csv, get_campaign_analytics, list_email_events
from .email_validation import query_leads_for_outreach
from .followups import (
    cancel_followup,
    list_followups,
    mark_reply_detected,
    prepare_followup_draft,
    schedule_followups_for_campaign,
)
from .models import (
    AutomationRuleCreate,
    EmailCampaignApprovalRequest,
    EmailCampaignCreate,
    EmailCampaignSendRequest,
    EmailGenerateRequest,
    EmailMessageApprovalRequest,
    EmailMessageUpdate,
    FollowupReplyDetectedRequest,
    FollowupScheduleRequest,
    SenderProfileCreate,
    SenderProfileUpdate,
    SuppressionCreateRequest,
    TestConnectionRequest,
)
from .persistence import (
    delete_sender_profile,
    get_email_campaign,
    get_email_message,
    get_sender_profile,
    list_automation_rules,
    list_campaign_messages,
    list_email_campaigns,
    list_sender_profiles,
    save_automation_rule,
    save_sender_profile,
)

_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _extract_token(request: Request) -> str:
    header_key = (request.headers.get("X-Outreach-API-Key") or "").strip()
    if header_key:
        return header_key
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _client_is_loopback(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    return host.lower() in _LOOPBACK_HOSTS


def build_email_router(
    service: Optional[EmailOutreachService] = None,
    *,
    require_user_auth: bool = False,
) -> APIRouter:
    """Build dedicated FastAPI APIRouter mounted at /api/email."""
    router = APIRouter()

    def _svc() -> EmailOutreachService:
        return service or get_email_service()

    def _quota_db() -> str:
        import os
        return (os.getenv("DATABASE_PATH") or _svc().db_path) if require_user_auth else _svc().db_path

    def _resolve_caller(request: Request, strict_send: bool = False) -> dict[str, Any]:
        """Authenticate caller via user session OR X-Outreach-API-Key (never trusts tenant_id as auth)."""
        cfg = _svc().get_settings()
        token = _extract_token(request)

        # 1. Machine API key check (always honored when EMAIL_OUTREACH_API_KEY is configured)
        if cfg.outreach_api_key and token and hmac.compare_digest(token, cfg.outreach_api_key):
            return {"mode": "api_key", "user_id": "default", "tenant_id": "", "role": "admin"}

        # 2. SaaS user session check (Bearer session token or HttpOnly cookie)
        try:
            import os
            from app.auth_api import _check_csrf_origin, extract_session_token
            from app.services.auth import get_session_and_user

            sess_tok, src = extract_session_token(request)
            if sess_tok:
                auth_db = (os.getenv("DATABASE_PATH") or _svc().db_path) if require_user_auth else _svc().db_path
                resolved = get_session_and_user(sess_tok, db_path=auth_db)
                if resolved:
                    if src == "cookie":
                        _check_csrf_origin(request)
                    user, _meta = resolved
                    return {
                        "mode": "user",
                        "user_id": user["user_id"],
                        "tenant_id": user["user_id"],
                        "role": user.get("role", "user"),
                    }
        except HTTPException:
            raise
        except Exception:
            pass

        # 3. When mounted on main SaaS app, enforce authentication unconditionally
        if require_user_auth:
            raise HTTPException(
                status_code=401,
                detail="Authentication required. Please log in or provide a valid X-Outreach-API-Key.",
            )

        # 4. Standalone router legacy fallback (for isolated tests)
        if cfg.outreach_api_key:
            raise HTTPException(
                status_code=401,
                detail="Unauthorized: provide a valid X-Outreach-API-Key or Bearer token.",
            )

        if strict_send:
            if cfg.allow_local_unauth and _client_is_loopback(request):
                return {"mode": "local_dev", "user_id": "default", "tenant_id": "", "role": "admin"}
            raise HTTPException(
                status_code=401,
                detail=(
                    "Email sending endpoints are protected. Configure EMAIL_OUTREACH_API_KEY in .env "
                    "and pass X-Outreach-API-Key (or set EMAIL_OUTREACH_ALLOW_LOCAL_UNAUTH=true for loopback-only dev)."
                ),
            )

        if not _client_is_loopback(request) and not cfg.allow_local_unauth:
            raise HTTPException(
                status_code=403,
                detail="Remote access requires EMAIL_OUTREACH_API_KEY to be configured.",
            )
        return {"mode": "local_dev", "user_id": "default", "tenant_id": "", "role": "admin"}

    def _auth_admin(request: Request) -> dict[str, Any]:
        return _resolve_caller(request, strict_send=False)

    def _auth_send(request: Request) -> dict[str, Any]:
        return _resolve_caller(request, strict_send=True)

    def _caller_tenant(caller: dict[str, Any], requested: str = "") -> str:
        if caller.get("mode") == "user":
            return str(caller["tenant_id"])
        return (requested or "").strip()

    def _assert_campaign_owner(campaign_id: str, caller: dict[str, Any]) -> dict[str, Any]:
        camp = get_email_campaign(campaign_id, db_path=_svc().db_path)
        if not camp:
            raise HTTPException(status_code=404, detail=f"Email campaign '{campaign_id}' not found.")
        if caller.get("mode") == "user" and (camp.get("tenant_id") or "default") != caller["tenant_id"]:
            raise HTTPException(status_code=404, detail=f"Email campaign '{campaign_id}' not found.")
        return camp

    def _assert_message_owner(email_id: str, caller: dict[str, Any]) -> dict[str, Any]:
        msg = get_email_message(email_id, db_path=_svc().db_path)
        if not msg:
            raise HTTPException(status_code=404, detail=f"Email message '{email_id}' not found.")
        if caller.get("mode") == "user":
            _assert_campaign_owner(msg["campaign_id"], caller)
        return msg

    # ------------------------------------------------------------------
    # Configuration & Provider Connection Diagnostics
    # ------------------------------------------------------------------

    @router.get("/config")
    def get_email_config(tenant_id: str = "default", caller: dict[str, Any] = Depends(_auth_admin)):
        svc = _svc()
        cfg = svc.get_settings()
        prov = svc.get_provider()
        eff_tenant = _caller_tenant(caller, tenant_id) or "default"
        summary = cfg.public_summary()
        summary["provider"] = prov.provider_name
        summary["configured"] = prov.is_configured()
        summary["sending_enabled"] = prov.is_configured()
        summary["worker"] = svc.worker.get_status()
        summary["sender_profiles_count"] = len(list_sender_profiles(tenant_id=eff_tenant, db_path=svc.db_path))
        return summary

    @router.post("/test-connection", dependencies=[Depends(_auth_send)])
    def test_provider_connection(payload: Optional[TestConnectionRequest] = None):
        svc = _svc()
        prov = svc.get_provider()
        timeout = payload.timeout_seconds if payload else None
        res = prov.test_connection(timeout_seconds=timeout)
        return {
            "connected": res.connected,
            "configured": res.configured,
            "provider": res.provider,
            "message": res.message,
            "error": res.error,
        }

    # ------------------------------------------------------------------
    # Sender Business Profiles
    # ------------------------------------------------------------------

    @router.get("/sender-profiles")
    def get_sender_profiles(tenant_id: str = "", caller: dict[str, Any] = Depends(_auth_admin)):
        return list_sender_profiles(tenant_id=_caller_tenant(caller, tenant_id), db_path=_svc().db_path)

    @router.post("/sender-profiles")
    def create_or_update_sender_profile(payload: SenderProfileCreate, caller: dict[str, Any] = Depends(_auth_admin)):
        data = payload.model_dump()
        if caller.get("mode") == "user":
            data["tenant_id"] = caller["tenant_id"]
            if data.get("profile_id"):
                existing = get_sender_profile(data["profile_id"], db_path=_svc().db_path)
                if existing and (existing.get("tenant_id") or "default") != caller["tenant_id"]:
                    raise HTTPException(status_code=404, detail="Sender profile not found.")
        return save_sender_profile(data, db_path=_svc().db_path)

    @router.put("/sender-profiles/{profile_id}")
    def update_sender_profile_route(profile_id: str, payload: SenderProfileUpdate, caller: dict[str, Any] = Depends(_auth_admin)):
        db = _svc().db_path
        existing = get_sender_profile(profile_id, db_path=db)
        if not existing:
            raise HTTPException(status_code=404, detail=f"Sender profile '{profile_id}' not found.")
        if caller.get("mode") == "user" and (existing.get("tenant_id") or "default") != caller["tenant_id"]:
            raise HTTPException(status_code=404, detail=f"Sender profile '{profile_id}' not found.")
        merged = {**existing, **{k: v for k, v in payload.model_dump().items() if v is not None}, "profile_id": profile_id}
        if caller.get("mode") == "user":
            merged["tenant_id"] = caller["tenant_id"]
        return save_sender_profile(merged, db_path=db)

    @router.delete("/sender-profiles/{profile_id}")
    def remove_sender_profile(profile_id: str, caller: dict[str, Any] = Depends(_auth_admin)):
        existing = get_sender_profile(profile_id, db_path=_svc().db_path)
        if not existing:
            raise HTTPException(status_code=404, detail=f"Sender profile '{profile_id}' not found.")
        if caller.get("mode") == "user" and (existing.get("tenant_id") or "default") != caller["tenant_id"]:
            raise HTTPException(status_code=404, detail=f"Sender profile '{profile_id}' not found.")
        delete_sender_profile(profile_id, db_path=_svc().db_path)
        return {"deleted": True, "profile_id": profile_id}

    # ------------------------------------------------------------------
    # Lead Selection & Eligibility Assessment
    # ------------------------------------------------------------------

    @router.get("/leads/eligible")
    def get_eligible_leads(
        source_scrape_campaign_id: str = "",
        city: str = "",
        industry: str = "",
        company_size: str = "",
        min_lead_quality_score: int = Query(default=0, ge=0, le=100),
        min_cde_score: float = Query(default=0.0, ge=0.0, le=100.0),
        cde_tier: str = "",
        priority_band: str = "",
        min_unified_priority: float = Query(default=0.0, ge=0.0, le=100.0),
        require_cde: bool = False,
        require_email_evidence: bool = True,
        require_verified_lead: bool = True,
        include_ineligible: bool = True,
        tenant_id: str = "",
        limit: int = Query(default=100, ge=1, le=2000),
        caller: dict[str, Any] = Depends(_auth_admin),
    ):
        svc = _svc()
        cfg = svc.get_settings()
        filters = {
            "source_scrape_campaign_id": source_scrape_campaign_id,
            "city": city,
            "industry": industry,
            "company_size": company_size,
            "min_lead_quality_score": min_lead_quality_score,
            "min_cde_score": min_cde_score,
            "allowed_cde_tiers": [t.strip() for t in cde_tier.split(",") if t.strip()],
            "allowed_priority_bands": [b.strip() for b in priority_band.split(",") if b.strip()],
            "min_unified_priority": min_unified_priority,
            "require_cde": require_cde,
            "require_email_evidence": require_email_evidence,
            "require_verified_lead": require_verified_lead,
            "exclude_not_qualified": True,
            "tenant_id": _caller_tenant(caller, tenant_id),
            "limit": limit,
        }
        return query_leads_for_outreach(
            filters=filters,
            cooldown_days=cfg.cooldown_days,
            include_ineligible=include_ineligible,
            db_path=svc.db_path,
        )

    # ------------------------------------------------------------------
    # Email Campaigns & Generation
    # ------------------------------------------------------------------

    @router.post("/campaigns")
    def create_campaign_route(payload: EmailCampaignCreate, caller: dict[str, Any] = Depends(_auth_admin)):
        svc = _svc()
        data = payload.model_dump()
        if caller.get("mode") == "user":
            from app.saas_api import quota_error_to_http
            from app.services.usage import QuotaError, check_feature_access
            try:
                check_feature_access(caller["user_id"], "email_outreach_enabled", db_path=_quota_db())
            except QuotaError as exc:
                raise quota_error_to_http(exc) from exc
            data["tenant_id"] = caller["tenant_id"]
        try:
            return create_outreach_campaign(
                data,
                settings=svc.get_settings(),
                db_path=svc.db_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.get("/campaigns")
    def list_campaigns_route(tenant_id: str = "", limit: int = Query(default=100, ge=1, le=500), caller: dict[str, Any] = Depends(_auth_admin)):
        return list_email_campaigns(tenant_id=_caller_tenant(caller, tenant_id), limit=limit, db_path=_svc().db_path)

    @router.get("/campaigns/{campaign_id}")
    def get_campaign_route(campaign_id: str, caller: dict[str, Any] = Depends(_auth_admin)):
        db = _svc().db_path
        camp = _assert_campaign_owner(campaign_id, caller)
        return {
            "campaign": camp,
            "analytics": get_campaign_analytics(campaign_id, db_path=db),
        }

    @router.post("/campaigns/{campaign_id}/generate")
    def generate_campaign_emails_route(campaign_id: str, payload: Optional[EmailGenerateRequest] = None, caller: dict[str, Any] = Depends(_auth_admin)):
        camp = _assert_campaign_owner(campaign_id, caller)
        svc = _svc()
        req = payload or EmailGenerateRequest()
        reservation = None
        if caller.get("mode") == "user":
            from app.saas_api import quota_error_to_http
            from app.services.usage import QuotaError, reserve_job_quota, settle_job_quota
            est_count = int(req.max_recipients or camp.get("max_recipients") or len(req.company_ids or []) or 10)
            qdb = _quota_db()
            try:
                reservation = reserve_job_quota(
                    caller["user_id"],
                    job_type="email_generate",
                    requested_limit=max(1, est_count),
                    ai_requests_estimate=1 if (req.use_llm is not False) else 0,
                    db_path=qdb,
                )
            except QuotaError as exc:
                raise quota_error_to_http(exc) from exc
        try:
            out = generate_emails_for_campaign(
                campaign_id,
                company_ids=req.company_ids or None,
                regenerate=req.regenerate,
                use_llm=req.use_llm,
                max_recipients=req.max_recipients,
                settings=svc.get_settings(),
                db_path=svc.db_path,
            )
            if reservation is not None:
                generated_cnt = int(out.get("generated_count", 0) or 0)
                settle_job_quota(
                    reservation,
                    actual_results=generated_cnt,
                    actual_credits=generated_cnt,
                    status="completed",
                    db_path=_quota_db(),
                )
            return out
        except ValueError as exc:
            if reservation is not None:
                settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message=str(exc), db_path=_quota_db())
            code = 404 if "not found" in str(exc).lower() else 422
            raise HTTPException(status_code=code, detail=str(exc)) from exc
        except Exception as exc:
            if reservation is not None:
                settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message=str(exc), db_path=_quota_db())
            raise

    @router.get("/campaigns/{campaign_id}/messages")
    def list_campaign_messages_route(
        campaign_id: str,
        email_status: str = "",
        approval_status: str = "",
        limit: int = Query(default=500, ge=1, le=2000),
        caller: dict[str, Any] = Depends(_auth_admin),
    ):
        _assert_campaign_owner(campaign_id, caller)
        db = _svc().db_path
        return list_campaign_messages(
            campaign_id,
            email_status=email_status,
            approval_status=approval_status,
            limit=limit,
            db_path=db,
        )

    @router.get("/messages/{email_id}")
    def get_message_route(email_id: str, caller: dict[str, Any] = Depends(_auth_admin)):
        return _assert_message_owner(email_id, caller)

    @router.put("/messages/{email_id}")
    def edit_message_route(email_id: str, payload: EmailMessageUpdate, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_message_owner(email_id, caller)
        try:
            return edit_email_message_content(
                email_id,
                subject=payload.subject,
                body_text=payload.body_text,
                db_path=_svc().db_path,
            )
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/messages/{email_id}/regenerate")
    def regenerate_message_route(email_id: str, use_llm: Optional[bool] = None, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_message_owner(email_id, caller)
        svc = _svc()
        try:
            return regenerate_single_email(
                email_id,
                use_llm=use_llm,
                settings=svc.get_settings(),
                db_path=svc.db_path,
            )
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/messages/{email_id}/approve")
    def approve_message_route(email_id: str, payload: Optional[EmailMessageApprovalRequest] = None, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_message_owner(email_id, caller)
        req = payload or EmailMessageApprovalRequest()
        try:
            return approve_or_reject_message(
                email_id,
                action=req.action,
                reason=req.reason,
                db_path=_svc().db_path,
            )
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/campaigns/{campaign_id}/approve")
    def approve_campaign_route(campaign_id: str, payload: Optional[EmailCampaignApprovalRequest] = None, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_campaign_owner(campaign_id, caller)
        req = payload or EmailCampaignApprovalRequest()
        try:
            return approve_or_reject_campaign_emails(
                campaign_id,
                action=req.action,
                email_ids=req.email_ids or None,
                reason=req.reason,
                db_path=_svc().db_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Sending, Queue Control & Campaign Lifecycle (Protected)
    # ------------------------------------------------------------------

    @router.post("/campaigns/{campaign_id}/send")
    def send_campaign_route(campaign_id: str, payload: Optional[EmailCampaignSendRequest] = None, caller: dict[str, Any] = Depends(_auth_send)):
        _assert_campaign_owner(campaign_id, caller)
        svc = _svc()
        if caller.get("mode") == "user":
            from app.saas_api import quota_error_to_http
            from app.services.usage import QuotaError, check_feature_access
            try:
                check_feature_access(caller["user_id"], "email_outreach_enabled", db_path=_quota_db())
            except QuotaError as exc:
                raise quota_error_to_http(exc) from exc
        req = payload or EmailCampaignSendRequest()
        try:
            return svc.start_campaign_sending(
                campaign_id,
                email_ids=req.email_ids or None,
                process_async=req.process_async,
            )
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/campaigns/{campaign_id}/pause")
    def pause_campaign_route(campaign_id: str, caller: dict[str, Any] = Depends(_auth_send)):
        _assert_campaign_owner(campaign_id, caller)
        try:
            return _svc().pause_campaign(campaign_id)
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/campaigns/{campaign_id}/resume")
    def resume_campaign_route(campaign_id: str, caller: dict[str, Any] = Depends(_auth_send)):
        _assert_campaign_owner(campaign_id, caller)
        try:
            return _svc().resume_campaign(campaign_id)
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/campaigns/{campaign_id}/cancel")
    def cancel_campaign_route(campaign_id: str, caller: dict[str, Any] = Depends(_auth_send)):
        _assert_campaign_owner(campaign_id, caller)
        try:
            return _svc().cancel_campaign(campaign_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/worker/status", dependencies=[Depends(_auth_admin)])
    def get_worker_status_route():
        return _svc().worker.get_status()

    @router.post("/worker/process")
    def process_queue_once_route(max_messages: int = Query(default=25, ge=1, le=200), caller: dict[str, Any] = Depends(_auth_send)):
        if caller.get("mode") == "user" and caller.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Administrator role required to manually trigger the global email worker.")
        svc = _svc()
        prov = svc.get_provider()
        if not prov.is_configured():
            raise HTTPException(status_code=400, detail="Email provider is not configured.")
        results = svc.worker.process_pending_once(max_messages=max_messages, provider=prov)
        return {"processed_count": len(results), "results": results}

    # ------------------------------------------------------------------
    # Analytics, Logs & CSV Export
    # ------------------------------------------------------------------

    @router.get("/campaigns/{campaign_id}/analytics")
    def campaign_analytics_route(campaign_id: str, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_campaign_owner(campaign_id, caller)
        analytics = get_campaign_analytics(campaign_id, db_path=_svc().db_path)
        if not analytics:
            raise HTTPException(status_code=404, detail=f"Email campaign '{campaign_id}' not found.")
        return analytics

    @router.get("/campaigns/{campaign_id}/export")
    def export_campaign_csv_route(campaign_id: str, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_campaign_owner(campaign_id, caller)
        db = _svc().db_path
        csv_text = export_campaign_results_csv(campaign_id, db_path=db)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="email_campaign_{campaign_id}.csv"'},
        )

    @router.get("/logs")
    def get_email_logs_route(
        campaign_id: str = "",
        email_id: str = "",
        event_type: str = "",
        limit: int = Query(default=100, ge=1, le=1000),
        caller: dict[str, Any] = Depends(_auth_admin),
    ):
        if caller.get("mode") == "user":
            if campaign_id:
                _assert_campaign_owner(campaign_id, caller)
            elif email_id:
                _assert_message_owner(email_id, caller)
            else:
                my_camps = {c["campaign_id"] for c in list_email_campaigns(tenant_id=caller["tenant_id"], limit=500, db_path=_svc().db_path)}
                all_ev = list_email_events(event_type=event_type, limit=limit, db_path=_svc().db_path)
                return [e for e in all_ev if e.get("campaign_id") in my_camps]
        return list_email_events(
            campaign_id=campaign_id,
            email_id=email_id,
            event_type=event_type,
            limit=limit,
            db_path=_svc().db_path,
        )

    # ------------------------------------------------------------------
    # Suppressions & Public Recipient Unsubscribe (Opt-Out)
    # ------------------------------------------------------------------

    @router.get("/suppressions", dependencies=[Depends(_auth_admin)])
    def list_suppressions_route(limit: int = Query(default=200, ge=1, le=2000)):
        return list_suppressions(limit=limit, db_path=_svc().db_path)

    @router.post("/suppressions", dependencies=[Depends(_auth_admin)])
    def add_suppression_route(payload: SuppressionCreateRequest):
        try:
            return add_suppression(
                email_address=payload.email_address,
                reason=payload.reason,
                source=payload.source,
                company_id=payload.company_id,
                campaign_id=payload.campaign_id,
                notes=payload.notes,
                db_path=_svc().db_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.delete("/suppressions/{email_address}")
    def remove_suppression_route(email_address: str, caller: dict[str, Any] = Depends(_auth_admin)):
        if caller.get("mode") == "user" and caller.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Administrator role required to remove global opt-out suppressions.")
        removed = remove_suppression(email_address, db_path=_svc().db_path)
        if not removed:
            raise HTTPException(status_code=404, detail=f"Email '{email_address}' not found in suppression list.")
        return {"deleted": True, "email_address": email_address.lower()}

    @router.get("/unsubscribe/{token}")
    def unsubscribe_get_route(token: str, request: Request, format: str = ""):
        res = process_unsubscribe_token(token, source="unsubscribe_link_get", db_path=_svc().db_path)
        if not res:
            raise HTTPException(status_code=404, detail="Invalid or unknown unsubscribe token.")
        accept = (request.headers.get("accept") or "").lower()
        if format == "json" or ("application/json" in accept and "text/html" not in accept):
            return JSONResponse(res)
        safe_email = html.escape(res["email_address"])
        safe_co = html.escape(res.get("company_name") or "")
        body = (
            "<!doctype html><html><head><meta charset='utf-8'/><title>Unsubscribed</title></head>"
            "<body style='font-family:sans-serif;max-width:520px;margin:60px auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
            "<h2 style='margin-top:0;color:#0f172a;'>You have been unsubscribed</h2>"
            f"<p style='color:#334155;'><strong>{safe_email}</strong>"
            + (f" ({safe_co})" if safe_co else "")
            + " has been permanently added to our suppression list and will not receive further outreach or follow-up emails.</p>"
            "</body></html>"
        )
        return HTMLResponse(content=body, status_code=200)

    @router.post("/unsubscribe/{token}")
    def unsubscribe_post_route(token: str):
        res = process_unsubscribe_token(token, source="one_click_post", db_path=_svc().db_path)
        if not res:
            raise HTTPException(status_code=404, detail="Invalid or unknown unsubscribe token.")
        return res

    # ------------------------------------------------------------------
    # Follow-up Management & Post-Scrape Automation Rules
    # ------------------------------------------------------------------

    @router.get("/followups")
    def list_followups_route(campaign_id: str = "", status: str = "", limit: int = Query(default=200, ge=1, le=1000), caller: dict[str, Any] = Depends(_auth_admin)):
        if caller.get("mode") == "user":
            if campaign_id:
                _assert_campaign_owner(campaign_id, caller)
            else:
                my_camps = {c["campaign_id"] for c in list_email_campaigns(tenant_id=caller["tenant_id"], limit=500, db_path=_svc().db_path)}
                rows = list_followups(status=status, limit=limit, db_path=_svc().db_path)
                return [r for r in rows if r.get("campaign_id") in my_camps]
        return list_followups(campaign_id=campaign_id, status=status, limit=limit, db_path=_svc().db_path)

    @router.post("/campaigns/{campaign_id}/followups/schedule")
    def schedule_followups_route(campaign_id: str, payload: Optional[FollowupScheduleRequest] = None, caller: dict[str, Any] = Depends(_auth_admin)):
        _assert_campaign_owner(campaign_id, caller)
        req = payload or FollowupScheduleRequest()
        try:
            return schedule_followups_for_campaign(
                campaign_id,
                email_ids=req.email_ids or None,
                delay_days=req.delay_days,
                step_number=req.step_number,
                template_name=req.template_name,
                db_path=_svc().db_path,
            )
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/followups/{followup_id}/prepare")
    def prepare_followup_draft_route(followup_id: str, caller: dict[str, Any] = Depends(_auth_admin)):
        if caller.get("mode") == "user":
            all_f = list_followups(limit=1000, db_path=_svc().db_path)
            target = next((f for f in all_f if f.get("followup_id") == followup_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Follow-up not found.")
            _assert_campaign_owner(target["campaign_id"], caller)
        try:
            return prepare_followup_draft(followup_id, db_path=_svc().db_path)
        except ValueError as exc:
            code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @router.post("/followups/{followup_id}/reply-detected")
    def followup_reply_detected_route(followup_id: str, payload: Optional[FollowupReplyDetectedRequest] = None, caller: dict[str, Any] = Depends(_auth_admin)):
        if caller.get("mode") == "user":
            all_f = list_followups(limit=1000, db_path=_svc().db_path)
            target = next((f for f in all_f if f.get("followup_id") == followup_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Follow-up not found.")
            _assert_campaign_owner(target["campaign_id"], caller)
        req = payload or FollowupReplyDetectedRequest()
        try:
            return mark_reply_detected(
                followup_id=followup_id,
                detection_source=req.detection_source,
                notes=req.notes,
                db_path=_svc().db_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/followups/{followup_id}/cancel")
    def cancel_followup_route(followup_id: str, reason: str = "Cancelled by operator", caller: dict[str, Any] = Depends(_auth_admin)):
        if caller.get("mode") == "user":
            all_f = list_followups(limit=1000, db_path=_svc().db_path)
            target = next((f for f in all_f if f.get("followup_id") == followup_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Follow-up not found.")
            _assert_campaign_owner(target["campaign_id"], caller)
        try:
            return cancel_followup(followup_id, reason=reason, db_path=_svc().db_path)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/automations")
    def list_automations_route(tenant_id: str = "", caller: dict[str, Any] = Depends(_auth_admin)):
        return list_automation_rules(tenant_id=_caller_tenant(caller, tenant_id), db_path=_svc().db_path)

    @router.post("/automations")
    def save_automation_route(payload: AutomationRuleCreate, caller: dict[str, Any] = Depends(_auth_admin)):
        db = _svc().db_path
        prof = get_sender_profile(payload.sender_profile_id, db_path=db)
        if not prof:
            raise HTTPException(status_code=404, detail=f"Sender profile '{payload.sender_profile_id}' not found.")
        if caller.get("mode") == "user" and (prof.get("tenant_id") or "default") != caller["tenant_id"]:
            raise HTTPException(status_code=404, detail=f"Sender profile '{payload.sender_profile_id}' not found.")
        data = payload.model_dump()
        if caller.get("mode") == "user":
            data["tenant_id"] = caller["tenant_id"]
        return save_automation_rule(data, db_path=db)

    return router
