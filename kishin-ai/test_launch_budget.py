"""Offline tests for the provider budget boundary; no secrets or network."""
import ast
import json
import pathlib
import re
import time
import unittest
import urllib.error
from unittest.mock import Mock

ROOT = pathlib.Path(__file__).resolve().parent

def build_completion(reserve, network):
    source = ast.parse((ROOT / "start-preview.py").read_text())
    nodes = [
        n for n in source.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        and n.name in {"model_completion", "ModelAllowanceExhausted"}
    ]
    from types import SimpleNamespace
    import urllib.request
    ns = {
        "credit_rpc": reserve, "ACCOUNT": "test", "TOKEN": "no-secret",
        "MODEL": "test", "json": json, "re": re,
        "urllib": SimpleNamespace(
            request=SimpleNamespace(Request=urllib.request.Request, urlopen=network),
            error=urllib.error,
        ),
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<budget-boundary>", "exec"), ns)
    return ns["model_completion"]

class BudgetBoundary(unittest.TestCase):
    def test_exhausted_never_calls_provider(self):
        reserve, network = Mock(return_value=False), Mock()
        complete = build_completion(reserve, network)
        with self.assertRaisesRegex(RuntimeError, "allowance exhausted"):
            complete("s", [], 10, 0.2)
        reserve.assert_called_once_with("kishin_reserve_model_attempt", {})
        network.assert_not_called()

    def test_database_failure_never_calls_provider(self):
        reserve, network = Mock(side_effect=OSError("offline")), Mock()
        with self.assertRaises(OSError):
            build_completion(reserve, network)("s", [], 10, 0.2)
        network.assert_not_called()

    def test_invalid_database_response_fails_closed(self):
        reserve, network = Mock(return_value={"allowed": True}), Mock()
        with self.assertRaises(RuntimeError):
            build_completion(reserve, network)("s", [], 10, 0.2)
        network.assert_not_called()

    def test_provider_throttling_preserves_only_valid_retry_intervals(self):
        for retry_after, wait in (("75", 75), ("invalid", 0), (None, 0)):
            with self.subTest(retry_after=retry_after):
                headers = {"Retry-After": retry_after} if retry_after is not None else {}
                response = urllib.error.HTTPError("https://fixture.invalid", 429, "Throttled", headers, None)
                reserve = Mock(return_value=True)
                network = Mock(side_effect=response)
                with self.assertRaises(RuntimeError) as exc:
                    build_completion(reserve, network)("s", [], 10, 0.2)
                self.assertEqual(exc.exception.retry_after_seconds, wait)
                reserve.assert_called_once_with("kishin_reserve_model_attempt", {})
                network.assert_called_once()

    def test_last_attempt_does_not_return_a_draft_with_unresolved_relevance_flags(self):
        source = ast.parse((ROOT / "start-preview.py").read_text())
        nodes = [
            n for n in source.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
            and n.name in {"generate", "ModelAllowanceExhausted"}
        ]
        model = Mock(return_value=("Unrelated but complete fixture draft.", "stop"))
        ns = {
            "time": time,
            "json": json,
            "MODEL_ATTEMPT_LIMIT": 1,
            "calls": [],
            "moderation": lambda: {"global": False},
            "offline_reply": lambda *_: None,
            "current_persona": lambda _: ("Fixture persona", 0.5),
            "IDENTITY_RULES": "Fixture identity",
            "model_completion": model,
            "relevance_issues": lambda *_: ["fixture topic drift"],
            **dict.fromkeys(
                (
                    "contextual_experience_query", "conversational_route", "deliberative_task",
                    "architecture_question", "multi_requirement", "obvious_experience_claim",
                    "identity_issue", "personal_grounding_issue",
                ),
                lambda *_: False,
            ),
        }
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<review-budget>", "exec"), ns)
        with self.assertRaises(ns["ModelAllowanceExhausted"]):
            ns["generate"]([{"role": "user", "content": "A fictional question"}])
        model.assert_called_once()

    def test_each_provider_attempt_reserves_slot_even_on_network_failure(self):
        reserve, network = Mock(return_value=True), Mock(side_effect=OSError("offline"))
        complete = build_completion(reserve, network)
        for _ in range(2):
            with self.assertRaises(OSError):
                complete("s", [], 10, 0.2)
        self.assertEqual(reserve.call_count, 2)
        self.assertEqual(network.call_count, 2)

if __name__ == "__main__":
    unittest.main()


class PaidReservation(unittest.TestCase):
    def test_paid_reservation_and_reset(self):
        from paid_capacity import paid_customer

        reserve = Mock(return_value=False)
        network = Mock()
        complete = build_completion(reserve, network)
        scope = paid_customer.set("fixture-user")
        try:
            with self.assertRaises(RuntimeError):
                complete("s", [], 10, 0.2)
            reserve.assert_called_once_with("kishin_reserve_paid_attempt", {"p_user": "fixture-user"})
        finally:
            paid_customer.reset(scope)
        with self.assertRaises(RuntimeError):
            complete("s", [], 10, 0.2)
        reserve.assert_called_with("kishin_reserve_model_attempt", {})
        network.assert_not_called()
