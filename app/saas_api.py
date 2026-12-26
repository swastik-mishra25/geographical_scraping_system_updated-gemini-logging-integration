"""FastAPI routers for Plans, Subscriptions, Usage Dashboard, Credit Ledger & Admin Controls."""
from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from app.auth_api import get_current_user, require_admin_or_api_key
from app.config import DATABASE_PATH
from app.services.audit_log import list_audit_events, verify_audit_chain
from app.services.dunning import list_dunning_events, process_failed_payment_event
from app.services.invoices import get_user_invoice, list_user_invoices, render_invoice_html, render_invoice_pdf
from app.services.payment import RazorpayPaymentProvider, get_payment_provider, get_payment_status_summary
from app.services.wallet import (
    apply_verified_topup_activation,
    create_credit_topup_checkout,
    get_topup_by_order_or_tx,
    get_wallet_summary,
    mark_topup_status,
)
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
    get_payment_tx_by_order_or_tx,
    get_subscription_details,
    get_usage_summary,
    list_plan_change_requests,
    list_payment_transactions,
    list_usage_ledger,
    mark_subscription_tx_status,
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
    buyer_state: str = Field(default="", max_length=80)


class WalletTopupRequestBody(BaseModel):
    credits: Optional[int] = Field(default=None, ge=10, le=1_000_000)
    package_id: str = Field(default="", max_length=80)
    buyer_state: str = Field(default="", max_length=80)


class RazorpayVerifyRequestBody(BaseModel):
    razorpay_order_id: str = Field(..., min_length=3, max_length=120)
    razorpay_payment_id: str = Field(..., min_length=3, max_length=120)
    razorpay_signature: str = Field(..., min_length=10, max_length=256)


