import unittest
from unittest.mock import Mock, patch

import live_checkout_service as svc

UID = "11111111-1111-4111-8111-111111111111"
REQ = "22222222-2222-4222-8222-222222222222"
ROW = {
    "id": REQ,
    "provider": "paypal",
    "user_id": UID,
    "credits": 25,
    "amount_cents": 499,
    "status": "pending",
    "provider_order_id": None,
    "policy_version": "2026-12-11-final-sale",
    "policy_accepted_at": "2026-12-14T00:00:00Z",
    "provider_merchant_id": "MERCHANT123",
    "paypal_funding_source": "paypal",
}


class Flow(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(
            svc.os.environ, {"PAYPAL_LIVE_MERCHANT_ID": "MERCHANT123"}, clear=True
        )
        environment.start()
        self.addCleanup(environment.stop)

    def test_default_closed(self):
        with (
            patch.dict(svc.os.environ, {}, clear=True),
            patch.object(svc.provider, "create_order") as create,
        ):
            with self.assertRaises(RuntimeError):
                svc.create(UID, REQ, 25, Mock())
            create.assert_not_called()

    def test_square_intent_cannot_start_paypal_payment(self):
        row = {**ROW, "provider": "square"}
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(svc.provider, "create_order") as create,
        ):
            with self.assertRaises(ValueError):
                svc.create(UID, REQ, 25, Mock(return_value=row))
            create.assert_not_called()

    def test_missing_policy_blocks_provider(self):
        row = {**ROW, "policy_accepted_at": None}
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(svc.provider, "create_order") as create,
        ):
            with self.assertRaisesRegex(RuntimeError, "Policy acceptance"):
                svc.create(UID, REQ, 25, Mock(return_value=row))
            create.assert_not_called()

    def test_order_bound_before_redirect(self):
        rpc = Mock(side_effect=[ROW, True, ROW])
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(
                svc.provider,
                "create_order",
                return_value={
                    "id": "ORDER123",
                    "links": [
                        {
                            "rel": "approve",
                            "href": "https://www.paypal.com/checkoutnow?token=ORDER123",
                        }
                    ],
                },
            ),
        ):
            self.assertEqual(svc.create(UID, REQ, 25, rpc)["order"], REQ)
            self.assertEqual(rpc.call_args_list[-1].args[0], "kishin_live_bind_order")

    def test_cross_account_capture_rejected(self):
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(svc.provider, "capture_order") as cap,
        ):
            with self.assertRaises(ValueError):
                svc.capture(
                    UID,
                    REQ,
                    {**ROW, "user_id": REQ, "provider_order_id": "ORDER123"},
                    Mock(),
                )
            cap.assert_not_called()

    def test_resumed_order_must_match_the_stored_provider_identifier(self):
        for stored_id, response in (
            ("../invalid", {}),
            ("ORDER123", {"id": "OTHER123"}),
        ):
            rpc = Mock(return_value={**ROW, "provider_order_id": stored_id})
            with (
                patch.object(svc, "release_ready", return_value=True),
                patch.object(svc.provider, "request", return_value=response) as get,
                patch.object(svc.provider, "create_order") as create,
            ):
                with self.assertRaises(ValueError):
                    svc.create(UID, REQ, 25, rpc)
                create.assert_not_called()
                self.assertEqual(rpc.call_count, 1)
                if stored_id == "../invalid":
                    get.assert_not_called()

    def test_venmo_requires_approval_before_reserving_or_creating(self):
        rpc = Mock()
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(svc.provider, "create_order") as create,
        ):
            with self.assertRaisesRegex(RuntimeError, "Venmo"):
                svc.create(UID, REQ, 25, rpc, "venmo")
            rpc.assert_not_called()
            create.assert_not_called()

    def test_mismatched_funding_or_merchant_cannot_create_provider_order(self):
        for changes in (
            {"paypal_funding_source": "venmo"},
            {"provider_merchant_id": "OTHER"},
        ):
            with (
                patch.object(svc, "release_ready", return_value=True),
                patch.object(svc.provider, "create_order") as create,
            ):
                with self.assertRaises(ValueError):
                    svc.create(UID, REQ, 25, Mock(return_value={**ROW, **changes}))
                create.assert_not_called()

    def test_venmo_choice_and_policy_are_reserved_before_provider_creation(self):
        row = {**ROW, "paypal_funding_source": "venmo"}
        rpc = Mock(side_effect=[row, True, row])
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.dict(svc.os.environ, {"KISHIN_VENMO_APPROVED": "yes"}),
            patch.object(
                svc.provider,
                "create_order",
                return_value={
                    "id": "ORDER123",
                    "links": [
                        {
                            "rel": "payer-action",
                            "href": "https://www.paypal.com/checkoutnow?token=ORDER123",
                        }
                    ],
                },
            ) as create,
        ):
            svc.create(UID, REQ, 25, rpc, "venmo")
            reserved = rpc.call_args_list[0].args
            self.assertEqual(reserved[0], "kishin_paypal_reserve_order")
            self.assertEqual(reserved[1]["p_funding"], "venmo")
            self.assertEqual(reserved[1]["p_policy"], ROW["policy_version"])
            self.assertEqual(reserved[1]["p_merchant"], "MERCHANT123")
            create.assert_called_once_with(REQ, 25, "venmo")

    def test_fake_redirect_rejected(self):
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(
                svc.provider,
                "create_order",
                return_value={
                    "id": "ORDER123",
                    "links": [
                        {
                            "rel": "approve",
                            "href": "https://www.paypal.com.evil.invalid/",
                        }
                    ],
                },
            ),
        ):
            with self.assertRaises(RuntimeError):
                svc.create(UID, REQ, 25, Mock(side_effect=[ROW, True, ROW]))

    def test_unbound_creation_requires_one_time_claim_before_provider_call(self):
        rpc = Mock(side_effect=[ROW, False])
        with (
            patch.object(svc, "release_ready", return_value=True),
            patch.object(svc.provider, "create_order") as create,
        ):
            with self.assertRaisesRegex(RuntimeError, "already attempted"):
                svc.create(UID, REQ, 25, rpc)
            create.assert_not_called()
        self.assertEqual(rpc.call_args.args[0], "kishin_paypal_claim_creation")


if __name__ == "__main__":
    unittest.main()
