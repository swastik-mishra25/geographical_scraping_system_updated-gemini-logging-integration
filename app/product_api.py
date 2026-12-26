"""FastAPI Router for Product Enhancement Features (System 1 + Shared SaaS).

Does NOT create any payment gateway / Razorpay SDK integration.
Checkout summary returns verified server-side GST order totals only and never adds credits.
"""
from __future__ import annotations

import os
from typing import Any, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.auth_api import get_current_user, require_admin_or_api_key
from app.config import DATABASE_PATH
from app.services.product_features import (
    add_item_to_saved_list,
    build_checkout_summary,
    create_saved_list,
    create_user_api_key,
    delete_saved_list,
    flag_invalid_lead,
    get_credit_packages,
    get_saved_list_items,
    get_user_preferences,
    list_export_history,
    list_lead_disputes,
    list_notifications,
    list_saved_lists,
    list_user_api_keys,
    mark_notifications_read,
    preview_matching_leads,
    remove_item_from_saved_list,
    resolve_lead_dispute,
    revoke_user_api_key,
    save_user_preferences,
)
from app.services.supabase_auth import get_supabase_auth_config
from app.services.usage import get_usage_summary
from app.services.wallet import get_wallet_summary

router = APIRouter(tags=["Product Enhancements"])


def _db_path() -> str:
    return os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH


# =========================================================================
# Request Schemas
# =========================================================================

class PreferencesUpdateRequest(BaseModel):
    role_title: Optional[str] = Field(default=None, max_length=100)
    default_industry: Optional[str] = Field(default=None, max_length=100)
    default_city: Optional[str] = Field(default=None, max_length=100)
    default_state: Optional[str] = Field(default=None, max_length=100)
    default_country: Optional[str] = Field(default=None, max_length=80)
    onboarding_completed: Optional[bool] = None
    onboarding_skipped: Optional[bool] = None


class PreviewRequest(BaseModel):
    city: str = ""
    category: str = ""
    keywords: str = ""
    job_title: str = ""
    company_size: str = ""
    phone_required: bool = False
    limit: int = Field(default=25, ge=1, le=5000)


class SavedListCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=300)


class SavedListItemRequest(BaseModel):
    company_id: str = Field(..., min_length=1, max_length=120)
    notes: str = Field(default="", max_length=300)


class DisputeCreateRequest(BaseModel):
    field_type: str = Field(default="email", max_length=20)
    reason: str = Field(..., min_length=3, max_length=500)


class DisputeResolveRequest(BaseModel):
    decision: str = Field(..., description="approved_refund or rejected")
    refund_credits: int = Field(default=1, ge=0, le=100)
    resolution_note: str = Field(default="", max_length=300)


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)


class CheckoutSummaryRequest(BaseModel):
    package_id: str = Field(..., min_length=1, max_length=80)
    buyer_state: str = Field(default="", max_length=80)


class NotificationReadRequest(BaseModel):
    notification_id: Optional[str] = None


# =========================================================================
# Onboarding & Preferences + Google OAuth Integration Point
# =========================================================================

@router.get("/api/auth/preferences")
def api_get_preferences(current_user: dict[str, Any] = Depends(get_current_user)):
    return {"preferences": get_user_preferences(current_user["user_id"], db_path=_db_path())}


@router.put("/api/auth/preferences")
def api_update_preferences(
    req: PreferencesUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    prefs = save_user_preferences(
        current_user["user_id"],
        role_title=req.role_title,
        default_industry=req.default_industry,
        default_city=req.default_city,
        default_state=req.default_state,
        default_country=req.default_country,
        onboarding_completed=req.onboarding_completed,
        onboarding_skipped=req.onboarding_skipped,
        db_path=_db_path(),
    )
    return {"preferences": prefs, "message": "Preferences saved."}


@router.get("/api/auth/oauth/google")
def api_google_oauth_start():
    """Redirect to Supabase Google OAuth when explicitly enabled via AUTH_GOOGLE_OAUTH_ENABLED=true."""
    enabled = (os.getenv("AUTH_GOOGLE_OAUTH_ENABLED") or "").strip().lower() in {"1", "true", "yes"}
    sb = get_supabase_auth_config()
    if not enabled or not sb["configured"]:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "google_oauth_not_configured",
                "message": (
                    "Google OAuth is not enabled yet. Enable Google provider in Supabase Dashboard "
                    "and set AUTH_GOOGLE_OAUTH_ENABLED=true in .env."
                ),
            },
        )
    qs = urlencode({"provider": "google", "redirect_to": f"{sb['redirect_base_url']}/"})
    return RedirectResponse(url=f"{sb['url']}/auth/v1/authorize?{qs}", status_code=302)


# =========================================================================
# Pre-Run Masked Lead Preview & Credit Estimator
# =========================================================================

