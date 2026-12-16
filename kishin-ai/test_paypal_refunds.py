"""Synthetic refund snapshots; no provider transport or production data."""

import copy
import unittest
from unittest.mock import Mock, patch

import live_checkout_service as service
import paypal_refunds as refunds
from live_checkout import verify_capture
from test_live_checkout import O, receipt


class Refunds(unittest.TestCase):
    def setUp(self):
        self.row = {
            "id": O.reference,
            "user_id": O.user_id,
            "provider": "paypal",
            "provider_order_id": O.order_id,
            "provider_merchant_id": O.merchant_id,
            "credits": 25,
            "amount_cents": 499,
            "capture_id": None,
            "status": "pending",
            "policy_version": "2026-12-11-final-sale",
            "policy_accepted_at": "2026-12-15T00:00:00Z",
        }
        self.data = receipt()
        self.payments = self.data["purchase_units"][0]["payments"]
        self.payments["captures"][0]["status"] = "PARTIALLY_REFUNDED"
        self.payments["refunds"] = [
            {
                "id": "REFUND1",
                "status": "COMPLETED",
                "amount": {"currency_code": "USD", "value": "1.00"},
            },
            {
                "id": "REFUND2",
                "status": "COMPLETED",
                "amount": {"currency_code": "USD", "value": "1.00"},
            },
        ]
        self.receipts = {
            x["id"]: {
                **copy.deepcopy(x),
                "links": [
                    {
                        "rel": "up",
                        "method": "GET",
                        "href": "https://api-m.paypal.com/v2/payments/captures/CAPTURE123",
                    }
                ],
                "seller_payable_breakdown": {
                    "total_refunded_amount": {"currency_code": "USD", "value": "2.00"}
                },
            }
            for x in self.payments["refunds"]
        }
        environment = patch.dict(
            refunds.os.environ, {"PAYPAL_LIVE_MERCHANT_ID": O.merchant_id}, clear=True
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.rpc = Mock(return_value={"live_balance": 15, "refund_reconciled": True})

    def get(self, path):
        if path == "/v2/checkout/orders/" + O.order_id:
            return copy.deepcopy(self.data)
        if path == "/v2/payments/captures/CAPTURE123":
            return {
                "id": "CAPTURE123",
                "supplementary_data": {"related_ids": {"order_id": O.order_id}},
            }
        return copy.deepcopy(self.receipts[path.rsplit("/", 1)[1]])

    def test_partial_snapshot_uses_one_atomic_call_even_before_settlement(self):
        with patch.object(refunds.provider, "request", side_effect=self.get) as get:
            self.assertEqual(
                refunds.reconcile(self.row, self.rpc, "REFUND2")["live_balance"], 15
            )
        self.assertEqual(get.call_count, 3)
        self.rpc.assert_called_once_with(
            "kishin_paypal_reconcile_refunds",
            {
                "p_order": O.reference,
                "p_provider_order": O.order_id,
                "p_capture": "CAPTURE123",
                "p_refunds": [
                    {"refund_id": "REFUND1", "amount_cents": 100},
                    {"refund_id": "REFUND2", "amount_cents": 100},
                ],
            },
        )

    def test_refunded_capture_remains_ineligible_for_ordinary_settlement(self):
        with self.assertRaises(ValueError):
            verify_capture(O, self.data)

    def test_failed_or_missing_receipts_never_change_credits(self):
        for change in (
            "pending",
            "amount",
            "missing_total",
            "missing_receipt",
            "wrong_merchant",
            "wrong_capture",
        ):
            with self.subTest(change=change):
                original_data, original_receipts = (
                    copy.deepcopy(self.data),
                    copy.deepcopy(self.receipts),
                )
                if change == "pending":
                    self.receipts["REFUND2"]["status"] = "PENDING"
                elif change == "amount":
                    self.receipts["REFUND2"]["amount"]["value"] = "0.99"
                elif change == "missing_total":
                    for r in self.receipts.values():
                        r.pop("seller_payable_breakdown")
                elif change == "missing_receipt":
                    self.payments["refunds"].pop()
                elif change == "wrong_merchant":
                    self.data["purchase_units"][0]["payee"]["merchant_id"] = "OTHER"
                elif change == "wrong_capture":
                    self.row["capture_id"] = "OTHER"
                with (
                    patch.object(refunds.provider, "request", side_effect=self.get),
                    self.assertRaises((ValueError, RuntimeError)),
                ):
                    refunds.reconcile(self.row, self.rpc, "REFUND2")
                self.rpc.assert_not_called()
                self.data, self.receipts = original_data, original_receipts
                self.payments = self.data["purchase_units"][0]["payments"]
                self.row["capture_id"] = None

    def test_duplicate_and_unsafe_receipt_links_are_rejected(self):
        self.payments["refunds"].append(copy.deepcopy(self.payments["refunds"][0]))
        with (
            patch.object(refunds.provider, "request", side_effect=self.get),
            self.assertRaises(ValueError),
        ):
            refunds.reconcile(self.row, self.rpc)
        self.payments["refunds"].pop()
        for href in (
            "https://evil.invalid/v2/payments/captures/CAPTURE123",
            "https://api-m.paypal.com:444/v2/payments/captures/CAPTURE123",
            "https://u:p@api-m.paypal.com/v2/payments/captures/CAPTURE123",
        ):
            self.receipts["REFUND1"]["links"][0]["href"] = href
            with (
                patch.object(refunds.provider, "request", side_effect=self.get),
                self.assertRaises(ValueError),
            ):
                refunds.reconcile(self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_full_refund_requires_full_package_snapshot(self):
        self.payments["captures"][0]["status"] = "REFUNDED"
        with (
            patch.object(refunds.provider, "request", side_effect=self.get),
            self.assertRaises(RuntimeError),
        ):
            refunds.reconcile(self.row, self.rpc)
        self.payments["refunds"][1]["amount"]["value"] = "3.99"
        self.receipts["REFUND2"]["amount"]["value"] = "3.99"
        self.receipts["REFUND2"]["seller_payable_breakdown"]["total_refunded_amount"][
            "value"
        ] = "4.99"
        with patch.object(refunds.provider, "request", side_effect=self.get):
            refunds.reconcile(self.row, self.rpc)
        self.rpc.assert_called_once()

    def test_signed_refund_event_reconciles_without_charging(self):
        event = {
            "event_type": "PAYMENT.CAPTURE.REFUNDED",
            "resource": {"id": "REFUND2", "links": self.receipts["REFUND2"]["links"]},
        }
        lookup = Mock(return_value=[self.row])
        with (
            patch.object(service.provider, "verify_webhook", return_value=True),
            patch.object(service.provider, "request", side_effect=self.get),
            patch.object(service.provider, "capture_order") as charge,
        ):
            result = service.reconcile_capture_event(event, {}, lookup, self.rpc)
            self.assertEqual(result["status"], "refund_reconciled")
            charge.assert_not_called()
        lookup.assert_called_once_with(O.order_id)
        self.rpc.assert_called_once()

    def test_unsigned_refund_event_cannot_lookup_or_contact_provider(self):
        with (
            patch.object(service.provider, "verify_webhook", return_value=False),
            patch.object(service.provider, "request") as get,
        ):
            lookup = Mock()
            with self.assertRaises(PermissionError):
                service.reconcile_capture_event(
                    {"event_type": "PAYMENT.CAPTURE.REFUNDED"}, {}, lookup, self.rpc
                )
            lookup.assert_not_called()
            get.assert_not_called()
        self.rpc.assert_not_called()

    def test_delayed_completion_reconciles_refunds_instead_of_settling(self):
        event = {
            "event_type": "PAYMENT.CAPTURE.COMPLETED",
            "resource": {
                "id": "CAPTURE123",
                "supplementary_data": {"related_ids": {"order_id": O.order_id}},
            },
        }
        with (
            patch.object(service.provider, "verify_webhook", return_value=True),
            patch.object(service.provider, "request", side_effect=self.get),
        ):
            result = service.reconcile_capture_event(
                event, {}, Mock(return_value=[self.row]), self.rpc
            )
        self.assertEqual(result["status"], "refund_reconciled")
        self.assertEqual(self.rpc.call_args.args[0], "kishin_paypal_reconcile_refunds")

    def test_customer_recovery_while_paused_is_read_only(self):
        with (
            patch.object(service.provider, "request", side_effect=self.get),
            patch.object(service.provider, "capture_order") as charge,
        ):
            self.assertEqual(
                service.capture(
                    O.user_id, O.reference, self.row, self.rpc, allow_new_capture=False
                ),
                15,
            )
            charge.assert_not_called()

    def test_refund_transport_never_accepts_post(self):
        env = dict.fromkeys(
            (
                "PAYPAL_LIVE_CLIENT_ID",
                "PAYPAL_LIVE_CLIENT_SECRET",
                "PAYPAL_LIVE_MERCHANT_ID",
                "PAYPAL_LIVE_WEBHOOK_ID",
                "KISHIN_LIVE_CHECKOUT",
                "KISHIN_MERCHANT_APPROVED",
                "KISHIN_CAPACITY_APPROVED",
                "KISHIN_REFUND_POLICY_APPROVED",
            ),
            "yes",
        )
        with (
            patch.dict(refunds.os.environ, env),
            patch.object(refunds.provider.urllib.request, "urlopen") as network,
        ):
            with self.assertRaises(ValueError):
                refunds.provider.request("/v2/payments/refunds/REFUND1", "POST", {})
            network.assert_not_called()

    def test_completed_webhook_recovers_lost_binding_after_full_verification(self):
        self.row["provider_order_id"] = None
        event = {
            "event_type": "PAYMENT.CAPTURE.COMPLETED",
            "resource": {
                "id": "CAPTURE123",
                "supplementary_data": {"related_ids": {"order_id": O.order_id}},
            },
        }
        references = Mock(return_value=[self.row])
        with (
            patch.object(service.provider, "verify_webhook", return_value=True),
            patch.object(service.provider, "request", return_value=receipt()) as get,
            patch.object(service.provider, "capture_order") as charge,
        ):
            result = service.reconcile_capture_event(
                event, {}, Mock(return_value=[]), self.rpc, references
            )
        self.assertEqual(result["status"], "reconciled")
        references.assert_called_once_with(O.reference)
        get.assert_called_once_with("/v2/checkout/orders/" + O.order_id)
        self.assertEqual(
            [call.args[0] for call in self.rpc.call_args_list],
            ["kishin_live_bind_order", "kishin_live_settle"],
        )
        charge.assert_not_called()

    def test_missing_local_intent_requests_retry_without_creating_any_order(self):
        event = {
            "event_type": "PAYMENT.CAPTURE.COMPLETED",
            "resource": {
                "id": "CAPTURE123",
                "supplementary_data": {"related_ids": {"order_id": O.order_id}},
            },
        }
        with (
            patch.object(service.provider, "verify_webhook", return_value=True),
            patch.object(service.provider, "request", return_value=receipt()),
            patch.object(service.provider, "create_order") as create,
        ):
            with self.assertRaisesRegex(RuntimeError, "must retry"):
                service.reconcile_capture_event(
                    event, {}, Mock(return_value=[]), self.rpc, Mock(return_value=[])
                )
            create.assert_not_called()
        self.rpc.assert_not_called()

    def test_foreign_reference_amount_or_seller_cannot_bind_a_lost_payment(self):
        self.row["provider_order_id"] = None
        event = {
            "event_type": "PAYMENT.CAPTURE.COMPLETED",
            "resource": {
                "id": "CAPTURE123",
                "supplementary_data": {"related_ids": {"order_id": O.order_id}},
            },
        }
        for field in ("reference", "amount", "merchant", "capture"):
            data = receipt()
            if field == "reference":
                data["purchase_units"][0]["custom_id"] = O.user_id
            elif field == "amount":
                data["purchase_units"][0]["amount"]["value"] = "0.01"
            elif field == "merchant":
                data["purchase_units"][0]["payee"]["merchant_id"] = "OTHER"
            else:
                data["purchase_units"][0]["payments"]["captures"][0]["id"] = "OTHER"
            with (
                self.subTest(field=field),
                patch.object(service.provider, "verify_webhook", return_value=True),
                patch.object(service.provider, "request", return_value=data),
                self.assertRaises(ValueError),
            ):
                service.reconcile_capture_event(
                    event,
                    {},
                    Mock(return_value=[]),
                    self.rpc,
                    Mock(return_value=[self.row]),
                )
            self.rpc.assert_not_called()

    def test_refund_webhook_recovers_lost_binding_before_atomic_refund_batch(self):
        self.row["provider_order_id"] = None
        event = {
            "event_type": "PAYMENT.CAPTURE.REFUNDED",
            "resource": {"id": "REFUND2", "links": self.receipts["REFUND2"]["links"]},
        }
        with (
            patch.object(service.provider, "verify_webhook", return_value=True),
            patch.object(service.provider, "request", side_effect=self.get),
            patch.object(service.provider, "capture_order") as charge,
        ):
            result = service.reconcile_capture_event(
                event,
                {},
                Mock(return_value=[]),
                self.rpc,
                Mock(return_value=[self.row]),
            )
        self.assertEqual(result["status"], "refund_reconciled")
        self.assertEqual(
            [call.args[0] for call in self.rpc.call_args_list],
            ["kishin_live_bind_order", "kishin_paypal_reconcile_refunds"],
        )
        charge.assert_not_called()

    def test_invalid_refund_does_not_even_bind_a_lost_payment(self):
        self.row["provider_order_id"] = None
        self.receipts["REFUND2"]["amount"]["value"] = "0.99"
        with (
            patch.object(service.provider, "request", side_effect=self.get),
            self.assertRaises(RuntimeError),
        ):
            refunds.reconcile(
                self.row,
                self.rpc,
                expected_refund="REFUND2",
                provider_order_id=O.order_id,
            )
        self.rpc.assert_not_called()