class RazorpayCancelRequestBody(BaseModel):
    razorpay_order_id: str = Field(default="", max_length=120)
    transaction_id: str = Field(default="", max_length=120)
    status: str = Field(default="cancelled", pattern="^(cancelled|failed)$")
    reason: str = Field(default="", max_length=400)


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
                buyer_state=payload.buyer_state,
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

    # ---------------- Checkout & GST Invoices ----------------
    @router.post("/payments/checkout")
    def create_payment_checkout(
        payload: PlanChangeRequestBody,
        request: Request,
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        try:
            res = request_plan_change(
                str(current_user["user_id"]),
                requested_plan_id=payload.plan_id,
                billing_cycle=payload.billing_cycle,
                notes=payload.notes,
                contact_email=payload.contact_email or current_user.get("email", ""),
                organization=payload.organization,
                buyer_state=payload.buyer_state,
                return_url=str(request.base_url).rstrip("/") + "/subscription",
                db_path=_db_path(),
            )
        except QuotaError as exc:
            raise quota_error_to_http(exc) from exc
        http_status = int(res.get("checkout_http_status") or 200)
        if http_status >= 400:
            return JSONResponse(status_code=http_status, content=res)
        return res

    @router.get("/invoices")
    def my_invoices(
        limit: int = Query(default=50, ge=1, le=200),
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        return {"invoices": list_user_invoices(str(current_user["user_id"]), limit=limit, db_path=_db_path())}

    @router.get("/invoices/{invoice_id}")
    def get_my_invoice(invoice_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
        inv = get_user_invoice(invoice_id, str(current_user["user_id"]), db_path=_db_path())
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        return inv

    @router.get("/invoices/{invoice_id}/download")
    def download_my_invoice(
        invoice_id: str,
        format: str = Query(default="html", pattern="^(html|pdf)$"),
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        inv = get_user_invoice(invoice_id, str(current_user["user_id"]), db_path=_db_path())
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        if format == "pdf":
            pdf_bytes = render_invoice_pdf(inv)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.pdf"'},
            )
        return HTMLResponse(
            content=render_invoice_html(inv),
            headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.html"'},
        )

    @router.get("/invoices/{invoice_id}/pdf")
    def download_my_invoice_pdf(invoice_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
        inv = get_user_invoice(invoice_id, str(current_user["user_id"]), db_path=_db_path())
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        return Response(
            content=render_invoice_pdf(inv),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.pdf"'},
        )

    # ---------------- PAYG Credit Wallet & Top-Up (PR-03) ----------------
    @router.get("/wallet")
    def my_wallet(current_user: dict[str, Any] = Depends(get_current_user)):
        return get_wallet_summary(str(current_user["user_id"]), db_path=_db_path())

    @router.post("/wallet/topup")
    def request_wallet_topup(
        payload: WalletTopupRequestBody,
        request: Request,
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        try:
            res = create_credit_topup_checkout(
                str(current_user["user_id"]),
                credits=payload.credits,
                package_id=payload.package_id,
                buyer_state=payload.buyer_state,
                return_url=str(request.base_url).rstrip("/") + "/usage",
                db_path=_db_path(),
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        http_status = int(res.get("http_status") or 200)
        if http_status >= 400:
            return JSONResponse(status_code=http_status, content=res)
        return res

    # ---------------- Razorpay Standard Checkout Verify & Cancel ----------------
    @router.post("/payments/razorpay/verify")
    def verify_razorpay_checkout_payment(
        payload: RazorpayVerifyRequestBody,
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        provider = get_payment_provider("razorpay")
        if not isinstance(provider, RazorpayPaymentProvider) or not provider.can_create_checkout():
            raise HTTPException(
                status_code=503,
                detail="Razorpay checkout credentials are not configured on this server.",
            )

        sig_ok, reason = provider.verify_payment_signature(
            razorpay_order_id=payload.razorpay_order_id,
            razorpay_payment_id=payload.razorpay_payment_id,
            razorpay_signature=payload.razorpay_signature,
        )
        if not sig_ok:
            raise HTTPException(status_code=400, detail=reason)

        uid = str(current_user["user_id"])
        db_file = _db_path()
        order_id = payload.razorpay_order_id.strip()
        payment_id = payload.razorpay_payment_id.strip()
        meta = {
            "source": "razorpay_checkout_verify",
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "customer_email": str(current_user.get("email") or ""),
        }

        # 1. Check credit top-ups first
        topup = get_topup_by_order_or_tx(razorpay_order_id=order_id, db_path=db_file)
        if topup:
            if str(topup["user_id"]) != uid:
                raise HTTPException(status_code=403, detail="This payment order does not belong to your account.")
            result = apply_verified_topup_activation(
                transaction_id=str(topup["transaction_id"]),
                razorpay_order_id=order_id,
                provider="razorpay",
                provider_reference=payment_id,
                event_metadata={**meta, "customer_state": str(topup.get("buyer_state") or "")},
                db_path=db_file,
            )
            return {
                "verified": True,
                "purchase_type": "credit_topup",
                "already_processed": bool(result.get("already_processed")),
                "credited": bool(result.get("credited")),
                "transaction_id": result.get("transaction_id"),
                "credits_added": result.get("credits_added", 0 if result.get("already_processed") else int(topup["credits"])),
                "balance_credits": result.get("balance_credits"),
                "invoice_id": result.get("invoice_id"),
                "invoice_number": result.get("invoice_number"),
                "message": (
                    "Payment already verified and credits were added to your wallet."
                    if result.get("already_processed")
                    else f"Payment verified! {int(topup['credits']):,} credits have been added to your wallet."
                ),
            }

        # 2. Check subscription payment transactions
        tx = get_payment_tx_by_order_or_tx(razorpay_order_id=order_id, db_path=db_file)
        if tx:
            if str(tx["user_id"]) != uid:
                raise HTTPException(status_code=403, detail="This payment order does not belong to your account.")
            try:
                result = apply_verified_payment_activation(
                    transaction_id=str(tx["transaction_id"]),
                    razorpay_order_id=order_id,
                    provider="razorpay",
                    provider_reference=payment_id,
                    event_metadata={**meta, "customer_state": str(tx.get("buyer_state") or "")},
                    db_path=db_file,
                )
            except QuotaError as exc:
                raise quota_error_to_http(exc) from exc
            return {
                "verified": True,
                "purchase_type": "subscription",
                "already_processed": bool(result.get("already_processed")),
                "activated": bool(result.get("activated")),
                "transaction_id": result.get("transaction_id"),
                "plan_id": result.get("plan_id"),
                "current_period_end": result.get("current_period_end"),
                "invoice_id": result.get("invoice_id"),
                "invoice_number": result.get("invoice_number"),
                "subscription": get_subscription_details(uid, db_path=db_file)["subscription"],
                "message": (
                    "Payment already verified and your subscription is active."
                    if result.get("already_processed")
                    else f"Payment verified! Your {str(result.get('plan_id') or '').title()} plan is now active."
                ),
            }

        raise HTTPException(status_code=404, detail="Matching Razorpay order was not found.")

    @router.post("/payments/razorpay/cancel")
    def cancel_razorpay_checkout_payment(
        payload: RazorpayCancelRequestBody,
        current_user: dict[str, Any] = Depends(get_current_user),
    ):
        uid = str(current_user["user_id"])
        db_file = _db_path()
        oid = payload.razorpay_order_id.strip()
        tid = payload.transaction_id.strip()
        if not oid and not tid:
            raise HTTPException(status_code=422, detail="razorpay_order_id or transaction_id is required.")

        topup = get_topup_by_order_or_tx(razorpay_order_id=oid, transaction_id=tid, db_path=db_file)
        if topup:
            if str(topup["user_id"]) != uid:
                raise HTTPException(status_code=403, detail="This payment order does not belong to your account.")
            res = mark_topup_status(
                transaction_id=str(topup["transaction_id"]),
                razorpay_order_id=oid,
                user_id=uid,
                new_status=payload.status,
                failure_reason=payload.reason or ("Checkout dismissed by user" if payload.status == "cancelled" else "Payment failed"),
                db_path=db_file,
            )
            return {"purchase_type": "credit_topup", **res}

        tx = get_payment_tx_by_order_or_tx(razorpay_order_id=oid, transaction_id=tid, db_path=db_file)
        if tx:
            if str(tx["user_id"]) != uid:
                raise HTTPException(status_code=403, detail="This payment order does not belong to your account.")
            res = mark_subscription_tx_status(
                transaction_id=str(tx["transaction_id"]),
                razorpay_order_id=oid,
                user_id=uid,
                new_status=payload.status,
                failure_reason=payload.reason or ("Checkout dismissed by user" if payload.status == "cancelled" else "Payment failed"),
                db_path=db_file,
            )
            return {"purchase_type": "subscription", **res}

        raise HTTPException(status_code=404, detail="Matching payment order was not found.")

    # ---------------- Dunning / Failed Renewal History (PR-06) ----------------
    @router.get("/subscription/dunning")
    def my_dunning_events(current_user: dict[str, Any] = Depends(get_current_user)):
        return {"events": list_dunning_events(str(current_user["user_id"]), db_path=_db_path())}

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
        ts_hdr = request.headers.get("X-Webhook-Timestamp") or ""
        try:
            ok, event, reason = provider.verify_webhook(
                payload_bytes=raw_body,
                signature_header=sig,
                timestamp_header=ts_hdr,
            )
        except TypeError:
            ok, event, reason = provider.verify_webhook(payload_bytes=raw_body, signature_header=sig)
        if not ok:
            raise HTTPException(status_code=401, detail=reason)

        tx_id = str(event.get("transaction_id") or "").strip()
        rzp_order_id = str(event.get("razorpay_order_id") or "").strip()
        event_status = str(event.get("status") or "").strip().lower()
        provider_ref = str(event.get("provider_reference") or event.get("id") or "").strip()
        purpose = str(event.get("purpose") or "").strip().lower()
        db_file = _db_path()

        is_topup = bool(
            tx_id.startswith("tx_top_")
            or purpose == "wallet_topup"
            or (rzp_order_id and get_topup_by_order_or_tx(razorpay_order_id=rzp_order_id, db_path=db_file))
        )

        # Failed renewal / declined payment -> record failure/dunning (never activates paid access or credits)
        if event_status in ("failed", "declined", "payment_failed"):
            reason_txt = str(event.get("failure_reason") or "Payment declined")
            if is_topup:
                return mark_topup_status(
                    transaction_id=tx_id,
                    razorpay_order_id=rzp_order_id,
                    new_status="failed",
                    failure_reason=reason_txt,
                    provider_reference=provider_ref,
                    db_path=db_file,
                )
            resolved_tx_id = tx_id
            if not resolved_tx_id and rzp_order_id:
                found_tx = get_payment_tx_by_order_or_tx(razorpay_order_id=rzp_order_id, db_path=db_file)
                if found_tx:
                    resolved_tx_id = str(found_tx["transaction_id"])
            return process_failed_payment_event(
                transaction_id=resolved_tx_id,
                user_id=str(event.get("user_id") or ""),
                provider=provider.name,
                provider_reference=provider_ref,
                reason=reason_txt,
                db_path=db_file,
            )

        if event_status not in ("succeeded", "paid", "verified") or (not tx_id and not rzp_order_id):
            return {"ignored": True, "reason": "Event does not represent a verified completed payment."}

        # PAYG wallet top-up activation
        if is_topup:
            return apply_verified_topup_activation(
                transaction_id=tx_id,
                razorpay_order_id=rzp_order_id,
                provider=provider.name,
                provider_reference=provider_ref,
                event_metadata=event,
                db_path=db_file,
            )

        try:
            return apply_verified_payment_activation(
                transaction_id=tx_id,
                razorpay_order_id=rzp_order_id,
                provider=provider.name,
                provider_reference=provider_ref,
                event_metadata=event,
                db_path=db_file,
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

    @router.get("/admin/audit", dependencies=[Depends(require_admin_or_api_key)])
    def admin_list_audit_chain(
        limit: int = Query(default=100, ge=1, le=500),
        category: str = Query(default=""),
    ):
        return {"entries": list_audit_events(limit=limit, category=category, db_path=_db_path())}

    @router.get("/admin/audit/verify", dependencies=[Depends(require_admin_or_api_key)])
    def admin_verify_audit_chain():
        return verify_audit_chain(db_path=_db_path())

    return router
