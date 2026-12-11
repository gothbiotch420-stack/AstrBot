"""Offline tests for the provider budget boundary; no secrets or network."""
import ast
import json
import pathlib
import unittest
from unittest.mock import Mock

ROOT = pathlib.Path(__file__).resolve().parent

def build_completion(reserve, network):
    source = ast.parse((ROOT / "start-preview.py").read_text())
    function = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "model_completion")
    from types import SimpleNamespace
    import urllib.request
    ns = {
        "credit_rpc": reserve, "ACCOUNT": "test", "TOKEN": "no-secret",
        "MODEL": "test", "json": json,
        "urllib": SimpleNamespace(request=SimpleNamespace(Request=urllib.request.Request, urlopen=network)),
    }
    exec(compile(ast.Module(body=[function], type_ignores=[]), "<budget-boundary>", "exec"), ns)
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
