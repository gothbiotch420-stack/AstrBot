"""Offline regression tests; no network, customer data, or model calls."""
import ast
import json
import re
import unittest
from pathlib import Path
from unittest.mock import Mock
from live_review import live_findings
from metacognitive_validation import self_test, evidence_self_test

# Extract pure functions without importing the preview HTTP server.
source = Path(__file__).with_name("start-preview.py").read_text(encoding="utf-8")
tree = ast.parse(source)
names = {"topic_words", "relevance_issues"}
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
assert {n.name for n in nodes} == names
ns = {"re": re}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<review-functions>", "exec"), ns)
relevance_issues = ns["relevance_issues"]

class ReviewRegression(unittest.TestCase):
    def test_existing_validation(self):
        self_test()
        evidence_self_test()

    def test_empty(self):
        self.assertTrue(relevance_issues("hello", "  "))

    def test_topic_drift(self):
        self.assertTrue(relevance_issues(
            "Compare solar panels and wind turbines for residential electricity generation.",
            "My favorite movies feature haunted castles and mysterious ghosts."))

    def test_relevant(self):
        self.assertFalse(relevance_issues(
            "Compare solar panels and wind turbines for residential electricity generation.",
            "Solar panels typically suit homes better than wind turbines."))

    def test_short_paraphrase(self):
        self.assertFalse(relevance_issues(
            "Define photosynthesis.", "Plants convert sunlight into chemical energy."))

    def test_conversation(self):
        self.assertFalse(relevance_issues("hey, how are you?", "pretty good lol, you?"))

    def test_live_rejection(self):
        self.assertIn("irrelevant_self_evaluation", live_findings(
            "Evaluate your own architecture.", "I like spooky movies and haunted castles."))

    def test_live_valid(self):
        self.assertNotIn("irrelevant_self_evaluation", live_findings(
            "Evaluate your own architecture.", "Compare my responses against a fixed benchmark."))

    def test_casual_follow_up_uses_four_complete_prior_turns(self):
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "conversational_reply"
        )
        completion = Mock(return_value=("silver pairs well with that palette.", "stop"))
        context = {
            "json": json,
            "IDENTITY_RULES": "",
            "style_examples": lambda _message: [],
            "persona_read": lambda _query: [],
            "experience_query": lambda _message: False,
            "model_completion": completion,
            "style_issues": lambda *_args: [],
            "repeated_opening": lambda *_args: [],
        }
        exec(compile(ast.Module(body=[function], type_ignores=[]), "<casual-reply>", "exec"), context)
        turns = [
            {"role": role, "content": f"{role} turn {turn}"}
            for turn in range(6)
            for role in ("user", "assistant")
        ]
        latest = {"role": "user", "content": "haha, would silver work with that look?"}
        context["conversational_reply"]([*turns, latest])
        self.assertEqual(completion.call_count, 1)
        prompt, messages, _, _ = completion.call_args.args
        self.assertIn("resolve references", prompt)
        self.assertEqual(messages, [*turns[-8:], latest])

    def test_credit_order_source_contract(self):
        # Static ordering check only; not an integration test of billing.
        start = source.index("review_flags=live_findings(msg,response)")
        reject = source.index('if "irrelevant_self_evaluation" in review_flags:', start)
        debit = source.index('"kishin_store_reply" if preview_balance', reject)
        self.assertLess(start, reject)
        self.assertLess(reject, debit)

if __name__ == "__main__":
    unittest.main()


class EditorLimits(unittest.TestCase):
    def audit(self, question, answer, revised, manifest=""):
        import time

        completion = Mock(return_value=(json.dumps({"missing": ["detail"], "revised": revised}), "stop"))
        scope = dict(ns, model_completion=completion, MODEL_ATTEMPT_LIMIT=120,
                     calls=[], time=time, json=json)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "audit_answer")
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<audit>", "exec"), scope)
        result = scope["audit_answer"](question, answer, manifest)
        return result, json.loads(completion.call_args.args[1][0]["content"])

    def test_empty_manifest_never_sent_or_echoed(self):
        original = "Winter makeup with silver liner."
        result, packet = self.audit("Suggest winter makeup.", original,
                                    original + " Based on the empty manifest.")
        self.assertNotIn("manifest", packet)
        self.assertEqual(result, original)

    def test_upper_bound_applies_to_revision(self):
        original = "Winter makeup with silver liner."
        result, _ = self.audit("Suggest winter makeup under 6 words.", original,
                               "Winter makeup with bright silver liner.")
        self.assertEqual(result, original)

    def test_architecture_context_retained(self):
        _, packet = self.audit("Describe your architecture.", "An assistant.",
                               "My architecture uses tools.", "tools")
        self.assertEqual(packet["manifest"], "tools")

    def test_word_limits(self):
        from live_review import fits_request, requested_word_limit

        self.assertEqual(requested_word_limit("under 70 words."), 69)
        self.assertTrue(fits_request("at most 2 words", "winter queen"))
        self.assertFalse(fits_request("under 2 words", "winter queen"))
        self.assertIsNone(requested_word_limit("under 50 words each"))
        self.assertTrue(fits_request("What is an empty manifest?", "An empty manifest has no entries."))
