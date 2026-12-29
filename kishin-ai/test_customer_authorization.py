"""Run the actual API dispatcher with mocked identity and storage services."""

import ast
import io
import json
import os
import re
import time
import unittest
import urllib.error
from math import ceil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from contextual_identity import approved_preference_reply
from logic_solver import solve_supported

UID = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"


class Authorization(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path(__file__).with_name("start-preview.py").read_text())
        preview = next(
            n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Preview"
        )
        method = next(
            n
            for n in preview.body
            if isinstance(n, ast.FunctionDef) and n.name == "preview_api"
        )
        self.rpc = Mock(return_value={})
        self.sb = Mock(
            side_effect=lambda path, *args: (
                {"id": UID, "email_confirmed_at": "fixture"}
                if path == "/auth/v1/user"
                else [{"memory_enabled": False}]
            )
        )
        self.ns = {
            "MODEL_ATTEMPT_LIMIT": 20,
            "SUPABASE_URL": "https://sfrdumrhbpnhmhkjzeia.supabase.co",
            "os": os,
            "json": json,
            "ceil": ceil,
            "time": time,
            "RECOVERY_ATTEMPTS": [],
            "re": re,
            "urllib": urllib,
            "uuid_ok": lambda value: value == UID,
            "sb": self.sb,
            "credit_rpc": self.rpc,
            "persona_read": Mock(return_value=[]),
            "approved_preference_reply": approved_preference_reply,
            "solve_supported": solve_supported,
        }
        local_functions = [
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))
            and node.name in {
                "offline_reply", "explicit_memory_recall", "topic_words",
                "ModelAllowanceExhausted", "model_capacity_notice", "generate",
                "send_customer_invitation",
            }
        ]
        exec(
            compile(
                ast.Module(body=[*local_functions, method], type_ignores=[]),
                "<api-dispatcher>",
                "exec",
            ),
            self.ns,
        )

    def call(self, action, **fields):
        body = json.dumps({"action": action, **fields}).encode()
        self.cookie = Mock()
        handler = SimpleNamespace(
            headers={"Content-Length": str(len(body))},
            rfile=io.BytesIO(body),
            authorized=lambda: getattr(self, "owner", False),
            refresh_cookie=lambda: getattr(self, "refresh", ""),
            set_customer_cookie=self.cookie,
            js=lambda code, data: (code, data),
        )
        return self.ns["preview_api"](handler)

    def test_sandbox_capture_requires_owner(self):
        self.assertEqual(self.call("payment_capture", id="ORDER123")[0], 403)
        self.sb.assert_not_called()
        self.rpc.assert_not_called()

    def test_owner_actions_reject_customer_token(self):
        for action in (
            "owner_chats",
            "owner_review",
            "owner_launch_records",
            "owner_model_capacity",
            "owner_finish_deletion",
            "checkout_on",
            "metacognitive_benchmark",
        ):
            with self.subTest(action=action):
                status, _ = self.call(action, token="fixture")
                self.assertEqual(status, 403)
        self.rpc.assert_not_called()

    def test_owner_capacity_reports_shared_budget_and_smallest_pack(self):
        self.owner = True
        fresh_attempt = time.time() - 25
        self.ns["calls"] = [time.time() - 90000, fresh_attempt]
        self.ns["effective_model_budget"] = Mock(
            return_value={"remaining": 7, "limit": 20}
        )
        self.assertEqual(
            self.call("owner_model_capacity"),
            (200, {"remaining": 7, "limit": 20, "smallest_package": 25, "seconds_until_slot": 0, "owner_ceiling": 0}),
        )
        self.assertEqual(self.ns["calls"], [fresh_attempt])
        self.sb.assert_not_called()

    def test_owner_capacity_failure_reports_unknown_capacity(self):
        self.owner = True
        self.ns["calls"] = []
        self.ns["effective_model_budget"] = Mock(
            side_effect=RuntimeError("unavailable")
        )
        self.assertEqual(
            self.call("owner_model_capacity"),
            (503, {"error": "Model capacity could not be verified."}),
        )

    def test_recover_chat_is_a_read_only_lookup_for_the_authenticated_customer(self):
        order = []
        def read(path, *args):
            order.append(path)
            if path == "/auth/v1/user":
                return {"id": UID, "email_confirmed_at": "fixture"}
            if path.startswith("/rest/v1/chat_messages?"):
                return [{"conversation_id": OTHER}]
            self.fail(f"Unexpected storage access: {path}")

        self.sb.side_effect = read
        self.assertEqual(self.call("recover_chat", request_id=UID)[0], 401)
        self.assertEqual(self.call("recover_chat", token="fixture", request_id="invalid")[0], 400)
        self.assertEqual(
            self.call("recover_chat", token="fixture", request_id=UID, user_id=OTHER),
            (200, {"id": OTHER}),
        )
        self.assertEqual(
            order[-1],
            "/rest/v1/chat_messages?user_id=eq." + UID + "&chat_request_id=eq."
            + UID + "&role=eq.assistant&select=conversation_id&limit=1",
        )
        self.rpc.assert_not_called()

    def test_privacy_requires_sign_in(self):
        for action in ("export_customer", "request_account_deletion"):
            self.assertEqual(self.call(action, user_id=OTHER)[0], 401)
        self.rpc.assert_not_called()

    def test_export_uses_verified_identity(self):
        self.assertEqual(
            self.call("export_customer", token="fixture", user_id=OTHER)[0], 200
        )
        self.rpc.assert_called_once_with("kishin_export_customer", {"p_user": UID})

    def test_deletion_uses_verified_identity(self):
        self.assertEqual(
            self.call(
                "request_account_deletion",
                token="fixture",
                user_id=OTHER,
                confirm="DELETE MY ACCOUNT",
            )[0],
            200,
        )
        self.rpc.assert_called_once_with("kishin_request_deletion", {"p_user": UID})

    def test_deletion_requires_confirmation(self):
        self.assertEqual(self.call("request_account_deletion", token="fixture")[0], 400)
        self.rpc.assert_not_called()

    def test_restore_without_cookie_avoids_provider(self):
        self.assertEqual(self.call("restore_session"), (200, {"token": None}))
        self.sb.assert_not_called()

    def test_restore_rotates_refresh_cookie(self):
        self.refresh = "fixture-old-refresh"
        self.sb.side_effect = None
        self.sb.return_value = {
            "refresh_token": "fixture-new-refresh",
            "access_token": "fixture-access",
            "user": {"id": UID},
        }
        self.assertEqual(
            self.call("restore_session"),
            (200, {"token": "fixture-access", "user": UID}),
        )
        self.cookie.assert_called_once_with("fixture-new-refresh")
        self.sb.assert_called_once_with(
            "/auth/v1/token?grant_type=refresh_token",
            body={"refresh_token": "fixture-old-refresh"},
            method="POST",
        )

    def test_expired_restore_clears_cookie(self):
        self.refresh = "fixture-expired"
        self.sb.side_effect = urllib.error.HTTPError(
            "https://fixture.invalid", 401, "expired", {}, None
        )
        self.assertEqual(self.call("restore_session"), (200, {"token": None}))
        self.sb.side_effect.close()
        self.cookie.assert_called_once_with("", 0)

    def test_recovery_hides_account_existence(self):
        for code in (400, 404, 422, 429):
            with self.subTest(code=code):
                self.sb.side_effect = urllib.error.HTTPError(
                    "https://fixture.invalid", code, "fixture", {}, None
                )
                self.assertEqual(
                    self.call("recover", email="fixture@example.invalid"),
                    (200, {"ok": True}),
                )

                self.sb.side_effect.close()

    def test_recovery_limit_prevents_provider_calls(self):
        self.ns["RECOVERY_ATTEMPTS"] = [time.time()] * 5
        self.assertEqual(self.call("recover", email="fixture@example.invalid")[0], 429)
        self.sb.assert_not_called()

    def test_reset_validates_before_provider_call(self):
        self.assertEqual(
            self.call("reset_password", token="fixture", password="short")[0], 400
        )
        self.sb.assert_not_called()

    def test_reset_revokes_sessions(self):
        self.sb.side_effect = None
        self.assertEqual(
            self.call(
                "reset_password", token="fixture", password="fixture-long-password"
            ),
            (200, {"ok": True, "sessions_revoked": True}),
        )
        self.cookie.assert_called_once_with("", 0)
        self.assertEqual(
            self.sb.call_args_list[0].args,
            ("/auth/v1/user", "fixture", {"password": "fixture-long-password"}, "PUT"),
        )
        self.assertEqual(self.sb.call_args_list[1].args, ("/auth/v1/logout", "fixture"))

    def test_reset_success_survives_unconfirmed_session_revocation(self):
        self.sb.side_effect = [{}, urllib.error.URLError("Fixture connection lost")]
        self.assertEqual(
            self.call(
                "reset_password", token="fixture", password="fixture-long-password"
            ),
            (200, {"ok": True, "sessions_revoked": False}),
        )
        self.cookie.assert_called_once_with("", 0)
        self.assertEqual(self.sb.call_count, 2)

    def test_expired_reset_link_does_not_revoke_or_clear_another_session(self):
        self.sb.side_effect = urllib.error.HTTPError(
            "https://fixture.invalid", 401, "expired", {}, None
        )
        status, body = self.call(
            "reset_password", token="fixture", password="fixture-long-password"
        )
        self.assertEqual(status, 401)
        self.assertIn("expired or invalid", body["error"])
        self.cookie.assert_not_called()
        self.sb.assert_called_once()

    def test_registration_remains_owner_only(self):
        self.assertEqual(
            self.call(
                "register",
                email="fixture@example.invalid",
                password="fixture-long-password",
                name="Fixture",
                adult=True,
            )[0],
            403,
        )
        self.sb.assert_not_called()

    def test_owner_invites_without_using_public_signup(self):
        self.owner = True
        with (
            patch.dict(os.environ, {"SUPABASE_SERVICE_ROLE_KEY": "sb_secret_fixture"}),
            patch("urllib.request.urlopen", return_value=io.BytesIO(b"{}")) as send,
        ):
            self.assertEqual(
                self.call(
                    "register", email="fixture@example.invalid", name=" Tester ", adult=True
                ),
                (200, {"ok": True}),
            )
        request = send.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(
            request.full_url,
            self.ns["SUPABASE_URL"] + "/auth/v1/invite?redirect_to="
            "https%3A%2F%2Fkishin-ai.onrender.com%2Fauth%2Fcallback",
        )
        self.assertEqual(request.get_header("Apikey"), "sb_secret_fixture")
        self.assertEqual(
            json.loads(request.data),
            {
                "email": "fixture@example.invalid",
                "data": {"display_name": "Tester", "adult_attested": True},
            },
        )
        self.sb.assert_not_called()

    def test_expired_identity_is_not_reported_as_service_outage(self):
        for code in (401, 403):
            with self.subTest(code=code):
                error = urllib.error.HTTPError(
                    "https://fixture.invalid", code, "expired", {}, io.BytesIO()
                )
                self.sb.side_effect = error
                status, data = self.call("export_customer", token="fixture")
                self.assertEqual(status, 401)
                self.assertEqual(data["code"], "customer_session_expired")
                self.rpc.assert_not_called()
                error.close()

    def test_closing_account_returns_an_explicit_session_invalidation(self):
        self.ns["persona_read"].return_value = [{"id": UID}]
        status, data = self.call("export_customer", token="fixture")
        self.assertEqual(status, 403)
        self.assertEqual(data["code"], "customer_account_closing")
        self.rpc.assert_not_called()

    def test_checkout_does_not_open_without_provider_eligibility(self):
        # All operational settings are ready, but neither merchant review is approved.
        settings = {
            "KISHIN_LIVE_CHECKOUT": "yes",
            "KISHIN_CAPACITY_APPROVED": "yes",
            "KISHIN_REFUND_POLICY_APPROVED": "yes",
            "KISHIN_LIVE_FULFILLMENT_APPROVED": "yes",
            "KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED": "yes",
            "KISHIN_VENMO_APPROVED": "yes",
            "PAYPAL_LIVE_CLIENT_ID": "fixture-client",
            "PAYPAL_LIVE_CLIENT_SECRET": "fixture-secret",
            "PAYPAL_LIVE_MERCHANT_ID": "fixture-merchant",
            "PAYPAL_LIVE_WEBHOOK_ID": "fixture-webhook",
            "SQUARE_LIVE_APPLICATION_ID": "fixture-app",
            "SQUARE_LIVE_ACCESS_TOKEN": "fixture-access",
            "SQUARE_LIVE_LOCATION_ID": "fixture-location",
            "SQUARE_LIVE_MERCHANT_ID": "fixture-merchant",
            "SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY": "fixture-signature",
            "SQUARE_LIVE_WEBHOOK_URL": "https://fixture.invalid/webhooks/square",
        }
        with (
            patch.dict(os.environ, settings, clear=True),
            patch("paypal_live_adapter.request") as paypal,
            patch("square_live_adapter.request") as square,
        ):
            self.assertEqual(
                self.call("live_checkout_status", token="fixture"),
                (200, {"enabled": False, "funding_sources": []}),
            )
            self.assertEqual(
                self.call("live_square_status", token="fixture"),
                (200, {"enabled": False}),
            )
            for action in ("live_checkout_create", "live_square_pay"):
                with self.subTest(action=action):
                    self.assertEqual(
                        self.call(action, token="fixture", request_id=UID)[0],
                        503,
                    )
            paypal.assert_not_called()
            square.assert_not_called()
        self.rpc.assert_not_called()

    def test_square_actions_require_customer_authentication(self):
        for action in ("live_square_status", "live_square_pay", "live_square_recover"):
            with self.subTest(action=action):
                self.assertEqual(self.call(action)[0], 401)
        self.rpc.assert_not_called()

    def test_square_status_is_closed_by_default(self):
        import square_live_adapter

        with patch.object(square_live_adapter, "ready", return_value=False):
            self.assertEqual(
                self.call("live_square_status", token="fixture"),
                (200, {"enabled": False}),
            )
        self.rpc.assert_not_called()

    def test_square_pilot_status_uses_authenticated_account_and_moderation(self):
        import square_live_adapter

        restrictions = {"checkout": False, "account": False}
        self.ns["uuid_ok"] = lambda value: value in (UID, OTHER)
        self.ns["moderation"] = Mock(return_value=restrictions)
        with (
            patch.object(square_live_adapter, "ready", return_value=False),
            patch.object(
                square_live_adapter,
                "pilot_order",
                side_effect=lambda user: OTHER if user == UID else None,
            ),
        ):
            status, config = self.call(
                "live_square_status", token="fixture", user_id=OTHER
            )
            self.assertEqual(status, 200)
            self.assertEqual(config["pilot_order_id"], OTHER)
            self.assertEqual(config["pilot_credits"], 25)
            restrictions["checkout"] = True
            self.assertEqual(
                self.call("live_square_status", token="fixture"),
                (200, {"enabled": False}),
            )
            self.sb.side_effect = lambda path, *args: (
                {"id": OTHER, "email_confirmed_at": "fixture"}
                if path == "/auth/v1/user"
                else [{"memory_enabled": False}]
            )
            self.assertEqual(
                self.call("live_square_status", token="fixture", user_id=UID),
                (200, {"enabled": False}),
            )
        self.rpc.assert_not_called()

    def test_paused_square_creation_never_reaches_ledger(self):
        import square_live_adapter

        with patch.object(square_live_adapter, "ready", return_value=False):
            self.assertEqual(
                self.call("live_square_pay", token="fixture", request_id=UID)[0], 503
            )
        self.rpc.assert_not_called()

    def test_square_recovery_uses_verified_customer_and_scoped_lookup(self):
        import square_checkout_service
        import square_live_adapter

        row = {"id": UID, "user_id": UID, "provider": "square"}
        self.ns["persona_read"].side_effect = lambda query: (
            [row] if query.startswith("kishin_live_checkout_orders?") else []
        )
        with (
            patch.object(square_live_adapter, "ready", return_value=False),
            patch.object(
                square_checkout_service, "recover", return_value={"live_balance": 25}
            ) as recover,
        ):
            self.assertEqual(
                self.call(
                    "live_square_recover",
                    token="fixture",
                    request_id=UID,
                    user_id=OTHER,
                )[0],
                200,
            )
            recover.assert_called_once_with(UID, UID, row, self.rpc)
        query = self.ns["persona_read"].call_args.args[0]
        self.assertIn("user_id=eq." + UID, query)
        self.assertIn("provider=eq.square", query)

    def test_enabled_square_status_exposes_only_public_configuration(self):
        import square_live_adapter

        self.ns["moderation"] = Mock(return_value={"checkout": False, "account": False})
        with (
            patch.object(square_live_adapter, "ready", return_value=True),
            patch.dict(
                square_live_adapter.os.environ,
                {
                    "SQUARE_LIVE_APPLICATION_ID": "sq0idp-fixture",
                    "KISHIN_APPLE_PAY_APPROVED": "yes",
                    "SQUARE_LIVE_LOCATION_ID": "LOCATION123",
                    "SQUARE_LIVE_ACCESS_TOKEN": "fixture-private-token",
                },
                clear=True,
            ),
        ):
            status, data = self.call("live_square_status", token="fixture")
            self.assertEqual(status, 200)
            self.assertEqual(
                data,
                {
                    "enabled": True,
                    "application_id": "sq0idp-fixture",
                    "location_id": "LOCATION123",
                    "wallet_methods": ["apple_pay"],
                },
            )
            self.assertNotIn("fixture-private-token", json.dumps(data))
