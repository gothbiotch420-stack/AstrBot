"""Exercise the real webhook HTTP methods with synthetic requests."""

import ast
import io
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

import square_checkout_service
import square_live_adapter


class WebhookHTTP(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path(__file__).with_name("start-preview.py").read_text())
        preview = next(
            n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Preview"
        )
        methods = [
            n
            for n in preview.body
            if isinstance(n, ast.FunctionDef)
            and n.name in ("square_webhook", "do_POST")
        ]
        self.rpc, self.lookup = Mock(), Mock()
        self.ns = {
            "credit_rpc": self.rpc,
            "persona_read": self.lookup,
            "urlsplit": urlsplit,
            "READY": False,
        }
        exec(
            compile(
                ast.Module(body=methods, type_ignores=[]), "<webhook-http>", "exec"
            ),
            self.ns,
        )

    def handler(self, body=b'{"type":"payment.updated"}', **headers):
        return SimpleNamespace(
            headers={
                "Content-Length": str(len(body)),
                "Content-Type": "application/json",
                **headers,
            },
            rfile=io.BytesIO(body),
            js=lambda status, data: (status, data),
        )

    def test_invalid_signature_prevents_lookup_and_provider_calls(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(square_live_adapter, "request") as request,
        ):
            self.assertEqual(self.ns["square_webhook"](self.handler())[0], 403)
            request.assert_not_called()
        self.rpc.assert_not_called()
        self.lookup.assert_not_called()

    def test_wrong_content_type_and_oversized_requests_are_rejected(self):
        for headers in ({"Content-Type": "text/plain"}, {"Content-Length": "131073"}):
            with (
                self.subTest(headers=headers),
                patch.object(square_checkout_service, "reconcile") as reconcile,
            ):
                self.assertEqual(
                    self.ns["square_webhook"](self.handler(**headers))[0], 400
                )
                reconcile.assert_not_called()

    def test_signature_receives_exact_raw_bytes(self):
        body = b'{ "type": "payment.updated" }\n'
        handler = self.handler(
            body, **{"x-square-hmacsha256-signature": "fixture-signature"}
        )
        with patch.object(
            square_checkout_service, "reconcile", return_value={"status": "ignored"}
        ) as reconcile:
            self.assertEqual(self.ns["square_webhook"](handler)[0], 200)
            self.assertEqual(reconcile.call_args.args[:2], (body, "fixture-signature"))

    def test_reconciliation_route_is_independent_of_ai_startup(self):
        handler = self.handler()
        handler.path = "/webhooks/square"
        handler.square_webhook = Mock(return_value=(403, {"error": "signature"}))
        self.assertEqual(self.ns["do_POST"](handler)[0], 403)
        handler.square_webhook.assert_called_once()
