"""FastAPI routers for Plans, Subscriptions, Usage Dashboard, Credit Ledger & Admin Controls."""
from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.auth_api import get_current_user, require_admin_or_api_key
from app.config import DATABASE_PATH
from app.services.payment import get_payment_provider, get_payment_status_summary
from app.services.plans import (
    CREDIT_COSTS,
    CREDIT_POLICY_SUMMARY,
    REFERENCE_PRICING,
    get_plan,
    list_plans,
    update_plan_config,
)
from app.services.usage import (
    QuotaError,
    apply_verified_payment_activation,
    cancel_user_subscription,
    get_subscription_details,
    get_usage_summary,
    list_plan_change_requests,
    list_payment_transactions,
    list_usage_ledger,
    request_plan_change,
    reset_user_usage,
)


def _db_path() -> str:
    return os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH


def quota_error_to_http(exc: QuotaError) -> HTTPException:
    headers = None
    if exc.details.get("retry_after"):
        headers = {"Retry-After": str(exc.details["retry_after"])}
    return HTTPException(
        status_code=exc.status_code,
        detail={
            "message": exc.message,
            "code": exc.code,
            **exc.details,
        },
        headers=headers,
    )


class PlanChangeRequestBody(BaseModel):
    plan_id: str = Field(..., min_length=1, max_length=40)
    billing_cycle: str = Field(default="monthly")
    notes: str = Field(default="", max_length=1000)
    contact_email: str = Field(default="", max_length=254)
    organization: str = Field(default="", max_length=200)


class PlanAdminUpdateBody(BaseModel):
    name: Optional[str] = None
    tagline: Optional[str] = None
    monthly_price: Optional[float] = None
    annual_price: Optional[float] = None
    currency: Optional[str] = None
    monthly_credits: Optional[int] = Field(default=None, ge=0)
    daily_request_limit: Optional[int] = Field(default=None, ge=1)
    max_results_per_request: Optional[int] = Field(default=None, ge=1)
    max_concurrent_jobs: Optional[int] = Field(default=None, ge=1)
    max_cde_per_run: Optional[int] = Field(default=None, ge=0)
    max_cities_per_job: Optional[int] = Field(default=None, ge=1)
    max_ai_requests_per_month: Optional[int] = Field(default=None, ge=0)
    max_exports_per_day: Optional[int] = Field(default=None, ge=0)
    history_retention_days: Optional[int] = Field(default=None, ge=1)
    requests_per_minute: Optional[int] = Field(default=None, ge=1)
    features: Optional[dict[str, Any]] = None


