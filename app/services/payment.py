"""Payment Provider Integration Layer (Razorpay SDK + HMAC Webhooks, Zero Simulated Success).

Never activates a paid subscription without cryptographically verified payment confirmation.
When gateway credentials or SDK are missing, returns honest ``pending_provider_setup`` / HTTP 503
metadata so the pricing UI & workflow behave cleanly without fake payments.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import time
from typing import Any, Callable, Optional


def verify_webhook_timestamp(
    timestamp_raw: str | int | float | None,
    *,
    max_age_seconds: int | None = None,
    max_future_skew_seconds: int = 60,
) -> tuple[bool, str]:
    """Reject stale or far-future webhook timestamps to defend against replay attacks."""
    if timestamp_raw is None or str(timestamp_raw).strip() == "":
        return True, "no_timestamp"
    max_age = (
        int(max_age_seconds)
        if max_age_seconds is not None
        else max(10, int(os.getenv("PAYMENT_WEBHOOK_MAX_AGE_SECONDS", "300") or "300"))
    )
    raw = str(timestamp_raw).strip()
    ts_epoch: Optional[float] = None
    try:
        ts_epoch = float(raw)
    except ValueError:
        try:
            iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            ts_epoch = dt.timestamp()
        except ValueError:
            return False, "Malformed webhook timestamp."
    age = time.time() - ts_epoch
    if age > max_age:
        return False, f"Stale webhook timestamp (age {int(age)}s exceeds {max_age}s replay window)."
    if age < -max_future_skew_seconds:
        return False, "Webhook timestamp is too far in the future."
    return True, "ok"


class PaymentProvider(ABC):
    name: str = "none"

    @abstractmethod
    def is_configured(self) -> bool:
        ...

    @abstractmethod
    def create_checkout(
        self,
        *,
        user_id: str,
        plan: dict[str, Any],
        billing_cycle: str,
        transaction_id: str,
        return_url: str,
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def verify_webhook(self, *, payload_bytes: bytes, signature_header: str) -> tuple[bool, dict[str, Any], str]:
        ...


class UnconfiguredPaymentProvider(PaymentProvider):
    """Safe default when no external payment gateway is configured."""

    name = "none"

    def is_configured(self) -> bool:
        return False

    def create_checkout(self, *, user_id, plan, billing_cycle, transaction_id, return_url) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": False,
            "http_status": 503,
            "checkout_url": None,
            "order_id": None,
            "status": "pending_provider_setup",
            "message": (
                "No payment gateway is configured on this server. Your upgrade request has been saved "
                "as pending payment; paid plans are never activated without verified payment confirmation. "
                "Configure PAYMENT_PROVIDER=razorpay with RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, and "
                "RAZORPAY_WEBHOOK_SECRET."
            ),
        }

    def verify_webhook(self, *, payload_bytes: bytes, signature_header: str) -> tuple[bool, dict[str, Any], str]:
        return False, {}, "Payment gateway is not configured on this server."


class HmacWebhookPaymentProvider(PaymentProvider):
    """Generic HMAC-SHA256 webhook-verified provider adapter (e.g., Stripe)."""

    def __init__(self, name: str, api_key: str, webhook_secret: str):
        self.name = name
        self.api_key = (api_key or "").strip()
        self.webhook_secret = (webhook_secret or "").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key and self.webhook_secret)

    def create_checkout(self, *, user_id, plan, billing_cycle, transaction_id, return_url) -> dict[str, Any]:
        if not self.is_configured():
            return UnconfiguredPaymentProvider().create_checkout(
                user_id=user_id,
                plan=plan,
                billing_cycle=billing_cycle,
                transaction_id=transaction_id,
                return_url=return_url,
            )
        return {
            "provider": self.name,
            "configured": True,
            "http_status": 200,
            "checkout_url": None,
            "order_id": None,
            "status": "pending",
            "message": (
                f"Provider '{self.name}' credentials detected. Complete checkout wiring with the "
                "provider SDK and send a signed webhook event to confirm payment before activation."
            ),
        }

    def verify_webhook(
        self,
        *,
        payload_bytes: bytes,
        signature_header: str,
        timestamp_header: str = "",
    ) -> tuple[bool, dict[str, Any], str]:
        if not self.is_configured():
            return False, {}, f"Payment provider '{self.name}' webhook secret is not configured."
        raw_sig = (signature_header or "").strip()
        sig = raw_sig
        ts_to_check = (timestamp_header or "").strip()
        # Support Stripe-style "t=<unix>,v1=<hex>" header
        signed_payload = payload_bytes
        if "t=" in raw_sig and "v1=" in raw_sig:
            parts = dict(p.split("=", 1) for p in raw_sig.split(",") if "=" in p)
            ts_to_check = parts.get("t", ts_to_check).strip()
            sig = parts.get("v1", "").strip()
            if ts_to_check:
                signed_payload = f"{ts_to_check}.".encode("utf-8") + payload_bytes
        elif sig.lower().startswith("sha256="):
            sig = sig[7:].strip()
        if not sig:
            return False, {}, "Missing webhook signature header."

        ts_ok, ts_reason = verify_webhook_timestamp(ts_to_check)
        if not ts_ok:
            return False, {}, ts_reason

        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected.lower(), sig.lower()):
            return False, {}, "Invalid webhook signature."
        try:
            event = json.loads(payload_bytes.decode("utf-8"))
        except Exception as exc:
            return False, {}, f"Malformed JSON webhook payload: {exc}"
        body_ts = event.get("timestamp") or event.get("created_at") or event.get("created")
        if not ts_to_check and body_ts is not None:
            b_ok, b_reason = verify_webhook_timestamp(body_ts)
            if not b_ok:
                return False, {}, b_reason
        return True, event, "ok"


class RazorpayPaymentProvider(PaymentProvider):
    """Live Razorpay Orders API checkout & HMAC-SHA256 X-Razorpay-Signature webhook adapter."""

    name = "razorpay"

    def __init__(
        self,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        client_factory: Optional[Callable[[], Any]] = None,
    ):
        self.key_id = (key_id or "").strip()
        self.key_secret = (key_secret or "").strip()
        self.webhook_secret = (webhook_secret or "").strip()
        self._client_factory = client_factory

    def is_configured(self) -> bool:
        """Webhook verification requires key_id and webhook_secret."""
        return bool(self.key_id and self.webhook_secret)

    def can_create_checkout(self) -> bool:
        """Live order creation and Checkout signature verification require key_id and key_secret."""
        return bool(self.key_id and self.key_secret)

    def get_mode(self) -> str:
        """Return non-secret Razorpay mode indicator ('test' | 'live' | 'configured' | 'unconfigured')."""
        if not self.key_id:
            return "unconfigured"
        if self.key_id.startswith("rzp_test_"):
            return "test"
        if self.key_id.startswith("rzp_live_"):
            return "live"
        return "configured"

    def verify_payment_signature(
        self,
        *,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
    ) -> tuple[bool, str]:
        """Verify Razorpay Standard Checkout HMAC-SHA256(order_id + '|' + payment_id) using key_secret."""
        if not self.can_create_checkout():
            return False, "Razorpay checkout credentials are not configured on this server."
        oid = (razorpay_order_id or "").strip()
        pid = (razorpay_payment_id or "").strip()
        sig = (razorpay_signature or "").strip()
        if not oid or not pid or not sig:
            return False, "Missing Razorpay order ID, payment ID, or signature."
        signed_payload = f"{oid}|{pid}".encode("utf-8")
        expected = hmac.new(
            self.key_secret.encode("utf-8"),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected.lower(), sig.lower()):
            return False, "Invalid Razorpay payment signature."
        return True, "ok"

    def _get_client(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory()
        import razorpay  # type: ignore[import-untyped]
        return razorpay.Client(auth=(self.key_id, self.key_secret))

    def create_checkout(
        self,
        *,
        user_id: str,
        plan: dict[str, Any],
        billing_cycle: str,
        transaction_id: str,
        return_url: str,
        amount_override: Optional[float] = None,
        extra_notes: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        if not self.can_create_checkout():
            return {
                "provider": self.name,
                "configured": False,
                "mode": self.get_mode(),
                "http_status": 503,
                "checkout_url": None,
                "order_id": None,
                "status": "pending_provider_setup",
                "message": (
                    "Razorpay checkout credentials are not configured. Set RAZORPAY_KEY_ID, "
                    "RAZORPAY_KEY_SECRET, and RAZORPAY_WEBHOOK_SECRET in .env."
                ),
            }

        raw_price = (
            amount_override
            if amount_override is not None
            else (plan.get("annual_price") if billing_cycle == "annual" else plan.get("monthly_price"))
        )
        if raw_price is None or float(raw_price) <= 0:
            return {
                "provider": self.name,
                "configured": True,
                "mode": self.get_mode(),
                "http_status": 422,
                "checkout_url": None,
                "order_id": None,
                "status": "price_not_configured",
                "message": f"No live {billing_cycle} price configured for plan '{plan.get('plan_id')}'.",
            }

        currency = str(plan.get("currency") or os.getenv("SAAS_BILLING_CURRENCY", "INR")).upper()
        amount_paise = int(round(float(raw_price) * 100))

        try:
            client = self._get_client()
        except ImportError:
            return {
                "provider": self.name,
                "configured": False,
                "mode": self.get_mode(),
                "http_status": 503,
                "checkout_url": None,
                "order_id": None,
                "status": "sdk_not_installed",
                "message": "Razorpay Python SDK is not installed. Run 'pip install -r requirements.txt'.",
            }

        notes: dict[str, str] = {}
        for k, v in (extra_notes or {}).items():
            if v is not None and str(v).strip() != "":
                notes[str(k)[:40]] = str(v).strip()[:200]
        notes.update({
            "transaction_id": transaction_id,
            "user_id": user_id,
            "plan_id": str(plan.get("plan_id") or ""),
            "billing_cycle": billing_cycle,
            "return_url": return_url[:200],
        })

        order_payload = {
            "amount": amount_paise,
            "currency": currency,
            "receipt": transaction_id[:40],
            "payment_capture": 1,
            "notes": notes,
        }
        try:
            order = client.order.create(data=order_payload)
        except Exception as exc:
            return {
                "provider": self.name,
                "configured": True,
                "mode": self.get_mode(),
                "http_status": 502,
                "checkout_url": None,
                "order_id": None,
                "status": "checkout_error",
                "message": f"Razorpay order creation failed: {type(exc).__name__}: {exc}",
            }

        return {
            "provider": self.name,
            "configured": True,
            "mode": self.get_mode(),
            "http_status": 200,
            "status": "pending",
            "order_id": order.get("id"),
            "amount_paise": order.get("amount", amount_paise),
            "currency": order.get("currency", currency),
            "key_id": self.key_id,
            "checkout_url": None,
            "message": "Razorpay order created. Complete payment in Razorpay Checkout to verify and activate.",
        }

    def verify_webhook(
        self,
        *,
        payload_bytes: bytes,
        signature_header: str,
        timestamp_header: str = "",
    ) -> tuple[bool, dict[str, Any], str]:
        if not self.webhook_secret:
            return False, {}, "Payment provider 'razorpay' webhook secret is not configured."
        sig = (signature_header or "").strip()
        if sig.lower().startswith("sha256="):
            sig = sig[7:].strip()
        if not sig:
            return False, {}, "Missing X-Razorpay-Signature header."
        ts_ok, ts_reason = verify_webhook_timestamp(timestamp_header)
        if not ts_ok:
            return False, {}, ts_reason
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            payload_bytes,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected.lower(), sig.lower()):
            return False, {}, "Invalid Razorpay webhook signature."
        try:
            raw_event = json.loads(payload_bytes.decode("utf-8"))
        except Exception as exc:
            return False, {}, f"Malformed JSON webhook payload: {exc}"
        body_ts = raw_event.get("created_at") or raw_event.get("timestamp")
        if not timestamp_header and body_ts is not None:
            b_ok, b_reason = verify_webhook_timestamp(body_ts)
            if not b_ok:
                return False, {}, b_reason

        # Normalize native Razorpay webhook payloads into internal activation/failure/topup shapes
        event_name = str(raw_event.get("event") or "").strip().lower()
        payload_obj = raw_event.get("payload") or {}
        payment_entity = ((payload_obj.get("payment") or {}).get("entity")) or {}
        order_entity = ((payload_obj.get("order") or {}).get("entity")) or {}
        notes = payment_entity.get("notes") or order_entity.get("notes") or {}

        if event_name in {"payment.captured", "order.paid"}:
            tx_id = str(notes.get("transaction_id") or order_entity.get("receipt") or "").strip()
            rzp_order_id = str(payment_entity.get("order_id") or order_entity.get("id") or "").strip()
            rzp_payment_id = str(payment_entity.get("id") or "").strip()
            ref = rzp_payment_id or rzp_order_id
            normalized = {
                **raw_event,
                "transaction_id": tx_id,
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_payment_id,
                "status": "paid",
                "provider_reference": ref,
                "amount_paid": round(float(payment_entity.get("amount", 0)) / 100.0, 2) if payment_entity.get("amount") else None,
                "currency": payment_entity.get("currency") or order_entity.get("currency") or "INR",
                "customer_email": payment_entity.get("email") or "",
                "customer_state": str(notes.get("buyer_state") or ""),
                "purpose": str(notes.get("purpose") or ("wallet_topup" if tx_id.startswith("tx_top_") else "subscription")),
            }
            return True, normalized, "ok"

        if event_name in {"payment.failed", "invoice.payment_failed"}:
            tx_id = str(notes.get("transaction_id") or order_entity.get("receipt") or "").strip()
            rzp_order_id = str(payment_entity.get("order_id") or order_entity.get("id") or "").strip()
            rzp_payment_id = str(payment_entity.get("id") or "").strip()
            ref = rzp_payment_id or rzp_order_id
            return True, {
                **raw_event,
                "transaction_id": tx_id,
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_payment_id,
                "user_id": str(notes.get("user_id") or ""),
                "status": "failed",
                "provider_reference": ref,
                "purpose": str(notes.get("purpose") or ("wallet_topup" if tx_id.startswith("tx_top_") else "subscription")),
                "failure_reason": str(payment_entity.get("error_description") or raw_event.get("reason") or "Payment declined"),
            }, "ok"

        return True, raw_event, "ok"


def get_payment_provider(provider_name: Optional[str] = None) -> PaymentProvider:
    selected = (provider_name or os.getenv("PAYMENT_PROVIDER", "none")).strip().lower() or "none"
    if selected == "stripe":
        return HmacWebhookPaymentProvider(
            "stripe",
            os.getenv("STRIPE_SECRET_KEY", ""),
            os.getenv("STRIPE_WEBHOOK_SECRET", ""),
        )
    if selected == "razorpay":
        return RazorpayPaymentProvider(
            key_id=os.getenv("RAZORPAY_KEY_ID", ""),
            key_secret=os.getenv("RAZORPAY_KEY_SECRET", ""),
            webhook_secret=os.getenv("RAZORPAY_WEBHOOK_SECRET", ""),
        )
    return UnconfiguredPaymentProvider()


def get_payment_status_summary() -> dict[str, Any]:
    prov = get_payment_provider()
    checkout_ready = prov.can_create_checkout() if isinstance(prov, RazorpayPaymentProvider) else prov.is_configured()
    mode = (
        prov.get_mode()
        if isinstance(prov, RazorpayPaymentProvider)
        else ("configured" if prov.is_configured() else "unconfigured")
    )
    return {
        "provider": prov.name,
        "configured": prov.is_configured(),
        "checkout_ready": checkout_ready,
        "webhook_configured": prov.is_configured(),
        "mode": mode,
        "supports_paid_activation_without_confirmation": False,
    }
