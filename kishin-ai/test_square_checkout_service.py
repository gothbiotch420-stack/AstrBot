"""Mock Square transport and execute actual orchestration without real charges."""

import base64
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import Mock, patch

import square_checkout_service as svc
import square_live_adapter as provider

UID = "11111111-1111-4111-8111-111111111111"
REF = "22222222-2222-4222-8222-222222222222"
OTHER = "33333333-3333-4333-8333-333333333333"
ENV = {
    "KISHIN_APPLE_PAY_APPROVED": "yes",
    "KISHIN_CASH_APP_PAY_APPROVED": "yes",
    "SQUARE_LIVE_MERCHANT_ID": "MERCHANT123",
    "SQUARE_LIVE_LOCATION_ID": "LOCATION123",
    "SQUARE_LIVE_WEBHOOK_URL": "https://kishin-ai.onrender.com/webhooks/square",
    "SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY": "synthetic-fixture-key",
}
PILOT_ENV = {
    **ENV,
    "SQUARE_LIVE_APPLICATION_ID": "sq0idp-fixture",
    "SQUARE_LIVE_ACCESS_TOKEN": "synthetic-fixture-token",
    "KISHIN_SQUARE_PILOT": "yes",
    "KISHIN_SQUARE_PILOT_METHOD": "cash_app",
    "KISHIN_SQUARE_PILOT_USER_ID": UID,
    "KISHIN_SQUARE_PILOT_ORDER_ID": REF,
}


