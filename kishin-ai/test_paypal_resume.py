"""Read-only recovery of existing PayPal approval intents."""

import unittest
from unittest.mock import Mock, patch

import live_checkout_service as service
from test_live_checkout import O, receipt


class Resume(unittest.TestCase):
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
            "paypal_funding_source": "paypal",
        }
        self.data = receipt()
        self.data.update(
            status="CREATED",
            intent="CAPTURE",
            links=[
                {
                    "rel": "payer-action",
                    "href": "https://www.paypal.com/checkoutnow?token=ORDER123",
                }
            ],
        )
        self.data["purchase_units"][0]["payments"] = {}
        self.rpc = Mock(return_value=25)
        env = patch.dict(
            service.os.environ, {"PAYPAL_LIVE_MERCHANT_ID": O.merchant_id}, clear=True
        )
        env.start()
        self.addCleanup(env.stop)

    def test_existing_approval_is_returned_without_create_capture_or_database_mutation(
        self,
    ):
        with (
            patch.object(service.provider, "request", return_value=self.data) as get,
            patch.object(service, "release_ready", return_value=True),
            patch.object(service.provider, "create_order") as create,
            patch.object(service.provider, "capture_order") as charge,
        ):
            result = service.resume(
                O.user_id, O.reference, self.row, self.rpc, allow_approval=True
            )
        self.assertEqual(result["state"], "approval")
        self.assertEqual(result["order"], O.reference)
        get.assert_called_once_with("/v2/checkout/orders/" + O.order_id)
        create.assert_not_called()
        charge.assert_not_called()
        self.rpc.assert_not_called()

    def test_paused_or_unapproved_venmo_cannot_expose_approval_link(self):
        with (
            patch.object(service.provider, "request", return_value=self.data),
            patch.object(service, "release_ready", return_value=True),
        ):
            self.assertEqual(
                service.resume(O.user_id, O.reference, self.row, self.rpc)["state"],
                "paused",
            )
            self.row["paypal_funding_source"] = "venmo"
            result = service.resume(
                O.user_id, O.reference, self.row, self.rpc, allow_approval=True
            )
            self.assertEqual(result, {"order": O.reference, "state": "paused"})
        self.rpc.assert_not_called()

    def test_approved_does_not_initiate_capture(self):
        self.data["status"] = "APPROVED"
        with (
            patch.object(service.provider, "request", return_value=self.data),
            patch.object(service, "release_ready", return_value=True),
            patch.object(service.provider, "capture_order") as charge,
        ):
            self.assertEqual(
                service.resume(
                    O.user_id, O.reference, self.row, self.rpc, allow_approval=True
                )["state"],
                "approved",
            )
            charge.assert_not_called()
        self.rpc.assert_not_called()

    def test_only_verified_voided_uncaptured_order_can_be_retired(self):
        self.data["status"] = "VOIDED"
        self.rpc.return_value = {"order": O.reference, "closed_unpaid": True}
        with patch.object(service.provider, "request", return_value=self.data):
            self.assertEqual(
                service.resume(O.user_id, O.reference, self.row, self.rpc),
                {
                    "order": O.reference,
                    "state": "voided",
                    "safe_to_retry": True,
                },
            )
            self.row.update(status="verified", capture_id="CAPTURE123")
            with self.assertRaises(ValueError):
                service.resume(O.user_id, O.reference, self.row, self.rpc)
        self.rpc.assert_called_once_with(
            "kishin_close_unpaid_order",
            {
                "p_order": O.reference,
                "p_provider_order": O.order_id,
                "p_terminal": "paypal_voided",
            },
        )

    def test_voided_order_without_matching_database_confirmation_cannot_unlock_retry(
        self,
    ):
        self.data["status"] = "VOIDED"
        self.rpc.return_value = {"order": O.user_id, "closed_unpaid": True}
        with (
            patch.object(service.provider, "request", return_value=self.data),
            self.assertRaisesRegex(RuntimeError, "confirmation is pending"),
        ):
            service.resume(O.user_id, O.reference, self.row, self.rpc)

    def test_unbound_order_and_unknown_status_never_authorize_retry(self):
        with patch.object(service.provider, "request") as get:
            result = service.resume(
                O.user_id,
                O.reference,
                {**self.row, "provider_order_id": None},
                self.rpc,
            )
            self.assertEqual(result, {"order": O.reference, "state": "unresolved"})
            get.assert_not_called()
        self.data["status"] = "UNKNOWN"
        with (
            patch.object(service.provider, "request", return_value=self.data),
            self.assertRaises(RuntimeError),
        ):
            service.resume(O.user_id, O.reference, self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_foreign_account_is_rejected_before_provider_lookup(self):
        with (
            patch.object(service.provider, "request") as get,
            self.assertRaises(ValueError),
        ):
            service.resume(O.reference, O.reference, self.row, self.rpc)
        get.assert_not_called()
        self.rpc.assert_not_called()

    def test_binding_amount_seller_and_redirect_mismatches_fail_closed(self):
        for change in ("id", "amount", "merchant", "reference", "url"):
            with self.subTest(change=change):
                data = receipt()
                data.update(
                    status="CREATED", intent="CAPTURE", links=self.data["links"]
                )
                unit = data["purchase_units"][0]
                unit["payments"] = {}
                if change == "id":
                    data["id"] = "OTHER"
                elif change == "amount":
                    unit["amount"]["value"] = "0.01"
                elif change == "merchant":
                    unit["payee"]["merchant_id"] = "OTHER"
                elif change == "reference":
                    unit["custom_id"] = O.user_id
                else:
                    data["links"] = [
                        {
                            "rel": "payer-action",
                            "href": "https://www.paypal.com.evil.invalid/",
                        }
                    ]
                with (
                    patch.object(service.provider, "request", return_value=data),
                    patch.object(service, "release_ready", return_value=True),
                    self.assertRaises((ValueError, RuntimeError)),
                ):
                    service.resume(
                        O.user_id, O.reference, self.row, self.rpc, allow_approval=True
                    )
        self.rpc.assert_not_called()

    def test_completed_payment_recovery_while_paused_never_captures(self):
        with (
            patch.object(service.provider, "request", return_value=receipt()),
            patch.object(service.provider, "capture_order") as charge,
        ):
            result = service.resume(O.user_id, O.reference, self.row, self.rpc)
        self.assertEqual(
            result, {"order": O.reference, "state": "completed", "live_balance": 25}
        )
        self.assertEqual(self.rpc.call_args.args[0], "kishin_live_settle")
        charge.assert_not_called()

    def test_revoked_venmo_approval_blocks_new_capture_but_not_verification(self):
        self.row["paypal_funding_source"] = "venmo"
        self.data["status"] = "APPROVED"
        with (
            patch.object(service.provider, "request", return_value=self.data),
            patch.object(service, "release_ready", return_value=True),
            patch.object(service.provider, "capture_order") as charge,
        ):
            with self.assertRaises(RuntimeError):
                service.capture(O.user_id, O.reference, self.row, self.rpc)
            charge.assert_not_called()
        self.rpc.assert_not_called()
        with (
            patch.object(service.provider, "request", return_value=receipt()),
            patch.object(service, "release_ready", return_value=True),
            patch.object(service.provider, "capture_order") as charge,
        ):
            self.assertEqual(
                service.capture(O.user_id, O.reference, self.row, self.rpc), 25
            )
            charge.assert_not_called()
