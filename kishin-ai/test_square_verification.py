"""Synthetic Square evidence checks. No provider calls or real payments."""

import base64
import copy
import hashlib
import hmac
import unittest
from dataclasses import replace

from square_verification import (
    SquareOrder,
    verify_payment,
    verify_refund,
    verify_webhook_signature,
)


class SquareEvidence(unittest.TestCase):
    def setUp(self):
        self.order = SquareOrder(
            "11111111-1111-4111-8111-111111111111",
            "22222222-2222-4222-8222-222222222222",
            "PAYMENT123",
            25,
            499,
            "LOCATION123",
            "MERCHANT123",
        )
        self.location = {"id": "LOCATION123", "merchant_id": "MERCHANT123"}
        self.payment = {
            "id": "PAYMENT123",
            "reference_id": self.order.reference,
            "location_id": "LOCATION123",
            "status": "COMPLETED",
            "source_type": "WALLET",
            "amount_money": {"amount": 499, "currency": "USD"},
            "total_money": {"amount": 499, "currency": "USD"},
        }

    def test_verified_wallet_and_card(self):
        for source in ("WALLET", "CARD"):
            self.payment["source_type"] = source
            self.assertEqual(
                verify_payment(self.order, self.payment, self.location)["credits"], 25
            )

    def test_wrong_identity_or_status(self):
        for key, values in {
            "id": ["OTHER"],
            "reference_id": ["33333333-3333-4333-8333-333333333333"],
            "location_id": ["OTHER"],
            "status": ["PENDING", "APPROVED", "FAILED", "CANCELED"],
            "source_type": ["CASH", "EXTERNAL", "BANK_ACCOUNT"],
            "is_offline_payment": [True],
        }.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    verify_payment(
                        self.order, {**self.payment, key: value}, self.location
                    )

    def test_terminal_evidence_never_contains_settlement_fields(self):
        for status in ("FAILED", "CANCELED"):
            payment = {**self.payment, "status": status}
            with self.assertRaises(ValueError):
                verify_payment(self.order, payment, self.location)
            self.assertEqual(
                verify_payment(
                    self.order, payment, self.location, required_status=status
                ),
                {"payment_status": status.lower()},
            )

    def test_expected_status_must_be_terminal_and_match_provider(self):
        for expected in ("FAILED", "CANCELED", "PENDING", "APPROVED", None):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                verify_payment(
                    self.order, self.payment, self.location, required_status=expected
                )

    def test_wrong_merchant(self):
        with self.assertRaises(ValueError):
            verify_payment(
                self.order, self.payment, {**self.location, "merchant_id": "OTHER"}
            )

    def test_amount_types_and_currency(self):
        for key in ("amount_money", "total_money"):
            for money in (
                {"amount": 1, "currency": "USD"},
                {"amount": 499, "currency": "EUR"},
                {"amount": 499.0, "currency": "USD"},
                {"amount": "499", "currency": "USD"},
                {"amount": True, "currency": "USD"},
                None,
            ):
                with self.subTest(key=key, money=money), self.assertRaises(ValueError):
                    verify_payment(
                        self.order, {**self.payment, key: money}, self.location
                    )

    def test_refunded_payment_never_credits(self):
        for refund in (
            {"amount": 1, "currency": "USD"},
            {"amount": 499, "currency": "USD"},
            {"amount": 0, "currency": "EUR"},
            None,
        ):
            with self.subTest(refund=refund), self.assertRaises(ValueError):
                verify_payment(
                    self.order,
                    {**self.payment, "refunded_money": refund},
                    self.location,
                )
        with self.assertRaises(ValueError):
            verify_payment(
                self.order, {**self.payment, "refund_ids": ["REFUND123"]}, self.location
            )

    def test_stored_package_mismatch(self):
        for order in (
            replace(self.order, amount_cents=1),
            replace(self.order, credits=True),
            replace(self.order, amount_cents=499.0),
            replace(self.order, payment_id="../other"),
        ):
            with self.subTest(order=order), self.assertRaises(ValueError):
                verify_payment(order, self.payment, self.location)

    def test_verification_has_no_side_effects(self):
        before = copy.deepcopy(self.payment)
        first = verify_payment(self.order, self.payment, self.location)
        self.assertEqual(first, verify_payment(self.order, self.payment, self.location))
        self.assertEqual(before, self.payment)

    def test_full_refund_is_bound_to_original_payment(self):
        refund = {
            "id": "REFUND123",
            "status": "COMPLETED",
            "payment_id": self.order.payment_id,
            "amount_money": {"amount": 499, "currency": "USD"},
        }
        payment = {
            **self.payment,
            "refunded_money": {"amount": 499, "currency": "USD"},
            "refund_ids": ["REFUND123"],
        }
        self.assertEqual(
            verify_refund(self.order, "REFUND123", refund, payment, self.location)[
                "amount_cents"
            ],
            499,
        )
        for changes in (
            {"payment_id": "OTHER"},
            {"status": "PENDING"},
            {"unlinked": True},
            {"location_id": "OTHER"},
            {"amount_money": {"amount": 500, "currency": "USD"}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify_refund(
                    self.order,
                    "REFUND123",
                    {**refund, **changes},
                    payment,
                    self.location,
                )
        with self.assertRaises(ValueError):
            verify_refund(
                self.order,
                "REFUND123",
                refund,
                {**payment, "refund_ids": []},
                self.location,
            )

    def test_partial_refund_requires_exact_linkage_and_valid_provider_total(self):
        refund = {
            "id": "R1",
            "status": "COMPLETED",
            "payment_id": self.order.payment_id,
            "amount_money": {"amount": 100, "currency": "USD"},
        }
        payment = {
            **self.payment,
            "refunded_money": {"amount": 200, "currency": "USD"},
            "refund_ids": ["R1", "R2"],
        }
        self.assertEqual(
            verify_refund(self.order, "R1", refund, payment, self.location)[
                "amount_cents"
            ],
            100,
        )
        for amount in (0, -1, True, 500, 1.5):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                verify_refund(
                    self.order,
                    "R1",
                    {**refund, "amount_money": {"amount": amount, "currency": "USD"}},
                    payment,
                    self.location,
                )
        with self.assertRaises(ValueError):
            verify_refund(
                self.order,
                "R1",
                refund,
                {**payment, "refunded_money": {"amount": 99, "currency": "USD"}},
                self.location,
            )

    def test_long_square_identifiers_are_supported(self):
        order = replace(self.order, payment_id="P" * 192)
        payment = {
            **self.payment,
            "id": order.payment_id,
            "refunded_money": {"amount": 499, "currency": "USD"},
            "refund_ids": ["R" * 255],
        }
        refund = {
            "id": "R" * 255,
            "status": "COMPLETED",
            "payment_id": order.payment_id,
            "amount_money": {"amount": 499, "currency": "USD"},
        }
        self.assertEqual(
            verify_refund(order, refund["id"], refund, payment, self.location)[
                "capture_id"
            ],
            order.payment_id,
        )


class WebhookSignature(unittest.TestCase):
    def test_raw_body_and_registered_url_are_bound(self):
        body = b'{"type":"payment.updated"}'
        url = "https://kishin-ai.onrender.com/square-webhook"
        key = "synthetic-fixture-key"
        signature = base64.b64encode(
            hmac.new(key.encode(), url.encode() + body, hashlib.sha256).digest()
        ).decode()
        self.assertTrue(verify_webhook_signature(body, signature, url, key))
        for changed_body, changed_url, changed_key in (
            (body + b" ", url, key),
            (body, url + "/", key),
            (body, url, "wrong"),
            (body, url, ""),
            (body, "http://fixture.invalid", key),
        ):
            self.assertFalse(
                verify_webhook_signature(
                    changed_body, signature, changed_url, changed_key
                )
            )
        self.assertFalse(verify_webhook_signature(body, "💀", url, key))
