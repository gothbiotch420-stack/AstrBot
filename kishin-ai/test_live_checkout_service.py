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
}


class Flow(unittest.TestCase):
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
        rpc = Mock(side_effect=[ROW, ROW])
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
                svc.create(UID, REQ, 25, Mock(side_effect=[ROW, ROW]))


if __name__ == "__main__":
    unittest.main()
