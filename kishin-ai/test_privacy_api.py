"""Exercise real privacy API dispatch with synthetic identities and no network."""

import io
import json
import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

USER = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"


class PrivacyAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {}, clear=True):
            module = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        cls.handler = module["Preview"]
        cls.globals = cls.handler.preview_api.__globals__

    def setUp(self):
        self.rpc = Mock(return_value={"format": "KISHIN AI customer export v1"})
        self.read = Mock(return_value=[])
        self.auth = Mock(side_effect=self.backend)
        patched = patch.dict(
            self.globals,
            {"credit_rpc": self.rpc, "persona_read": self.read, "sb": self.auth},
        )
        patched.start()
        self.addCleanup(patched.stop)
        network = patch(
            "urllib.request.urlopen",
            side_effect=AssertionError("Network must not be used"),
        )
        network.start()
        self.addCleanup(network.stop)

    def backend(self, path, *args, **kwargs):
        if path == "/auth/v1/user":
            return {
                "id": USER,
                "email": "fixture@example.invalid",
                "email_confirmed_at": "2026-12-15T00:00:00Z",
            }
        if path.startswith("/rest/v1/customer_profiles?"):
            return [{"memory_enabled": False}]
        if path == "/auth/v1/logout":
            return {}
        raise AssertionError("Unexpected backend request: " + path)

    def call(self, payload):
        request = object.__new__(self.handler)
        body = json.dumps(payload).encode()
        request.headers = {"Content-Length": str(len(body))}
        request.rfile = io.BytesIO(body)
        request.authorized = lambda: False
        results = []
        request.js = lambda status, data: results.append((status, data))
        request.preview_api()
        self.assertEqual(len(results), 1)
        return results[0], request

    def test_export_uses_authenticated_identity_despite_browser_user_override(self):
        (status, data), _ = self.call(
            {
                "action": "export_customer",
                "token": "fixture-token",
                "user_id": OTHER,
                "p_user": OTHER,
            }
        )
        self.assertEqual(status, 200)
        self.rpc.assert_called_once_with("kishin_export_customer", {"p_user": USER})
        self.assertEqual(data["account"]["id"], USER)

    def test_public_signup_requires_an_open_checkout_and_current_approvals(self):
        ready = self.globals["public_signup_ready"]
        env = {
            "KISHIN_PUBLIC_SIGNUP": "yes",
            "KISHIN_PUBLIC_POLICIES_APPROVED": "yes",
            "KISHIN_SIGNUP_TURNSTILE_SITE_KEY": "fixture-site",
            "KISHIN_SIGNUP_TURNSTILE_SECRET": "fixture-secret",
            "SUPABASE_SERVICE_ROLE_KEY": "fixture-service",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.dict(self.globals, {
                "READY": True,
                "SUPABASE_URL": "https://sfrdumrhbpnhmhkjzeia.supabase.co",
            }),
            patch("live_checkout_service.release_ready", return_value=False),
            patch("square_live_adapter.ready", return_value=False) as square,
        ):
            self.assertFalse(ready())
            self.rpc.assert_not_called()
            square.return_value = True
            self.rpc.return_value = {"checkout": True, "global": False}
            self.assertFalse(ready())
            self.rpc.return_value = {"checkout": False, "global": False}
            self.assertTrue(ready())
            os.environ.pop("KISHIN_PUBLIC_POLICIES_APPROVED")
            self.assertFalse(ready())

    def test_public_signup_checks_turnstile_and_rechecks_checkout_before_inviting(self):
        body = {
            "action": "public_signup", "email": "fixture@example.invalid",
            "name": "Tester", "adult": True, "policy_accepted": True,
            "turnstile_token": "fixture-token",
        }
        verdict = {"success": True, "hostname": "kishin-ai.onrender.com", "action": "public_signup"}
        gate = Mock()
        invite = Mock()
        with (
            patch.dict(self.globals, {"public_signup_ready": gate, "send_customer_invitation": invite}),
            patch.dict(os.environ, {"KISHIN_SIGNUP_TURNSTILE_SECRET": "fixture-secret"}),
            patch("urllib.request.urlopen") as verify,
        ):
            for flags, result, status in (
                ([False], verdict, 503),
                ([True], {**verdict, "hostname": "fixture.invalid"}, 400),
                ([True], {**verdict, "action": "other"}, 400),
                ([True, False], verdict, 503),
            ):
                gate.side_effect = flags
                verify.return_value = io.BytesIO(json.dumps(result).encode())
                self.assertEqual(self.call(body)[0][0], status)
                invite.assert_not_called()
            gate.side_effect = None
            gate.return_value = True
            verify.side_effect = OSError("Verification service unavailable")
            self.assertEqual(
                self.call(body)[0],
                (503, {"error": "Signup verification is temporarily unavailable. Please try again."}),
            )
            invite.assert_not_called()
            verify.side_effect = None
            gate.side_effect = [True, True]
            verify.return_value = io.BytesIO(json.dumps(verdict).encode())
            self.assertEqual(self.call(body)[0], (200, {"ok": True}))
            self.assertEqual(verify.call_args.args[0].full_url, "https://challenges.cloudflare.com/turnstile/v0/siteverify")
            invite.assert_called_once_with(
                "fixture@example.invalid", "Tester",
                redirect="?redirect_to=https%3A%2F%2Fkishin-ai.onrender.com%2Fauth%2Fcallback",
                public=True,
            )

    def test_public_signup_page_and_link_follow_the_same_gate(self):
        request = object.__new__(self.handler)
        request.reply = Mock()
        gate = Mock(return_value=False)
        with (
            patch.dict(self.globals, {"READY": True, "public_signup_ready": gate}),
            patch.dict(os.environ, {"KISHIN_SIGNUP_TURNSTILE_SITE_KEY": "fixture-site"}),
        ):
            request.path = "/join"
            request.do_GET()
            self.assertEqual(request.reply.call_args.args[0], 404)
            request.path = "/"
            request.do_GET()
            self.assertNotIn(b'href="/join"', request.reply.call_args.args[1])
            gate.return_value = True
            request.do_GET()
            page = request.reply.call_args.args[1]
            self.assertIn(b'href="/join"', page)
            self.assertIn(b'mailto:kishinkijollc@gmail.com', page)
            self.assertNotIn(b'Sandbox checkout only', page)
            self.assertNotIn(b'Public checkout is not available during private testing', page)
            self.assertIn(b'One pack per account', page)
            request.path = "/join"
            request.do_GET()
            status, page = request.reply.call_args.args
            self.assertEqual(status, 200)
            self.assertIn(b'data-sitekey="fixture-site"', page)
            self.assertIn(b'<form id="signup" method="post" action="/preview-api">', page)
            self.assertNotIn(b"{{TURNSTILE_SITE_KEY}}", page)

    def test_deletion_request_cannot_target_a_browser_supplied_identity(self):
        self.rpc.return_value = {"id": OTHER, "status": "pending"}
        (status, _), _ = self.call(
            {
                "action": "request_account_deletion",
                "token": "fixture-token",
                "user_id": OTHER,
                "confirm": "DELETE MY ACCOUNT",
            }
        )
        self.assertEqual(status, 200)
        self.rpc.assert_called_once_with("kishin_request_deletion", {"p_user": USER})

    def test_missing_confirmation_or_session_cannot_request_deletion(self):
        (status, _), _ = self.call(
            {"action": "request_account_deletion", "token": "fixture-token"}
        )
        self.assertEqual(status, 400)
        (status, _), _ = self.call(
            {"action": "request_account_deletion", "confirm": "DELETE MY ACCOUNT"}
        )
        self.assertEqual(status, 401)
        self.rpc.assert_not_called()

    def test_customer_cannot_process_deletion_or_access_closing_account_export(self):
        (status, _), _ = self.call(
            {
                "action": "owner_finish_deletion",
                "token": "fixture-token",
                "id": OTHER,
                "confirm": "PROCESS ACCOUNT DELETION",
            }
        )
        self.assertEqual(status, 403)
        self.read.return_value = [{"id": OTHER}]
        (status, _), _ = self.call(
            {"action": "export_customer", "token": "fixture-token"}
        )
        self.assertEqual(status, 403)
        self.rpc.assert_not_called()

    def test_password_reset_expires_refresh_cookie_before_logout(self):
        (status, _), request = self.call(
            {
                "action": "reset_password",
                "token": "synthetic-recovery-token",
                "password": "fictional-password-12345",
            }
        )
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", request.customer_cookie)
        self.assertIn("HttpOnly", request.customer_cookie)
        self.auth.assert_any_call(
            "/auth/v1/logout", "synthetic-recovery-token", method="POST"
        )
        self.rpc.assert_not_called()

    def test_payment_webhooks_return_retryable_errors_even_if_preview_is_locked(self):
        for method, target in (
            ("paypal_webhook", "live_checkout_service.reconcile_capture_event"),
            ("square_webhook", "square_checkout_service.reconcile"),
        ):
            request = object.__new__(self.handler)
            raw = b'{"event_type":"synthetic"}'
            request.headers = {
                "Content-Length": str(len(raw)),
                "Content-Type": "application/json",
            }
            request.rfile = io.BytesIO(raw)
            responses = []
            request.js = lambda status, data: responses.append((status, data))
            with (
                self.subTest(method=method),
                patch.dict(self.globals, {"READY": False}),
                patch(target, side_effect=RuntimeError("Local order unavailable")),
            ):
                getattr(request, method)()
            self.assertEqual(
                responses, [(503, {"error": "Reconciliation unavailable"})]
            )
        self.rpc.assert_not_called()


    def test_locked_preview_keeps_paypal_signature_verification_in_place(self):
        request = object.__new__(self.handler)
        request.path = "/webhooks/paypal"
        raw = b'{"event_type":"PAYMENT.CAPTURE.COMPLETED"}'
        request.headers = {
            "Content-Length": str(len(raw)),
            "Content-Type": "application/json",
        }
        request.rfile = io.BytesIO(raw)
        request.js = lambda status, data: (status, data)
        with patch.dict(self.globals, {"READY": False}):
            self.assertEqual(
                request.do_POST(),
                (403, {"error": "Invalid notification signature"}),
            )
        self.read.assert_not_called()
        self.rpc.assert_not_called()