@router.post("/api/scrape/preview")
def api_scrape_preview(
    req: PreviewRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    usage = get_usage_summary(current_user["user_id"], db_path=_db_path())
    monthly_remaining = int((usage.get("monthly") or {}).get("credits_remaining") or 0)
    wallet = get_wallet_summary(current_user["user_id"], db_path=_db_path())
    available = monthly_remaining + int(wallet.get("balance_credits") or 0)
    return preview_matching_leads(
        user_id=current_user["user_id"],
        available_credits=available,
        city=req.city,
        category=req.category,
        keywords=req.keywords,
        job_title=req.job_title,
        company_size=req.company_size,
        phone_required=req.phone_required,
        limit=req.limit,
        credit_per_lead=1,
        db_path=_db_path(),
    )


# =========================================================================
# Saved Lists / Folders
# =========================================================================

@router.get("/api/lists")
def api_list_saved_lists(current_user: dict[str, Any] = Depends(get_current_user)):
    return {"lists": list_saved_lists(current_user["user_id"], db_path=_db_path())}


@router.post("/api/lists")
def api_create_saved_list(
    req: SavedListCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    try:
        item = create_saved_list(current_user["user_id"], req.name, req.description, db_path=_db_path())
        return {"list": item, "message": "Saved list created."}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/api/lists/{list_id}")
def api_delete_saved_list(list_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    ok = delete_saved_list(current_user["user_id"], list_id, db_path=_db_path())
    if not ok:
        raise HTTPException(status_code=404, detail="Saved list not found.")
    return {"deleted": True, "list_id": list_id}


@router.get("/api/lists/{list_id}/items")
def api_get_saved_list_items(list_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    try:
        items = get_saved_list_items(current_user["user_id"], list_id, db_path=_db_path())
        return {"list_id": list_id, "items": items}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/lists/{list_id}/items")
def api_add_saved_list_item(
    list_id: str,
    req: SavedListItemRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    try:
        item = add_item_to_saved_list(current_user["user_id"], list_id, req.company_id, req.notes, db_path=_db_path())
        return {"item": item, "message": "Lead saved to list."}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/api/lists/{list_id}/items/{company_id}")
def api_remove_saved_list_item(
    list_id: str,
    company_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ok = remove_item_from_saved_list(current_user["user_id"], list_id, company_id, db_path=_db_path())
    if not ok:
        raise HTTPException(status_code=404, detail="Lead not found in list.")
    return {"removed": True, "list_id": list_id, "company_id": company_id}


# =========================================================================
# Export History
# =========================================================================

@router.get("/api/exports/history")
def api_export_history(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    return {"exports": list_export_history(current_user["user_id"], limit=limit, db_path=_db_path())}


# =========================================================================
# Invalid / Bounced Lead Reporting & Dispute Refund Queue
# =========================================================================

@router.post("/api/leads/{company_id}/flag")
def api_flag_lead(
    company_id: str,
    req: DisputeCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    try:
        dispute = flag_invalid_lead(
            user_id=current_user["user_id"],
            company_id=company_id,
            field_type=req.field_type,
            reason=req.reason,
            db_path=_db_path(),
        )
        return {"dispute": dispute, "message": "Lead flagged for review. Any eligible credit refund will appear in your wallet after review."}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/disputes")
def api_my_disputes(current_user: dict[str, Any] = Depends(get_current_user)):
    return {"disputes": list_lead_disputes(user_id=current_user["user_id"], db_path=_db_path())}


@router.get("/api/admin/disputes")
def api_admin_disputes(admin_user: dict[str, Any] = Depends(require_admin_or_api_key)):
    return {"disputes": list_lead_disputes(user_id=None, db_path=_db_path())}


@router.post("/api/admin/disputes/{dispute_id}/resolve")
def api_admin_resolve_dispute(
    dispute_id: str,
    req: DisputeResolveRequest,
    admin_user: dict[str, Any] = Depends(require_admin_or_api_key),
):
    try:
        res = resolve_lead_dispute(
            dispute_id=dispute_id,
            admin_user_id=admin_user["user_id"],
            decision=req.decision,
            refund_credits=req.refund_credits,
            resolution_note=req.resolution_note,
            db_path=_db_path(),
        )
        return {"dispute": res}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# =========================================================================
# Self-Service User API Keys
# =========================================================================

@router.get("/api/auth/api-keys")
def api_list_keys(current_user: dict[str, Any] = Depends(get_current_user)):
    return {"api_keys": list_user_api_keys(current_user["user_id"], db_path=_db_path())}


@router.post("/api/auth/api-keys")
def api_create_key(
    req: ApiKeyCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    return create_user_api_key(current_user["user_id"], req.name, db_path=_db_path())


@router.delete("/api/auth/api-keys/{key_id}")
def api_revoke_key(key_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    ok = revoke_user_api_key(current_user["user_id"], key_id, db_path=_db_path())
    if not ok:
        raise HTTPException(status_code=404, detail="API key not found.")
    return {"revoked": True, "key_id": key_id}


# =========================================================================
# Credit Packages & Checkout Order Summary (NO Payment Simulation!)
# =========================================================================

@router.get("/api/credits/packages")
def api_credit_packages():
    return get_credit_packages()


@router.post("/api/checkout/summary")
def api_checkout_summary(
    req: CheckoutSummaryRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    try:
        return build_checkout_summary(
            package_id=req.package_id,
            user=current_user,
            buyer_state=req.buyer_state,
            db_path=_db_path(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# =========================================================================
# In-App Notifications
# =========================================================================

@router.get("/api/notifications")
def api_get_notifications(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    return list_notifications(current_user["user_id"], limit=limit, db_path=_db_path())


@router.post("/api/notifications/read")
def api_mark_notifications_read(
    req: NotificationReadRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    updated = mark_notifications_read(current_user["user_id"], notification_id=req.notification_id, db_path=_db_path())
    return {"updated": updated}
