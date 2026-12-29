"""Offline coverage of owner budget display."""

import ast
import pathlib
import unittest
from unittest.mock import Mock

ROOT = pathlib.Path(__file__).resolve().parent


def status(calls, durable, limit=20):
    tree = ast.parse((ROOT / "start-preview.py").read_text())
    node = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == "effective_model_budget"
    )
    ns = {
        "MODEL_ATTEMPT_LIMIT": limit,
        "calls": calls,
        "credit_rpc": Mock(return_value=durable),
    }
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), "<budget-status>", "exec"), ns
    )
    return ns["effective_model_budget"](100000)


class OwnerBudget(unittest.TestCase):
    def test_durable_lower(self):
        self.assertEqual(
            status([], {"remaining": 3, "limit": 20, "seconds_until_slot": 0})[
                "remaining"
            ],
            3,
        )

    def test_local_lower(self):
        self.assertEqual(
            status(
                [99999] * 19, {"remaining": 8, "limit": 20, "seconds_until_slot": 0}
            )["remaining"],
            1,
        )

    def test_restart_does_not_restore_budget(self):
        data = status([], {"remaining": 0, "limit": 20, "seconds_until_slot": 1800})
        self.assertEqual((data["remaining"], data["seconds_until_slot"]), (0, 1800))

    def test_invalid_response(self):
        with self.assertRaises(RuntimeError):
            status([], {"remaining": 99, "limit": 20, "seconds_until_slot": 0})

    def test_application_and_database_limits_must_match(self):
        with self.assertRaises(RuntimeError):
            status(
                [], {"remaining": 20, "limit": 20, "seconds_until_slot": 0}, limit=100
            )

    def test_configured_limit_keeps_persistent_usage(self):
        data = status(
            [], {"remaining": 7, "limit": 100, "seconds_until_slot": 0}, limit=100
        )
        self.assertEqual(data["remaining"], 7)
        self.assertEqual(data["limit"], 100)

    def test_fractional_database_limit_is_invalid(self):
        with self.assertRaises(RuntimeError):
            status([], {"remaining": 10, "limit": 20.0, "seconds_until_slot": 0})


if __name__ == "__main__":
    unittest.main()


class IncreasedCapacity(unittest.TestCase):
    def test_existing_attempts_are_retained(self):
        data = status([], {"remaining": 120, "limit": 240, "seconds_until_slot": 0}, limit=240)
        self.assertEqual(data["remaining"], 120)
        self.assertEqual(data["remaining"] - 50, 70)