class SquareFlow(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, ENV, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.row = {
            "id": REF,
            "user_id": UID,
            "provider": "square",
            "provider_order_id": None,
            "credits": 25,
            "amount_cents": 499,
            "status": "pending",
            "policy_version": svc.POLICY,
            "policy_accepted_at": "fixture",
            "provider_location_id": "LOCATION123",
            "provider_merchant_id": "MERCHANT123",
        }
        self.payment = {
            "id": "PAYMENT123",
            "reference_id": REF,
            "status": "COMPLETED",
            "location_id": "LOCATION123",
            "source_type": "WALLET",
            "amount_money": {"amount": 499, "currency": "USD"},
            "total_money": {"amount": 499, "currency": "USD"},
        }
        self.location = {
            "id": "LOCATION123",
            "merchant_id": "MERCHANT123",
            "status": "ACTIVE",
        }
        self.refund = {
            "id": "REFUND123",
            "status": "COMPLETED",
            "payment_id": "PAYMENT123",
            "amount_money": {"amount": 499, "currency": "USD"},
        }
        self.operations = []
        self.rpc = Mock(side_effect=self.ledger)
        self.request = Mock(side_effect=self.transport)
        self.ready_patch = patch.object(provider, "ready", return_value=True)
        self.ready = self.ready_patch.start()
        self.addCleanup(self.ready_patch.stop)
        self.request_patch = patch.object(provider, "request", self.request)
        self.request_patch.start()
        self.addCleanup(self.request_patch.stop)

    def ledger(self, name, args):
        self.operations.append(name)
        if name == "kishin_square_limited_order":
            return self.row.copy()
        if name == "kishin_square_claim_creation":
            if self.row.get("provider_create_started_at"):
                return False
            self.row["provider_create_started_at"] = "synthetic-attempt-marker"
            return True
        if name == "kishin_live_bind_order":
            self.row["provider_order_id"] = args["p_provider_order"]
            return self.row.copy()
        if name == "kishin_live_settle":
            self.row["status"] = "verified"
            return args["p_credits"]
        if name == "kishin_close_unpaid_order":
            self.row["unpaid_terminal_status"] = args["p_terminal"]
            return {"order": args["p_order"], "closed_unpaid": True}
        if name == "kishin_square_reconcile_refunds":
            self.row["status"] = "refunded"
            return {"refund_reconciled": True, "live_balance": 0}
        raise AssertionError("Unexpected ledger call")

    def transport(self, path, method="GET", body=None, **_):
        self.operations.append(method + " " + path)
        if path == "/v2/locations/LOCATION123":
            return {"location": self.location.copy()}
        if path == "/v2/payments" and method == "POST":
            return {"payment": {"id": "PAYMENT123"}}
        if path == "/v2/payments/PAYMENT123" and method == "GET":
            return {"payment": self.payment.copy()}
        if path == "/v2/refunds/REFUND123" and method == "GET":
            return {"refund": self.refund.copy()}
        raise AssertionError("Unexpected provider call")

    def pay(self, **changes):
        args = {
            "uid": UID,
            "request_id": REF,
            "credits": 25,
            "source": "cnon:synthetic-fixture",
            "wallet_method": "cash_app",
            "rpc": self.rpc,
            "policy_version": svc.POLICY,
            "policy_ack": True,
        }
        return svc.pay(**{**args, **changes})

    def notification(self, **changes):
        event = {
            "type": "payment.updated",
            "merchant_id": "MERCHANT123",
            "data": {"id": "PAYMENT123"},
            **changes,
        }
        body = json.dumps(event).encode()
        signature = base64.b64encode(
            hmac.new(
                ENV["SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY"].encode(),
                ENV["SQUARE_LIVE_WEBHOOK_URL"].encode() + body,
                hashlib.sha256,
            ).digest()
        ).decode()
        return body, signature

    def test_all_pack_totals_and_settlement(self):
        for credits, cents in ((25,499),(75,999),(200,1999),(500,3999)):
            with self.subTest(credits=credits):
                self.row.update(credits=credits, amount_cents=cents, status="pending", provider_order_id=None)
                self.row.pop("provider_create_started_at", None)
                self.payment.update(amount_money={"amount":cents,"currency":"USD"},
                                    total_money={"amount":cents,"currency":"USD"})
                self.request.reset_mock()
                self.assertEqual(self.pay(credits=credits)["live_balance"], credits)
                payments = [c.args[2] for c in self.request.call_args_list if c.args[0]=="/v2/payments"]
                self.assertEqual([p["amount_money"] for p in payments], [{"amount":cents,"currency":"USD"}])
                self.assertEqual(self.rpc.call_args.args[1]["p_cents"], cents)
                self.assertEqual(self.rpc.call_args.args[1]["p_credits"], credits)

    def test_capacity_rejection_precedes_provider(self):
        result = self.pay(rpc=lambda *_: {"capacity_full": True})
        self.assertEqual(result, {"order": REF, "capacity_full": True})
        for credits in (0, 50, 501, True, 75.0, "500", None):
            with self.assertRaisesRegex(ValueError, "Invalid package"):
                self.pay(credits=credits)
        self.request.assert_not_called()

    def test_closed_gate_never_reserves_or_charges(self):
        self.ready.return_value = False
        with self.assertRaises(RuntimeError):
            self.pay()
        self.rpc.assert_not_called()
        self.request.assert_not_called()

    def test_decline_requires_definite_rejection(self):
        data = {"errors": [{"code": "CARD_DECLINED"}]}
        self.assertTrue(provider.definite_decline(400, data))
        self.assertFalse(provider.definite_decline(500, data))
        self.assertFalse(provider.definite_decline(400, {**data, "payment": {"id": "UNKNOWN"}}))
        self.assertFalse(provider.definite_decline(400, {"errors": [{"code": "UNKNOWN"}]}))
        self.assertFalse(provider.definite_decline(400, {"errors": []}))
        self.request.side_effect = lambda path, *a, **kw: (
            {"declined": True} if path == "/v2/payments" else self.transport(path,*a,**kw))
        self.rpc.side_effect = lambda name, args: True if name == "kishin_square_declined" else self.ledger(name,args)
        with patch.dict(os.environ, {"KISHIN_CARD_APPROVED":"yes"}):
            self.assertTrue(self.pay(wallet_method="card")["retry_allowed"])
        self.assertNotIn("kishin_live_settle", self.operations)

    def test_unapproved_wallet_never_reserves_or_charges(self):
        with patch.dict(os.environ, {"KISHIN_CASH_APP_PAY_APPROVED": "no"}):
            for method in ("card", "google_pay", "cash_app", "paypal", None, {}):
                with self.subTest(method=method), self.assertRaises(RuntimeError):
                    self.pay(wallet_method=method)
            self.rpc.assert_not_called()
            self.request.assert_not_called()
            self.assertEqual(self.pay(wallet_method="apple_pay")["live_balance"], 25)

    def test_pilot_has_one_attempt_and_rejects_other_orders_and_packages(self):
        self.ready.return_value = False
        self.request.side_effect = lambda path, method="GET", body=None, **_: (
            self.transport(path, method, body)
        )
        with patch.dict(os.environ, PILOT_ENV, clear=True):
            with self.assertRaises(RuntimeError):
                self.pay(uid=OTHER)
            with self.assertRaises(RuntimeError):
                self.pay(wallet_method="apple_pay")
            for change in ({"request_id": OTHER}, {"credits": 75}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    self.pay(**change)
            self.rpc.assert_not_called()
            self.request.assert_not_called()
            self.assertEqual(self.pay()["live_balance"], 25)
            self.assertEqual(self.pay()["live_balance"], 25)
        charges = [
            c
            for c in self.request.call_args_list
            if c.args[:2] == ("/v2/payments", "POST")
        ]
        self.assertEqual(len(charges), 1)
        self.assertEqual(charges[0].kwargs, {"pilot_user_id": UID, "wallet_method": "cash_app"})

    def test_owned_reservation_precedes_payment_and_settlement(self):
        self.assertEqual(self.pay()["live_balance"], 25)
        self.assertEqual(
            self.operations,
            [
                "kishin_square_limited_order",
                "GET /v2/locations/LOCATION123",
                "kishin_square_claim_creation",
                "POST /v2/payments",
                "kishin_live_bind_order",
                "GET /v2/payments/PAYMENT123",
                "kishin_live_settle",
            ],
        )
        body = next(
            c.args[2]
            for c in self.request.call_args_list
            if len(c.args) > 1 and c.args[1] == "POST"
        )
        self.assertEqual(body["idempotency_key"], REF)
        self.assertEqual(body["reference_id"], REF)
        self.assertEqual(body["amount_money"], {"amount": 499, "currency": "USD"})

    def test_buyer_verification_is_forwarded_without_becoming_ledger_data(self):
        self.pay(verification_token="fixture-verification-token")
        body = next(
            c.args[2]
            for c in self.request.call_args_list
            if len(c.args) > 1 and c.args[1] == "POST"
        )
        self.assertEqual(body["verification_token"], "fixture-verification-token")
        self.assertNotIn("fixture-verification-token", str(self.rpc.call_args_list))

    def test_uncertain_first_attempt_cannot_submit_a_second_payment(self):
        def timeout(path, method="GET", body=None, **_):
            if method == "POST":
                self.operations.append("POST " + path)
                raise TimeoutError("Synthetic interrupted provider response")
            return self.transport(path, method, body)

        self.request.side_effect = timeout
        with self.assertRaises(TimeoutError):
            self.pay()
        self.assertIsNone(self.row["provider_order_id"])
        with self.assertRaisesRegex(RuntimeError, "already attempted"):
            self.pay(source="cnon:different-synthetic-token")
        self.assertEqual(self.operations.count("POST /v2/payments"), 1)
        self.assertNotIn("kishin_live_settle", self.operations)

    def test_verified_callback_can_recover_an_already_claimed_unbound_attempt(self):
        self.row["provider_create_started_at"] = "synthetic-earlier-attempt"
        with self.assertRaisesRegex(RuntimeError, "already attempted"):
            self.pay()
        body, signature = self.notification()
        result = svc.reconcile(body, signature, lambda ref: [self.row.copy()], self.rpc)
        self.assertEqual(result, {"status": "reconciled"})
        self.assertEqual(self.row["provider_order_id"], "PAYMENT123")
        self.assertNotIn("POST /v2/payments", self.operations)

    def test_invalid_verification_token_never_reserves(self):
        with self.assertRaises(ValueError):
            self.pay(verification_token=True)
        self.rpc.assert_not_called()
        self.request.assert_not_called()

    def test_bound_retry_never_initiates_second_charge(self):
        self.pay()
        self.request.reset_mock()
        self.assertEqual(self.pay()["live_balance"], 25)
        self.assertFalse(
            any(
                len(c.args) > 1 and c.args[1] == "POST"
                for c in self.request.call_args_list
            )
        )

    def test_cross_account_or_provider_denied_before_provider_call(self):
        for field, value in (
            ("user_id", OTHER),
            ("provider", "paypal"),
            ("policy_accepted_at", None),
            ("provider_merchant_id", "OTHER"),
        ):
            with self.subTest(field=field):
                old = self.row[field]
                self.row[field] = value
                with self.assertRaises(ValueError):
                    self.pay()
                self.row[field] = old
        self.request.assert_not_called()

    def test_cash_and_missing_acknowledgment_never_reserve(self):
        for changes in (
            {"source": "CASH"},
            {"source": "EXTERNAL"},
            {"policy_ack": False},
            {"policy_version": "wrong"},
            {"credits": True},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.pay(**changes)
        self.rpc.assert_not_called()
        self.request.assert_not_called()

    def test_wrong_merchant_prevents_charge(self):
        self.location["merchant_id"] = "OTHER"
        with self.assertRaises(ValueError):
            self.pay()
        self.assertNotIn("POST /v2/payments", self.operations)

    def test_unverified_payment_never_settles(self):
        self.payment["status"] = "PENDING"
        with self.assertRaises(ValueError):
            self.pay()
        self.assertNotIn("kishin_live_settle", self.operations)

    def test_readonly_recovery_works_while_sales_are_paused(self):
        self.ready.return_value = False
        self.row["provider_order_id"] = "PAYMENT123"
        self.assertEqual(svc.recover(UID, REF, self.row, self.rpc)["live_balance"], 25)
        self.assertEqual(
            self.operations,
            [
                "GET /v2/locations/LOCATION123",
                "GET /v2/payments/PAYMENT123",
                "kishin_live_settle",
            ],
        )

    def test_cross_account_recovery_never_reads_provider(self):
        self.row["provider_order_id"] = "PAYMENT123"
        with self.assertRaises(ValueError):
            svc.recover(OTHER, REF, self.row, self.rpc)
        self.request.assert_not_called()
        self.rpc.assert_not_called()

    def test_terminal_recovery_allows_new_purchase_without_charging_or_crediting(self):
        self.row["provider_order_id"] = "PAYMENT123"
        self.ready.return_value = False
        for status in ("FAILED", "CANCELED"):
            self.payment["status"] = status
            result = svc.recover(UID, REF, self.row, self.rpc)
            self.assertEqual(
                result,
                {
                    "order": REF,
                    "payment_status": status.lower(),
                    "retry_allowed": True,
                },
            )
        self.assertTrue(
            all(
                call.args[0] == "kishin_close_unpaid_order"
                for call in self.rpc.call_args_list
            )
        )
        self.assertEqual(self.rpc.call_count, 2)
        self.assertTrue(all(not op.startswith("POST ") for op in self.operations))

    def test_terminal_recovery_requires_matching_database_confirmation(self):
        self.row["provider_order_id"] = "PAYMENT123"
        self.payment["status"] = "FAILED"
        self.rpc.side_effect = lambda name, args: {
            "order": OTHER,
            "closed_unpaid": True,
        }
        with self.assertRaisesRegex(RuntimeError, "confirmation is pending"):
            svc.recover(UID, REF, self.row, self.rpc)

    def test_nonterminal_recovery_does_not_unlock_retry(self):
        self.row["provider_order_id"] = "PAYMENT123"
        for status in ("PENDING", "APPROVED", "unknown"):
            self.payment["status"] = status
            with self.subTest(status=status), self.assertRaises(ValueError):
                svc.recover(UID, REF, self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_missing_payment_identifier_keeps_the_outcome_unknown(self):
        with self.assertRaisesRegex(RuntimeError, "not yet known"):
            svc.recover(UID, REF, self.row, self.rpc)
        self.request.assert_not_called()
        self.rpc.assert_not_called()

    def test_terminal_recovery_still_checks_order_amount_and_merchant(self):
        self.row["provider_order_id"] = "PAYMENT123"
        self.payment["status"] = "FAILED"
        for field, value in (
            ("reference_id", OTHER),
            ("id", "OTHERPAYMENT"),
            ("location_id", "OTHERLOCATION"),
            ("amount_money", {"currency": "USD", "amount": 998}),
        ):
            old = self.payment[field]
            self.payment[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                svc.recover(UID, REF, self.row, self.rpc)
            self.payment[field] = old
        self.location["merchant_id"] = "OTHER"
        with self.assertRaises(ValueError):
            svc.recover(UID, REF, self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_terminal_provider_status_cannot_clear_a_settled_order(self):
        self.row.update(provider_order_id="PAYMENT123", status="verified")
        self.payment["status"] = "CANCELED"
        with self.assertRaises(ValueError):
            svc.recover(UID, REF, self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_failed_payment_webhook_binds_for_readonly_recovery_without_credits(self):
        self.payment["status"] = "FAILED"
        body, signature = self.notification()
        for _ in range(2):
            self.assertEqual(
                svc.reconcile(body, signature, lambda ref: [self.row.copy()], self.rpc),
                {"status": "payment_failed"},
            )
        self.assertEqual(self.row["provider_order_id"], "PAYMENT123")
        self.assertEqual(self.operations.count("kishin_live_bind_order"), 1)
        self.assertNotIn("kishin_live_settle", self.operations)

    def test_webhook_recovers_payment_after_unbound_timeout(self):
        body, signature = self.notification()
        self.ready.return_value = False
        self.assertEqual(
            svc.reconcile(body, signature, lambda ref: [self.row.copy()], self.rpc),
            {"status": "reconciled"},
        )
        self.assertNotIn("POST /v2/payments", self.operations)
        self.assertLess(
            self.operations.index("kishin_live_bind_order"),
            self.operations.index("kishin_live_settle"),
        )

    def test_missing_local_order_keeps_webhook_retryable_without_mutations(self):
        body, signature = self.notification()
        with self.assertRaisesRegex(RuntimeError, "must retry"):
            svc.reconcile(body, signature, lambda ref: [], self.rpc)
        self.rpc.assert_not_called()
        self.assertTrue(all(not op.startswith("POST ") for op in self.operations))

    def test_signed_console_examples_have_no_financial_effect(self):
        for kind, event, payment in (
            ("payment.created", "13b867cf-db3d-4b1c-90b6-2f32a9d78124", "KkAkhdMsgzn59SM8A89WgKwekxLZY"),
            ("payment.updated", "6a8f5f28-54a1-4eb0-a98a-3111513fd4fc", "hYy9pRFVxpDsO1FB05SunFWUe9JZY"),
            ("refund.created", "bc316346-6691-4243-88ed-6d651a0d0c47", "KkAkhdMsgzn59SM8A89WgKwekxLZY_ptNBVqHYxt5gAdfcobBe4u1AZsXhoz06KTtuq9Ls24P"),
            ("refund.updated", "bc316346-6691-4243-88ed-6d651a0d0c47", "KkAkhdMsgzn59SM8A89WgKwekxLZY_ptNBVqHYxt5gAdfcobBe4u1AZsXhoz06KTtuq9Ls24P"),
        ):
            body, signature = self.notification(
                type=kind, merchant_id="6SSW7HV8K2ST5", event_id=event,
                data={"type": kind.split(".")[0], "id": payment},
            )
            lookup = Mock()
            with self.assertRaises(PermissionError):
                svc.reconcile(body, "wrong", lookup, self.rpc)
            self.assertEqual(svc.reconcile(body, signature, lookup, self.rpc),
                             {"status": "sample_received"})
            lookup.assert_not_called()
        self.request.assert_not_called()
        self.rpc.assert_not_called()

    def test_partial_sample_match_cannot_suppress_provider_retries(self):
        self.request.side_effect = ConnectionError()
        body, signature = self.notification(
            type="payment.updated", merchant_id="6SSW7HV8K2ST5", event_id=OTHER,
            data={"type": "payment", "id": "hYy9pRFVxpDsO1FB05SunFWUe9JZY"},
        )
        with self.assertRaises(ConnectionError):
            svc.reconcile(body, signature, Mock(), self.rpc)
        self.rpc.assert_not_called()

    def test_partial_refund_sample_match_cannot_suppress_provider_retries(self):
        self.request.side_effect = ConnectionError()
        sample_id = "KkAkhdMsgzn59SM8A89WgKwekxLZY_ptNBVqHYxt5gAdfcobBe4u1AZsXhoz06KTtuq9Ls24P"
        event_id = "bc316346-6691-4243-88ed-6d651a0d0c47"
        for merchant, event, kind, ident in (
            ("MERCHANT123", event_id, "refund", sample_id),
            ("6SSW7HV8K2ST5", OTHER, "refund", sample_id),
            ("6SSW7HV8K2ST5", event_id, "payment", sample_id),
            ("6SSW7HV8K2ST5", event_id, "refund", "REFUND123"),
        ):
            with self.subTest(merchant=merchant, event=event, kind=kind, ident=ident):
                body, signature = self.notification(
                    type="refund.updated", merchant_id=merchant, event_id=event,
                    data={"type": kind, "id": ident},
                )
                with self.assertRaises(ConnectionError):
                    svc.reconcile(body, signature, Mock(), self.rpc)
                self.request.assert_called_with("/v2/refunds/" + ident)
        self.rpc.assert_not_called()

    def test_bad_signature_has_no_provider_or_ledger_effect(self):
        body, _ = self.notification()
        lookup = Mock()
        with self.assertRaises(PermissionError):
            svc.reconcile(body, "wrong", lookup, self.rpc)
        lookup.assert_not_called()
        self.request.assert_not_called()
        self.rpc.assert_not_called()

    def test_signed_event_cannot_substitute_another_reference(self):
        body, signature = self.notification()
        self.payment["reference_id"] = OTHER
        with self.assertRaises(ValueError):
            svc.reconcile(body, signature, lambda ref: [self.row.copy()], self.rpc)
        self.rpc.assert_not_called()

    def test_refund_notification_uses_atomic_reconciliation_without_charge(self):
        self.payment.update(
            refunded_money={"amount": 499, "currency": "USD"}, refund_ids=["REFUND123"]
        )
        body, signature = self.notification(
            type="refund.updated", data={"id": "REFUND123"}
        )
        self.ready.return_value = False
        self.assertEqual(
            svc.reconcile(body, signature, lambda ref: [self.row.copy()], self.rpc),
            {"status": "refund_reconciled"},
        )
        self.assertEqual(
            [c.args[0] for c in self.rpc.call_args_list],
            ["kishin_square_reconcile_refunds"],
        )
        self.assertFalse(any(op.startswith("POST") for op in self.operations))

    def test_pending_refund_never_changes_credits(self):
        self.refund["status"] = "PENDING"
        body, signature = self.notification(
            type="refund.updated", data={"id": "REFUND123"}
        )
        lookup = Mock()
        self.assertEqual(
            svc.reconcile(body, signature, lookup, self.rpc),
            {"status": "refund_not_completed"},
        )
        lookup.assert_not_called()
        self.rpc.assert_not_called()

    def test_partial_refund_recovery_uses_atomic_batch_without_charge(self):
        self.row["provider_order_id"] = "PAYMENT123"
        self.payment.update(
            refunded_money={"amount": 100, "currency": "USD"}, refund_ids=["REFUND123"]
        )
        self.refund["amount_money"]["amount"] = 100
        result = svc.recover(UID, REF, self.row, self.rpc)
        self.assertTrue(result["refund_reconciled"])
        self.rpc.assert_called_once_with(
            "kishin_square_reconcile_refunds",
            {
                "p_order": REF,
                "p_payment": "PAYMENT123",
                "p_refunds": [{"refund_id": "REFUND123", "amount_cents": 100}],
            },
        )
        self.assertFalse(any(op.startswith("POST") for op in self.operations))

    def test_incomplete_refund_snapshot_never_calls_ledger(self):
        self.row["provider_order_id"] = "PAYMENT123"
        self.payment.update(
            refunded_money={"amount": 499, "currency": "USD"}, refund_ids=["REFUND123"]
        )
        self.refund["amount_money"]["amount"] = 100
        with self.assertRaisesRegex(ValueError, "incomplete"):
            svc.recover(UID, REF, self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_refund_identifier_list_is_bounded_unique_and_validated(self):
        self.row["provider_order_id"] = "PAYMENT123"
        for ids in (["REFUND123"] * 2, ["../other"], ["R"] * 101):
            self.payment.update(
                refunded_money={"amount": 499, "currency": "USD"}, refund_ids=ids
            )
            with self.subTest(ids=ids[:2]), self.assertRaises(ValueError):
                svc.recover(UID, REF, self.row, self.rpc)
        self.rpc.assert_not_called()

    def test_multiple_refunds_are_verified_before_one_ledger_call(self):
        self.row["provider_order_id"] = "PAYMENT123"
        self.payment.update(
            refunded_money={"amount": 499, "currency": "USD"},
            refund_ids=["REFUND123", "REFUND456"],
        )
        self.refund["amount_money"]["amount"] = 100
        original = self.request.side_effect
        self.request.side_effect = lambda path, *args: (
            {
                "refund": {
                    **self.refund,
                    "id": "REFUND456",
                    "amount_money": {"amount": 399, "currency": "USD"},
                }
            }
            if path == "/v2/refunds/REFUND456"
            else original(path, *args)
        )
        svc.recover(UID, REF, self.row, self.rpc)
        self.assertEqual(len(self.rpc.call_args.args[1]["p_refunds"]), 2)
        self.assertEqual(self.rpc.call_count, 1)


class SquareTransport(unittest.TestCase):
    def test_transport_enforces_pilot_identity_order_and_amount(self):
        body = {
            "idempotency_key": REF,
            "reference_id": REF,
            "location_id": ENV["SQUARE_LIVE_LOCATION_ID"],
            "amount_money": {"amount": 499, "currency": "USD"},
        }
        with (
            patch.dict(os.environ, PILOT_ENV, clear=True),
            patch.object(provider.urllib.request, "urlopen") as network,
        ):
            self.assertFalse(provider.ready())
            for user, data in (
                (OTHER, body),
                (UID, {**body, "reference_id": OTHER}),
                (UID, {**body, "idempotency_key": OTHER}),
                (UID, {**body, "amount_money": {"amount": 999, "currency": "USD"}}),
            ):
                with self.assertRaises(RuntimeError):
                    provider.request("/v2/payments", "POST", data, pilot_user_id=user, wallet_method="cash_app")
            network.assert_not_called()
            network.return_value.__enter__.return_value.read.return_value = (
                b'{"payment":{"id":"fixture"}}'
            )
            provider.request("/v2/payments", "POST", body, pilot_user_id=UID, wallet_method="cash_app")
            network.assert_called_once()

    def test_commercial_requires_an_individually_approved_wallet(self):
        settings = {**PILOT_ENV, **{key: "yes" for key in (
            "KISHIN_LIVE_CHECKOUT", "KISHIN_SQUARE_APPROVED", "KISHIN_CAPACITY_APPROVED",
            "KISHIN_REFUND_POLICY_APPROVED", "KISHIN_LIVE_FULFILLMENT_APPROVED",
            "KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED")},
            "KISHIN_APPLE_PAY_APPROVED": "no", "KISHIN_CASH_APP_PAY_APPROVED": "no"}
        with patch.dict(os.environ, settings, clear=True), patch.object(provider.urllib.request, "urlopen") as network:
            self.assertFalse(provider.ready())
            os.environ["KISHIN_APPLE_PAY_APPROVED"] = "yes"
            self.assertTrue(provider.ready())
            self.assertEqual(provider.approved_methods(), ["apple_pay"])
            with self.assertRaises(RuntimeError):
                provider.request("/v2/payments", "POST", {}, wallet_method="cash_app")
            network.assert_not_called()

    def test_sandbox_credentials_do_not_enable_production(self):
        with patch.dict(
            os.environ,
            {"SQUARE_MODE": "sandbox", "SQUARE_ACCESS_TOKEN": "fixture"},
            clear=True,
        ):
            self.assertFalse(provider.ready())

    def test_unsupported_endpoint_never_uses_network(self):
        with patch.object(provider.urllib.request, "urlopen") as network:
            for path, method in (
                ("/v2/payments/../other", "GET"),
                ("/v2/payments/PAYMENT123", "DELETE"),
                ("/v2/refunds", "POST"),
            ):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    provider.request(path, method)
            network.assert_not_called()

    def test_charge_requires_release_gates_even_with_production_token(self):
        with (
            patch.dict(os.environ, {"SQUARE_LIVE_ACCESS_TOKEN": "fixture"}, clear=True),
            patch.object(provider.urllib.request, "urlopen") as network,
        ):
            with self.assertRaises(RuntimeError):
                provider.request("/v2/payments", "POST", {})
            network.assert_not_called()