def build_saas_router() -> APIRouter:
    router = APIRouter()

    # ---------------- Public Plan Catalog ----------------
    @router.get("/plans")
    def get_public_plans():
        plans = list_plans(active_only=True, db_path=_db_path())
        return {
            "plans": plans,
            "reference_pricing": REFERENCE_PRICING,
            "credit_costs": CREDIT_COSTS,
            "credit_policy": CREDIT_POLICY_SUMMARY,
            "payment_gateway": get_payment_status_summary(),
            "pricing_notice": (
                "Reference voice-agent tiers and billing terms are mirrored verbatim from https://dakini-ai.com/ "
                "(INR ₹, processed via Razorpay). Backend scraping/CDE/email quotas continue to be enforced from "
                "the centralized subscription_plans configuration."
            ),
        }

    @router.get("/plans/{plan_id}")
    def get_single_plan(plan_id: str):
        plan = get_plan(plan_id, db_path=_db_path())
        if not plan or not plan.get("is_active"):
            raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found.")
        return plan

    # ---------------- Authenticated Subscription Routes ----------------
    @router.get("/subscription")
    def get_my_subscription(current_user: dict[str, Any] = Depends(get_current_user)):
        return get_subscription_details(str(current_user["user_id"]), db_path=_db_path())

    @router.post("/subscription/change")
    def change_my_subscription(
        payload: PlanChangeRequestBody,
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        try:
            return request_plan_change(
                str(current_user["user_id"]),
                requested_plan_id=payload.plan_id,
                billing_cycle=payload.billing_cycle,
                notes=payload.notes,
                contact_email=payload.contact_email or current_user.get("email", ""),
                organization=payload.organization,
                db_path=_db_path(),
            )
        except QuotaError as exc:
            raise quota_error_to_http(exc) from exc

    @router.post("/subscription/cancel")
    def cancel_my_subscription(current_user: dict[str, Any] = Depends(get_current_user)):
        return cancel_user_subscription(str(current_user["user_id"]), db_path=_db_path())

    @router.get("/subscription/requests")
    def my_plan_requests(current_user: dict[str, Any] = Depends(get_current_user)):
        return {"requests": list_plan_change_requests(str(current_user["user_id"]), db_path=_db_path())}

    @router.get("/subscription/transactions")
    def my_payment_transactions(current_user: dict[str, Any] = Depends(get_current_user)):
        return {"transactions": list_payment_transactions(str(current_user["user_id"]), db_path=_db_path())}

    # ---------------- Verified Payment Webhook Receiver ----------------
    @router.post("/subscriptions/webhook/{provider_name}")
    async def payment_webhook(provider_name: str, request: Request):
        provider = get_payment_provider(provider_name)
        if not provider.is_configured():
            raise HTTPException(
                status_code=503,
                detail=f"Payment provider '{provider_name}' is not configured. Paid plan activation rejected.",
            )
        raw_body = await request.body()
        sig = (
            request.headers.get("X-Webhook-Signature")
            or request.headers.get("Stripe-Signature")
            or request.headers.get("X-Razorpay-Signature")
            or ""
        )
        ok, event, reason = provider.verify_webhook(payload_bytes=raw_body, signature_header=sig)
        if not ok:
            raise HTTPException(status_code=401, detail=reason)

        tx_id = str(event.get("transaction_id") or "").strip()
        event_status = str(event.get("status") or "").strip().lower()
        provider_ref = str(event.get("provider_reference") or event.get("id") or "").strip()
        if event_status not in ("succeeded", "paid", "verified") or not tx_id:
            return {"ignored": True, "reason": "Event does not represent a verified completed payment."}
        try:
            return apply_verified_payment_activation(
                transaction_id=tx_id,
                provider=provider.name,
                provider_reference=provider_ref,
                event_metadata=event,
                db_path=_db_path(),
            )
        except QuotaError as exc:
            raise quota_error_to_http(exc) from exc

    # ---------------- Usage Dashboard & Credit Ledger ----------------
    @router.get("/usage")
    def get_my_usage(current_user: dict[str, Any] = Depends(get_current_user)):
        return get_usage_summary(str(current_user["user_id"]), db_path=_db_path())

    @router.get("/usage/ledger")
    def get_my_usage_ledger(
        limit: int = Query(default=50, ge=1, le=200),
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        uid = str(current_user["user_id"])
        return {"entries": list_usage_ledger(uid, limit=limit, db_path=_db_path())}

    # ---------------- Admin Plan & Usage Controls ----------------
    @router.get("/admin/plans", dependencies=[Depends(require_admin_or_api_key)])
    def admin_list_plans():
        return {"plans": list_plans(active_only=False, db_path=_db_path())}

    @router.put("/admin/plans/{plan_id}", dependencies=[Depends(require_admin_or_api_key)])
    def admin_update_plan(plan_id: str, payload: PlanAdminUpdateBody):
        updates = {k: v for k, v in payload.model_dump().items() if v is not None}
        updated = update_plan_config(plan_id, updates, db_path=_db_path())
        if not updated:
            raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found.")
        return updated

    @router.post("/admin/usage/reset/{user_id}", dependencies=[Depends(require_admin_or_api_key)])
    def admin_reset_user_usage(user_id: str, period_type: str = Query(default="all", pattern="^(daily|monthly|all)$")):
        return reset_user_usage(user_id, period_type=period_type, db_path=_db_path())

    return router
