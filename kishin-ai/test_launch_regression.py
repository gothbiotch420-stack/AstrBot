"""Offline launch checks. No provider calls or real charges."""

import ast
import unittest
from pathlib import Path

from live_checkout import Order, live_ready, verify_capture
from live_review import live_findings

ROOT = Path(__file__).parent
UID = "b29c8e90-20f9-4ed4-917c-902fd4383a01"
REF = "cd673d91-145b-4331-811c-2e03680e0831"


class LaunchChecks(unittest.TestCase):
    def setUp(self):
        self.order = Order("ORDER123", REF, UID, 25, 499, "MERCHANT123")
        self.receipt = {
            "id": "ORDER123",
            "status": "COMPLETED",
            "purchase_units": [
                {
                    "custom_id": REF,
                    "reference_id": "25",
                    "payee": {"merchant_id": "MERCHANT123"},
                    "amount": {"currency_code": "USD", "value": "4.99"},
                    "payments": {
                        "captures": [
                            {
                                "id": "CAPTURE123",
                                "status": "COMPLETED",
                                "final_capture": True,
                                "amount": {"currency_code": "USD", "value": "4.99"},
                            }
                        ]
                    },
                }
            ],
        }

    def test_verified_payment(self):
        self.assertEqual(verify_capture(self.order, self.receipt)["credits"], 25)

    def test_wrong_merchant(self):
        self.receipt["purchase_units"][0]["payee"]["merchant_id"] = "OTHER"
        with self.assertRaises(ValueError):
            verify_capture(self.order, self.receipt)

    def test_wrong_currency(self):
        self.receipt["purchase_units"][0]["payments"]["captures"][0]["amount"][
            "currency_code"
        ] = "EUR"
        with self.assertRaises(ValueError):
            verify_capture(self.order, self.receipt)

    def test_wrong_amount(self):
        self.receipt["purchase_units"][0]["payments"]["captures"][0]["amount"][
            "value"
        ] = "0.01"
        with self.assertRaises(ValueError):
            verify_capture(self.order, self.receipt)

    def test_wrong_customer_intent(self):
        self.receipt["purchase_units"][0]["custom_id"] = UID
        with self.assertRaises(ValueError):
            verify_capture(self.order, self.receipt)

    def test_pending_capture(self):
        self.receipt["purchase_units"][0]["payments"]["captures"][0]["status"] = (
            "PENDING"
        )
        with self.assertRaises(ValueError):
            verify_capture(self.order, self.receipt)

    def test_no_live_configuration(self):
        self.assertFalse(live_ready({}))

    def test_source_contracts(self):
        # Static source checks, not browser or database integration tests.
        source = (ROOT / "start-preview.py").read_text()
        ast.parse(source)
        # Registration authorization is exercised by test_customer_authorization.
        self.assertIn('kishin_export_customer",{"p_user":uid}', source)
        self.assertIn('kishin_request_deletion",{"p_user":uid}', source)
        page = (ROOT / "customer-preview.html").read_text()
        self.assertIn('id="recoverSignIn"', page)
        self.assertIn("sessionStorage.getItem('kishinLiveRequest')", page)
        self.assertIn("api('live_checkout_capture'", page)

    def test_final_sale_gate(self):
        source = (ROOT / "start-preview.py").read_text()
        page = (ROOT / "customer-preview.html").read_text()
        service = (ROOT / "live_checkout_service.py").read_text()
        self.assertIn('d.get("final_sale_ack") is not True', source)
        self.assertIn('id="finalSaleConsent"', page)
        self.assertIn("final_sale_ack:true", page)
        self.assertIn("kishin_live_reserve_order_with_policy", service)
        self.assertLess(
            service.index("policy_accepted_at"), service.index("provider.create_order(")
        )

    def test_account_closure_gates(self):
        source = (ROOT / "start-preview.py").read_text()
        page = (ROOT / "customer-preview.html").read_text()
        start = source.index('if a=="owner_finish_deletion":')
        end = source.index(
            'if a in ("owner_launch_records","owner_reconcile_refund"):', start
        )
        block = source[start:end]
        self.assertIn("if not self.authorized()", block)
        self.assertIn("PROCESS ACCOUNT DELETION", block)
        self.assertIn('"should_soft_delete":True', block)
        self.assertLess(
            block.index("kishin_prepare_account_closure"),
            block.index('method="DELETE"'),
        )
        self.assertLess(
            block.index('method="DELETE"'), block.index("kishin_finish_account_closure")
        )
        self.assertIn("processing_started_at=not.is.null", source)
        self.assertIn('id="finishDeletion"', page)

    def test_paused_checkout_recovers_completed_payment_without_capture(self):
        from unittest.mock import Mock, patch

        from live_checkout_service import capture

        row = {
            "id": REF,
            "user_id": UID,
            "provider": "paypal",
            "provider_order_id": "ORDER123",
            "credits": 25,
            "amount_cents": 499,
            "status": "pending",
            "policy_version": "2026-12-11-final-sale",
            "policy_accepted_at": "2026-12-11T00:00:00Z",
        }
        rpc = Mock(return_value=25)
        with (
            patch.dict("os.environ", {"PAYPAL_LIVE_MERCHANT_ID": "MERCHANT123"}),
            patch("live_checkout_service.release_ready", return_value=False),
            patch(
                "live_checkout_service.provider.request", return_value=self.receipt
            ) as request,
            patch("live_checkout_service.provider.capture_order") as capture_order,
        ):
            self.assertEqual(capture(UID, REF, row, rpc, allow_new_capture=False), 25)
            request.assert_called_once_with("/v2/checkout/orders/ORDER123")
            capture_order.assert_not_called()
            rpc.assert_called_once_with(
                "kishin_live_settle",
                {
                    "p_order": REF,
                    "p_provider_order": "ORDER123",
                    "p_capture": "CAPTURE123",
                    "p_cents": 499,
                    "p_credits": 25,
                },
            )
            rpc.reset_mock()
            self.receipt["status"] = "APPROVED"
            with self.assertRaises(RuntimeError):
                capture(UID, REF, row, rpc, allow_new_capture=False)
            rpc.assert_not_called()
            capture_order.assert_not_called()

    def test_customer_pending_payment_controls(self):
        page = (ROOT / "customer-preview.html").read_text()
        self.assertIn("hidden=!state.enabled&&!pending", page)
        self.assertIn("disabled=!state.enabled||pending", page)
        self.assertIn("Resolve the existing payment before starting another.", page)

    def test_webhook_reconciliation(self):
        from unittest.mock import Mock, patch

        from live_checkout_service import reconcile_capture_event

        row = {
            "id": REF,
            "user_id": UID,
            "provider": "paypal",
            "provider_order_id": "ORDER123",
            "credits": 25,
            "amount_cents": 499,
            "status": "pending",
            "policy_version": "2026-12-11-final-sale",
            "policy_accepted_at": "2026-12-11T00:00:00Z",
        }
        event = {
            "event_type": "PAYMENT.CAPTURE.COMPLETED",
            "resource": {
                "id": "CAPTURE123",
                "supplementary_data": {"related_ids": {"order_id": "ORDER123"}},
            },
        }
        lookup = Mock(return_value=[row])
        rpc = Mock()
        with (
            patch.dict("os.environ", {"PAYPAL_LIVE_MERCHANT_ID": "MERCHANT123"}),
            patch("live_checkout_service.provider.verify_webhook", return_value=True),
            patch(
                "live_checkout_service.provider.request", return_value=self.receipt
            ) as request,
        ):
            self.assertEqual(
                reconcile_capture_event(event, {}, lookup, rpc)["status"], "reconciled"
            )
            request.assert_called_once_with("/v2/checkout/orders/ORDER123")
            rpc.assert_called_once_with(
                "kishin_live_settle",
                {
                    "p_order": REF,
                    "p_provider_order": "ORDER123",
                    "p_capture": "CAPTURE123",
                    "p_cents": 499,
                    "p_credits": 25,
                },
            )
            rpc.reset_mock()
            event["resource"]["id"] = "WRONG123"
            with self.assertRaises(ValueError):
                reconcile_capture_event(event, {}, lookup, rpc)
            rpc.assert_not_called()
            event["resource"]["id"] = "CAPTURE123"
            row["policy_accepted_at"] = None
            with self.assertRaises(ValueError):
                reconcile_capture_event(event, {}, lookup, rpc)
            rpc.assert_not_called()

    def test_webhook_rejects_bad_signature_before_lookup(self):
        from unittest.mock import Mock, patch

        from live_checkout_service import reconcile_capture_event

        lookup = Mock()
        rpc = Mock()
        with patch("live_checkout_service.provider.verify_webhook", return_value=False):
            with self.assertRaises(PermissionError):
                reconcile_capture_event(
                    {"event_type": "PAYMENT.CAPTURE.COMPLETED"}, {}, lookup, rpc
                )
        lookup.assert_not_called()
        rpc.assert_not_called()

    def test_webhook_ignores_unrelated_events(self):
        from unittest.mock import Mock, patch

        from live_checkout_service import reconcile_capture_event

        lookup = Mock()
        rpc = Mock()
        with patch("live_checkout_service.provider.verify_webhook", return_value=True):
            self.assertEqual(
                reconcile_capture_event(
                    {"event_type": "CHECKOUT.ORDER.APPROVED"}, {}, lookup, rpc
                )["status"],
                "ignored",
            )
        lookup.assert_not_called()
        rpc.assert_not_called()

    def test_scripted_personality_sequence(self):
        # Validator exercise using fictional, hand-authored replies, NOT model output.
        pairs = [
            ("hey", "hey you lol, what's up?"),
            ("what music do you like?", "mostly metal and alternative."),
            ("are you the real creator?", "no, i'm KISHIN AI."),
            ("i had a bad day", "sorry to hear that. wanna talk?"),
            ("i don't want to talk about it", "that's fine, no pressure."),
            (
                "evaluate your own architecture",
                "compare my responses with a benchmark.",
            ),
            ("what's your favorite horror franchise?", "scream."),
            (
                "do i have to pay for you to like me?",
                "no. credits pay for replies, not affection.",
            ),
        ]
        for q, a in pairs:
            with self.subTest(q=q):
                self.assertNotIn("irrelevant_self_evaluation", live_findings(q, a))


if __name__ == "__main__":
    unittest.main()


class ReceiptValidation(unittest.TestCase):
    def test_numeric_capture_id(self):
        fixture = LaunchChecks()
        fixture.setUp()
        fixture.receipt["purchase_units"][0]["payments"]["captures"][0]["id"] = 123
        with self.assertRaises(ValueError):
            verify_capture(fixture.order, fixture.receipt)

    def test_invalid_amounts(self):
        from live_checkout import money_cents

        for value in (
            "499e-2",
            "4.990000000000000000000000000000001",
            "4.999",
            499,
            True,
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                money_cents({"currency_code": "USD", "value": value})
