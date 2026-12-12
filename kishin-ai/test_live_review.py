import unittest
from live_review import relevance_issue,live_findings
class Review(unittest.TestCase):
 def test_obviously_unrelated(self):
  for answer in ["The weather is mild today.","My favorite color is blue.","A red rose grows in the garden."]:
   self.assertTrue(relevance_issue("Evaluate your own reasoning.",answer))
 def test_relevant_paraphrase(self):
  for answer in ["Measure my outputs against a rubric.","Compare my answers with expected results.","Use feedback to identify contradictions."]:
   self.assertFalse(relevance_issue("Evaluate your own reasoning.",answer))
 def test_not_general_chat(self):
  self.assertFalse(relevance_issue("Tell me about your favorite color.","My favorite color is blue."))
 def test_subject_signal(self):
  self.assertIn("subject_review",live_findings("Evaluate your own reasoning.","Assess the user's performance."))
 def test_certainty_signal(self):
  self.assertIn("certainty_review",live_findings("What is established?","This proves consciousness."))
if __name__=="__main__":unittest.main()
