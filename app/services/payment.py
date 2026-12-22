"""Payment Provider Integration Layer (Extensible, Zero Simulated Success).

Never activates a paid subscription without cryptographically verified payment confirmation.
When no gateway credentials are configured, upgrade requests are recorded honestly as
``pending_provider_setup`` so the pricing UI & workflow work end-to-end without fake payments.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from abc import ABC, abstractmethod
from typing import Any, Optional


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
            "checkout_url": None,
            "status": "pending_provider_setup",
            "message": (
                "No payment gateway is configured on this server. Your upgrade request has been saved "
                "as pending payment; paid plans are never activated without verified payment confirmation. "
                "Configure PAYMENT_PROVIDER=stripe (with STRIPE_SECRET_KEY & STRIPE_WEBHOOK_SECRET) or "
                "integrate your preferred gateway via app/services/payment.py."
            ),
        }

    def verify_webhook(self, *, payload_bytes: bytes, signature_header: str) -> tuple[bool, dict[str, Any], str]:
        return False, {}, "Payment gateway is not configured on this server."


class HmacWebhookPaymentProvider(PaymentProvider):
    """Generic HMAC-SHA256 webhook-verified provider adapter (extensible for Stripe/Razorpay)."""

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
        # External SDK checkout call belongs here when provider SDK credentials are supplied.
        return {
            "provider": self.name,
            "configured": True,
            "checkout_url": None,
            "status": "pending",
            "message": (
                f"Provider '{self.name}' credentials detected. Complete checkout wiring with the "
                "provider SDK and send a signed webhook event to confirm payment before activation."
            ),
        }

    def verify_webhook(self, *, payload_bytes: bytes, signature_header: str) -> tuple[bool, dict[str, Any], str]:
        if not self.is_configured():
            return False, {}, f"Payment provider '{self.name}' webhook secret is not configured."
        sig = (signature_header or "").strip()
        # Support either raw hex digest or "sha256=<hex>"
        if sig.lower().startswith("sha256="):
            sig = sig[7:].strip()
        if not sig:
            return False, {}, "Missing webhook signature header."
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            payload_bytes,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected.lower(), sig.lower()):
            return False, {}, "Invalid webhook signature."
        try:
            event = json.loads(payload_bytes.decode("utf-8"))
        except Exception as exc:
            return False, {}, f"Malformed JSON webhook payload: {exc}"
        return True, event, "ok"


def get_payment_provider(provider_name: Optional[str] = None) -> PaymentProvider:
    selected = (provider_name or os.getenv("PAYMENT_PROVIDER", "none")).strip().lower() or "none"
    if selected == "stripe":
        return HmacWebhookPaymentProvider(
            "stripe",
            os.getenv("STRIPE_SECRET_KEY", ""),
            os.getenv("STRIPE_WEBHOOK_SECRET", ""),
        )
    if selected == "razorpay":
        return HmacWebhookPaymentProvider(
            "razorpay",
            os.getenv("RAZORPAY_KEY_ID", ""),
            os.getenv("RAZORPAY_WEBHOOK_SECRET", ""),
        )
    return UnconfiguredPaymentProvider()


def get_payment_status_summary() -> dict[str, Any]:
    prov = get_payment_provider()
    return {
        "provider": prov.name,
        "configured": prov.is_configured(),
        "supports_paid_activation_without_confirmation": False,
    }
