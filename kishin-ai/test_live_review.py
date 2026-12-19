import unittest

from live_review import live_findings, relevance_issue


class Review(unittest.TestCase):
    def test_obviously_unrelated(self):
        for answer in [
            "The weather is mild today.",
            "My favorite color is blue.",
            "A red rose grows in the garden.",
        ]:
            self.assertTrue(relevance_issue("Evaluate your own reasoning.", answer))

    def test_direct_self_evaluation_without_own(self):
        for prompt in (
            "Assess your reasoning.",
            "Could you please benchmark your responses?",
            "Measure your consistency.",
        ):
            with self.subTest(prompt=prompt):
                self.assertTrue(relevance_issue(prompt, "The weather is mild today."))
                self.assertFalse(relevance_issue(prompt, "Check repeatability across several runs."))

    def test_quoted_requests_and_mixed_subjects_are_not_rejected(self):
        for prompt in (
            'Write a scene where someone says "assess your reasoning."',
            "Assess your reasoning and explain how a human learner might react.",
            "Explain your reasoning about the effects on human participants in your own responses.",
        ):
            with self.subTest(prompt=prompt):
                self.assertFalse(relevance_issue(prompt, "Start with the classroom example."))

    def test_relevant_paraphrase(self):
        for answer in [
            "Measure my outputs against a rubric.",
            "Compare my answers with expected results.",
            "Use feedback to identify contradictions.",
        ]:
            self.assertFalse(relevance_issue("Evaluate your own reasoning.", answer))

    def test_not_general_chat(self):
        self.assertFalse(
            relevance_issue(
                "Tell me about your favorite color.", "My favorite color is blue."
            )
        )

    def test_subject_signal(self):
        self.assertIn(
            "subject_review",
            live_findings(
                "Evaluate your own reasoning.", "Assess the user's performance."
            ),
        )

    def test_certainty_signal(self):
        self.assertIn(
            "certainty_review",
            live_findings("What is established?", "This proves consciousness."),
        )


class ExplanationReview(unittest.TestCase):
    def test_unrelated_explanation(self):
        for prompt in ("Explain your reasoning.", "Explain your own reasoning."):
            for answer in ("The sky is blue.", "Blue sky."):
                self.assertIn(
                    "irrelevant_self_evaluation", live_findings(prompt, answer)
                )

    def test_reasoning_paraphrases(self):
        for answer in (
            "I added two and two to get four.",
            "The evidence supports my conclusion.",
            "I don't know.",
            "I'm not sure.",
        ):
            self.assertNotIn(
                "irrelevant_self_evaluation",
                live_findings("Explain your reasoning.", answer),
            )

    def test_context_is_required_for_general_explanations(self):
        for prompt in (
            "Explain photosynthesis.",
            "Explain your favorite color.",
            "Why is the sky blue?",
        ):
            self.assertNotIn(
                "irrelevant_self_evaluation",
                live_findings(prompt, "Plants absorb light."),
            )

    def test_short_evaluation(self):
        self.assertIn(
            "irrelevant_self_evaluation",
            live_findings("Evaluate your own architecture.", "Blue sky."),
        )
        self.assertNotIn(
            "irrelevant_self_evaluation",
            live_findings("Evaluate your own architecture.", "Measure accuracy."),
        )


if __name__ == "__main__":
    unittest.main()
