"""Offline regression tests; no network, customer data, or model calls."""
import ast
import re
import unittest
from pathlib import Path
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

    def test_credit_order_source_contract(self):
        # Static ordering check only; not an integration test of billing.
        start = source.index("review_flags=live_findings(msg,response)")
        reject = source.index('if "irrelevant_self_evaluation" in review_flags:', start)
        debit = source.index('"kishin_store_reply" if preview_balance', reject)
        self.assertLess(start, reject)
        self.assertLess(reject, debit)

if __name__ == "__main__":
    unittest.main()
