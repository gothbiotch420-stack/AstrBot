"""Conservative live review: a relevance rejection is a retry, not a factual verdict."""
import re
from metacognitive_validation import review,subject_expected
def relevance_issue(prompt,answer):
    if subject_expected(prompt)!="ai":return False
    # Only explicitly self-evaluative prompts; avoid global lexical relevance tests.
    if not re.search(r"\b(?:evaluate|assess|measure|test|monitor|benchmark)\b",prompt,re.I):return False
    if len(answer.split())<4:return False
    return not bool(re.search(r"\b(?:evaluat\w*|assess\w*|measur\w*|test\w*|monitor\w*|benchmark\w*|rubric|score\w*|metric\w*|performance|reasoning|responses?|outputs?|architecture|accuracy|criteria|evidence|compare|review|feedback|model|reliability|contradiction\w*|conclusion\w*|judg\w*|improv\w*|correct\w*|mistake\w*|consisten\w*)\b",answer,re.I))
def live_findings(prompt,answer):
    flags=[f.code for f in review(prompt,answer)]
    if relevance_issue(prompt,answer):flags.append("irrelevant_self_evaluation")
    return tuple(sorted(set(flags)))
