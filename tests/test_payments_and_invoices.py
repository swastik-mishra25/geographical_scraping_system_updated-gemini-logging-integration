"""Unit tests for Phase 4: Razorpay checkout order creation, HMAC webhook verification & GST invoices."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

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
                "GST_PRICES_INCLUSIVE",
                "PAYG_CREDIT_UNIT_PRICE",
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

    def _mock_razorpay_env(self, mock_client: MagicMock, *, webhook_secret: str = "rzp_wh_secret_test"):
        os.environ["PAYMENT_PROVIDER"] = "razorpay"
        os.environ["RAZORPAY_KEY_ID"] = "rzp_test_mock_key_123"
        os.environ["RAZORPAY_KEY_SECRET"] = "rzp_test_mock_secret_456"
        os.environ["RAZORPAY_WEBHOOK_SECRET"] = webhook_secret
        return RazorpayPaymentProvider(
            key_id=os.environ["RAZORPAY_KEY_ID"],
            key_secret=os.environ["RAZORPAY_KEY_SECRET"],
            webhook_secret=webhook_secret,
            client_factory=lambda: mock_client,
        )

    @staticmethod
    def _sign_checkout(order_id: str, payment_id: str, secret: str = "rzp_test_mock_secret_456") -> str:
        return hmac.new(secret.encode("utf-8"), f"{order_id}|{payment_id}".encode("utf-8"), hashlib.sha256).hexdigest()

    def test_csp_allows_razorpay_checkout_domains(self):
        client = TestClient(app)
        resp = client.get("/checkout")
        self.assertEqual(resp.status_code, 200)
        csp = resp.headers.get("content-security-policy", "")
        self.assertIn("https://checkout.razorpay.com", csp)
        self.assertIn("https://api.razorpay.com", csp)

    def test_credit_package_checkout_verify_idempotency_and_gst_invoice(self):
        os.environ["PAYG_CREDIT_UNIT_PRICE"] = "1.0"
        os.environ["GST_PRICES_INCLUSIVE"] = "true"
        mock_client = MagicMock()
        mock_client.order.create.return_value = {"id": "order_topup_001", "amount": 150000, "currency": "INR"}
        prov = self._mock_razorpay_env(mock_client)
        client = TestClient(app)

        with patch("app.services.wallet.get_payment_provider", return_value=prov), patch(
            "app.saas_api.get_payment_provider", return_value=prov
        ):
            # 1. Create order for Growth Pack (1500 credits, inter-state Maharashtra -> IGST)
            r_ord = client.post(
                "/api/wallet/topup",
                headers=self.hdr_a,
                json={"package_id": "pack_1500", "buyer_state": "Maharashtra"},
            )
            self.assertEqual(r_ord.status_code, 200, r_ord.text)
            ord_data = r_ord.json()
            self.assertEqual(ord_data["order_id"], "order_topup_001")
            self.assertEqual(ord_data["amount_paise"], 150000)
            self.assertEqual(ord_data["key_id"], "rzp_test_mock_key_123")
            self.assertEqual(ord_data["mode"], "test")
            self.assertFalse(ord_data["credited"])

            # Wallet MUST remain 0 before payment verification
            self.assertEqual(client.get("/api/wallet", headers=self.hdr_a).json()["balance_credits"], 0)

            # 2. Tampered signature rejected (400), balance stays 0
            r_bad = client.post(
                "/api/payments/razorpay/verify",
                headers=self.hdr_a,
                json={
                    "razorpay_order_id": "order_topup_001",
                    "razorpay_payment_id": "pay_topup_001",
                    "razorpay_signature": "bad_signature_value_12345",
                },
            )
            self.assertEqual(r_bad.status_code, 400)
            self.assertEqual(client.get("/api/wallet", headers=self.hdr_a).json()["balance_credits"], 0)

            # 3. Cross-user hijacking rejected (403)
            good_sig = self._sign_checkout("order_topup_001", "pay_topup_001")
            r_cross = client.post(
                "/api/payments/razorpay/verify",
                headers=self.hdr_b,
                json={
                    "razorpay_order_id": "order_topup_001",
                    "razorpay_payment_id": "pay_topup_001",
                    "razorpay_signature": good_sig,
                },
            )
            self.assertEqual(r_cross.status_code, 403)
            self.assertEqual(client.get("/api/wallet", headers=self.hdr_a).json()["balance_credits"], 0)

            # 4. Valid signature credits 1500 once and issues IGST invoice
            r_ok = client.post(
                "/api/payments/razorpay/verify",
                headers=self.hdr_a,
                json={
                    "razorpay_order_id": "order_topup_001",
                    "razorpay_payment_id": "pay_topup_001",
                    "razorpay_signature": good_sig,
                },
            )
            self.assertEqual(r_ok.status_code, 200, r_ok.text)
            v1 = r_ok.json()
            self.assertTrue(v1["verified"])
            self.assertTrue(v1["credited"])
            self.assertEqual(v1["purchase_type"], "credit_topup")
            self.assertEqual(v1["balance_credits"], 1500)
            self.assertTrue(v1["invoice_number"].startswith("INV-FY"))
            inv_id = v1["invoice_id"]

            # 5. Duplicate verify call is idempotent -> wallet stays 1500
            r_dup = client.post(
                "/api/payments/razorpay/verify",
                headers=self.hdr_a,
                json={
                    "razorpay_order_id": "order_topup_001",
                    "razorpay_payment_id": "pay_topup_001",
                    "razorpay_signature": good_sig,
                },
            )
            self.assertEqual(r_dup.status_code, 200)
            self.assertTrue(r_dup.json()["already_processed"])
            self.assertEqual(client.get("/api/wallet", headers=self.hdr_a).json()["balance_credits"], 1500)

            # 6. Subsequent Razorpay webhook for the same order is also idempotent -> still 1500
            wh_payload = json.dumps({
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_topup_001",
                            "order_id": "order_topup_001",
                            "amount": 150000,
                            "currency": "INR",
                            "notes": {"transaction_id": ord_data["transaction_id"], "purpose": "wallet_topup"},
                        }
                    }
                },
            }).encode("utf-8")
            wh_sig = hmac.new(b"rzp_wh_secret_test", wh_payload, hashlib.sha256).hexdigest()
            r_wh = client.post(
                "/api/subscriptions/webhook/razorpay",
                content=wh_payload,
                headers={"Content-Type": "application/json", "X-Razorpay-Signature": wh_sig},
            )
            self.assertEqual(r_wh.status_code, 200, r_wh.text)
            self.assertTrue(r_wh.json().get("already_processed"))
            self.assertEqual(client.get("/api/wallet", headers=self.hdr_a).json()["balance_credits"], 1500)

            # 7. Late cancel must NOT overwrite credited order
            r_late_cancel = client.post(
                "/api/payments/razorpay/cancel",
                headers=self.hdr_a,
                json={"razorpay_order_id": "order_topup_001", "status": "cancelled"},
            )
            self.assertEqual(r_late_cancel.status_code, 200)
            self.assertTrue(r_late_cancel.json().get("already_credited"))

            # 8. Exactly one GST invoice issued with IGST and Credit Package line item
            invs = client.get("/api/invoices", headers=self.hdr_a).json()["invoices"]
            self.assertEqual(len(invs), 1)
            self.assertEqual(invs[0]["purchase_type"], "credit_topup")
            self.assertIn("Credit Package", invs[0]["item_description"])
            self.assertEqual(invs[0]["tax_type"], "igst")
            self.assertIn("Growth Pack", client.get(f"/api/invoices/{inv_id}/download", headers=self.hdr_a).text)
            self.assertTrue(client.get(f"/api/invoices/{inv_id}/pdf", headers=self.hdr_a).content.startswith(b"%PDF-1.4"))
            # Tenant isolation on credit package invoice
            self.assertEqual(client.get(f"/api/invoices/{inv_id}/pdf", headers=self.hdr_b).status_code, 404)

    def test_subscription_checkout_verify_webhook_race_and_gst_exclusive_math(self):
        os.environ["GST_PRICES_INCLUSIVE"] = "false"
        update_plan_config("professional", {"monthly_price": 2000.0, "currency": "INR"}, db_path=self.db_path)
        mock_client = MagicMock()
        # Base ₹2000 + 18% GST = ₹2360 -> 236000 paise
        mock_client.order.create.return_value = {"id": "order_sub_pro_001", "amount": 236000, "currency": "INR"}
        prov = self._mock_razorpay_env(mock_client)
        client = TestClient(app)

        with patch("app.services.usage.get_payment_provider", return_value=prov), patch(
            "app.saas_api.get_payment_provider", return_value=prov
        ):
            r_chk = client.post(
                "/api/payments/checkout",
                headers=self.hdr_a,
                json={"plan_id": "professional", "billing_cycle": "monthly", "buyer_state": "Karnataka"},
            )
            self.assertEqual(r_chk.status_code, 200, r_chk.text)
            chk = r_chk.json()
            self.assertEqual(chk["order_id"], "order_sub_pro_001")
            self.assertEqual(chk["amount_paise"], 236000)
            self.assertEqual(chk["total_payable"], 2360.0)
            self.assertFalse(chk["activated"])

            # Still on Free plan before payment verification
            self.assertEqual(client.get("/api/subscription", headers=self.hdr_a).json()["subscription"]["plan_id"], "free")

            # Webhook arrives FIRST -> activates Professional and generates single GST invoice without double-taxing!
            wh_payload = json.dumps({
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_sub_pro_001",
                            "order_id": "order_sub_pro_001",
                            "amount": 236000,
                            "currency": "INR",
                            "notes": {"transaction_id": chk["transaction_id"], "buyer_state": "Karnataka"},
                        }
                    }
                },
            }).encode("utf-8")
            wh_sig = hmac.new(b"rzp_wh_secret_test", wh_payload, hashlib.sha256).hexdigest()
            r_wh = client.post(
                "/api/subscriptions/webhook/razorpay",
                content=wh_payload,
                headers={"Content-Type": "application/json", "X-Razorpay-Signature": wh_sig},
            )
            self.assertEqual(r_wh.status_code, 200, r_wh.text)
            self.assertTrue(r_wh.json()["activated"])

            # Browser verify arrives SECOND -> idempotent success, returns existing invoice
            sig = self._sign_checkout("order_sub_pro_001", "pay_sub_pro_001")
            r_ver = client.post(
                "/api/payments/razorpay/verify",
                headers=self.hdr_a,
                json={
                    "razorpay_order_id": "order_sub_pro_001",
                    "razorpay_payment_id": "pay_sub_pro_001",
                    "razorpay_signature": sig,
                },
            )
            self.assertEqual(r_ver.status_code, 200, r_ver.text)
            self.assertTrue(r_ver.json()["verified"])
            self.assertTrue(r_ver.json()["already_processed"])
            self.assertEqual(client.get("/api/subscription", headers=self.hdr_a).json()["subscription"]["plan_id"], "professional")

            # Verify invoice math is ₹2000 taxable + ₹180 CGST + ₹180 SGST = ₹2360 total (NO double GST!)
            invs = client.get("/api/invoices", headers=self.hdr_a).json()["invoices"]
            self.assertEqual(len(invs), 1)
            self.assertEqual(invs[0]["purchase_type"], "subscription")
            self.assertEqual(invs[0]["taxable_value"], 2000.0)
            self.assertEqual(invs[0]["cgst_amount"], 180.0)
            self.assertEqual(invs[0]["sgst_amount"], 180.0)
            self.assertEqual(invs[0]["total_amount"], 2360.0)

    def test_cancelled_and_failed_payments_never_grant_credits_or_plan(self):
        mock_client = MagicMock()
        mock_client.order.create.side_effect = [
            {"id": "order_top_cancel_1", "amount": 50000, "currency": "INR"},
            {"id": "order_top_fail_2", "amount": 50000, "currency": "INR"},
            {"id": "order_sub_cancel_3", "amount": 118000, "currency": "INR"},
        ]
        prov = self._mock_razorpay_env(mock_client)
        client = TestClient(app)

        with patch("app.services.wallet.get_payment_provider", return_value=prov), patch(
            "app.services.usage.get_payment_provider", return_value=prov
        ), patch("app.saas_api.get_payment_provider", return_value=prov):
            # 1. Credit top-up cancelled by user closing modal
            t1 = client.post("/api/wallet/topup", headers=self.hdr_a, json={"package_id": "pack_500"}).json()
            c1 = client.post(
                "/api/payments/razorpay/cancel",
                headers=self.hdr_a,
                json={"razorpay_order_id": t1["order_id"], "status": "cancelled", "reason": "Dismissed"},
            )
            self.assertEqual(c1.status_code, 200)
            self.assertEqual(c1.json()["status"], "cancelled")
            self.assertFalse(c1.json()["credited"])

            # 2. Credit top-up failed via Razorpay payment.failed webhook
            t2 = client.post("/api/wallet/topup", headers=self.hdr_a, json={"package_id": "pack_500"}).json()
            fail_wh = json.dumps({
                "event": "payment.failed",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_failed_top_2",
                            "order_id": t2["order_id"],
                            "error_description": "Insufficient funds",
                            "notes": {"transaction_id": t2["transaction_id"], "purpose": "wallet_topup"},
                        }
                    }
                },
            }).encode("utf-8")
            wh_sig = hmac.new(b"rzp_wh_secret_test", fail_wh, hashlib.sha256).hexdigest()
            r_fwh = client.post(
                "/api/subscriptions/webhook/razorpay",
                content=fail_wh,
                headers={"Content-Type": "application/json", "X-Razorpay-Signature": wh_sig},
            )
            self.assertEqual(r_fwh.status_code, 200)
            self.assertEqual(r_fwh.json()["status"], "failed")
            self.assertEqual(client.get("/api/wallet", headers=self.hdr_a).json()["balance_credits"], 0)

            # 3. Subscription checkout dismissed by user -> clears pending_plan_id and stays Free
            s3 = client.post(
                "/api/payments/checkout",
                headers=self.hdr_a,
                json={"plan_id": "starter", "billing_cycle": "monthly"},
            ).json()
            c3 = client.post(
                "/api/payments/razorpay/cancel",
                headers=self.hdr_a,
                json={"razorpay_order_id": s3["order_id"], "status": "cancelled"},
            )
            self.assertEqual(c3.status_code, 200)
            self.assertEqual(c3.json()["status"], "cancelled")
            sub_after = client.get("/api/subscription", headers=self.hdr_a).json()["subscription"]
            self.assertEqual(sub_after["plan_id"], "free")
            self.assertEqual(sub_after["pending_plan_id"], "")
            self.assertEqual(len(client.get("/api/invoices", headers=self.hdr_a).json()["invoices"]), 0)


if __name__ == "__main__":
    unittest.main()
