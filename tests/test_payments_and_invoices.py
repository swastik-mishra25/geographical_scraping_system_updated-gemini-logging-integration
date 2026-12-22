"""Unit tests for Phase 4: Razorpay checkout order creation, HMAC webhook verification & GST invoices."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import app
from app.services.auth import create_session, register_user
from app.services.invoices import calculate_gst_breakdown
from app.services.payment import RazorpayPaymentProvider
from app.services.persistence import init_db
from app.services.plans import update_plan_config
from app.services.security import reset_rate_limits
from app.services.usage import apply_verified_payment_activation, ensure_user_subscription, request_plan_change


class TestPaymentsAndInvoices(unittest.TestCase):
    def setUp(self):
        reset_rate_limits()
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "pay_inv.db")
        self._env_backup = {
            k: os.environ.get(k)
            for k in (
                "DATABASE_PATH",
                "AUTH_PROVIDER",
                "PAYMENT_PROVIDER",
                "RAZORPAY_KEY_ID",
                "RAZORPAY_KEY_SECRET",
                "RAZORPAY_WEBHOOK_SECRET",
                "COMPANY_STATE",
            )
        }
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["AUTH_PROVIDER"] = "local"
        os.environ["COMPANY_STATE"] = "Karnataka"
        os.environ.pop("RAZORPAY_KEY_ID", None)
        os.environ.pop("RAZORPAY_KEY_SECRET", None)
        os.environ.pop("RAZORPAY_WEBHOOK_SECRET", None)
        init_db(self.db_path)

        u1 = register_user(
            full_name="Pay User A",
            email="paya@example.com",
            password="StrongPass!123",
            confirm_password="StrongPass!123",
            terms_accepted=True,
            db_path=self.db_path,
        )
        u2 = register_user(
            full_name="Pay User B",
            email="payb@example.com",
            password="StrongPass!123",
            confirm_password="StrongPass!123",
            terms_accepted=True,
            db_path=self.db_path,
        )
        self.uid_a = u1["user"]["user_id"]
        self.uid_b = u2["user"]["user_id"]
        self.hdr_a = {"Authorization": f"Bearer {create_session(self.uid_a, db_path=self.db_path)['access_token']}"}
        self.hdr_b = {"Authorization": f"Bearer {create_session(self.uid_b, db_path=self.db_path)['access_token']}"}
        ensure_user_subscription(self.uid_a, db_path=self.db_path)
        ensure_user_subscription(self.uid_b, db_path=self.db_path)
        update_plan_config("starter", {"monthly_price": 1180.0, "currency": "INR"}, db_path=self.db_path)

    def tearDown(self):
        reset_rate_limits()
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_razorpay_checkout_unconfigured_returns_503(self):
        os.environ["PAYMENT_PROVIDER"] = "razorpay"
        client = TestClient(app)
        resp = client.post(
            "/api/payments/checkout",
            headers=self.hdr_a,
            json={"plan_id": "starter", "billing_cycle": "monthly"},
        )
        self.assertEqual(resp.status_code, 503)
        self.assertFalse(resp.json()["activated"])
        self.assertFalse(resp.json()["payment_gateway_configured"])

    def test_razorpay_create_order_with_mocked_sdk_client(self):
        mock_client = MagicMock()
        mock_client.order.create.return_value = {"id": "order_test_123", "amount": 118000, "currency": "INR"}

        prov = RazorpayPaymentProvider(
            key_id="rzp_test_key",
            key_secret="super_secret_do_not_leak",
            webhook_secret="wh_secret_123",
            client_factory=lambda: mock_client,
        )
        res = prov.create_checkout(
            user_id=self.uid_a,
            plan={"plan_id": "starter", "monthly_price": 1180.0, "currency": "INR"},
            billing_cycle="monthly",
            transaction_id="tx_order_001",
            return_url="https://app.dakini-ai.com/subscription",
        )
        self.assertEqual(res["http_status"], 200)
        self.assertEqual(res["order_id"], "order_test_123")
        self.assertEqual(res["amount_paise"], 118000)
        self.assertEqual(res["key_id"], "rzp_test_key")
        self.assertNotIn("super_secret_do_not_leak", json.dumps(res))
        mock_client.order.create.assert_called_once()

    def test_razorpay_webhook_signature_validation_and_native_payload(self):
        secret = "rzp_wh_test_secret"
        prov = RazorpayPaymentProvider(key_id="rzp_test_k", key_secret="s", webhook_secret=secret)
        native_event = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_native_999",
                        "amount": 118000,
                        "currency": "INR",
                        "email": "paya@example.com",
                        "notes": {"transaction_id": "tx_native_1"},
                    }
                }
            },
        }
        raw = json.dumps(native_event).encode("utf-8")
        good_sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()

        ok, parsed, _ = prov.verify_webhook(payload_bytes=raw, signature_header=good_sig)
        self.assertTrue(ok)
        self.assertEqual(parsed["transaction_id"], "tx_native_1")
        self.assertEqual(parsed["status"], "paid")
        self.assertEqual(parsed["provider_reference"], "pay_native_999")
        self.assertEqual(parsed["amount_paid"], 1180.0)

        bad_ok, _, _ = prov.verify_webhook(payload_bytes=raw, signature_header="0000bad")
        self.assertFalse(bad_ok)
        miss_ok, _, _ = prov.verify_webhook(payload_bytes=raw, signature_header="")
        self.assertFalse(miss_ok)

    def test_gst_breakdown_calculations(self):
        # Intra-state (Karnataka -> Karnataka), GST-inclusive ₹1180 @ 18% => ₹1000 taxable + ₹90 CGST + ₹90 SGST
        intra = calculate_gst_breakdown(1180.0, currency="INR", gst_rate_pct=18.0, supplier_state="Karnataka", customer_state="Karnataka", prices_include_gst=True)
        self.assertEqual(intra["tax_type"], "cgst_sgst")
        self.assertEqual(intra["taxable_value"], 1000.0)
        self.assertEqual(intra["cgst_amount"], 90.0)
        self.assertEqual(intra["sgst_amount"], 90.0)
        self.assertEqual(intra["igst_amount"], 0.0)
        self.assertEqual(intra["total_amount"], 1180.0)

        # Inter-state (Karnataka -> Maharashtra), GST-exclusive ₹1000 @ 18% => ₹180 IGST, total ₹1180
        inter = calculate_gst_breakdown(1000.0, currency="INR", gst_rate_pct=18.0, supplier_state="Karnataka", customer_state="Maharashtra", prices_include_gst=False)
        self.assertEqual(inter["tax_type"], "igst")
        self.assertEqual(inter["igst_amount"], 180.0)
        self.assertEqual(inter["cgst_amount"], 0.0)
        self.assertEqual(inter["total_amount"], 1180.0)

        # Export / non-INR zero-rated
        exp = calculate_gst_breakdown(49.0, currency="USD", gst_rate_pct=18.0)
        self.assertEqual(exp["tax_type"], "export_zero_rated")
        self.assertEqual(exp["tax_amount"], 0.0)

    def test_verified_payment_generates_idempotent_gst_invoice_and_isolates_tenant(self):
        req_out = request_plan_change(self.uid_a, requested_plan_id="starter", billing_cycle="monthly", db_path=self.db_path)
        tx_id = req_out["transaction_id"]

        act1 = apply_verified_payment_activation(
            transaction_id=tx_id,
            provider="razorpay",
            provider_reference="pay_inv_test_1",
            event_metadata={"amount_paid": 1180.0, "currency": "INR", "customer_state": "Karnataka"},
            db_path=self.db_path,
        )
        self.assertTrue(act1["activated"])
        self.assertTrue(act1["invoice_number"].startswith("INV-FY"))
        inv_id = act1["invoice_id"]

        # Repeated webhook delivery is idempotent
        act2 = apply_verified_payment_activation(
            transaction_id=tx_id,
            provider="razorpay",
            provider_reference="pay_inv_test_1",
            event_metadata={"amount_paid": 1180.0, "currency": "INR"},
            db_path=self.db_path,
        )
        self.assertTrue(act2.get("already_processed"))

        client = TestClient(app)
        list_a = client.get("/api/invoices", headers=self.hdr_a)
        self.assertEqual(list_a.status_code, 200)
        self.assertEqual(len(list_a.json()["invoices"]), 1)

        dl_a = client.get(f"/api/invoices/{inv_id}/download", headers=self.hdr_a)
        self.assertEqual(dl_a.status_code, 200)
        self.assertIn("TAX INVOICE", dl_a.text)
        self.assertIn("CGST", dl_a.text)
        self.assertIn("1000.00", dl_a.text)

        # Cross-tenant user B gets 404
        self.assertEqual(client.get(f"/api/invoices/{inv_id}", headers=self.hdr_b).status_code, 404)
        self.assertEqual(client.get(f"/api/invoices/{inv_id}/download", headers=self.hdr_b).status_code, 404)


if __name__ == "__main__":
    unittest.main()
