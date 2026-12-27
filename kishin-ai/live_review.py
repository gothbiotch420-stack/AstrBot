"""Conservative live review: a relevance rejection is a retry, not a factual verdict."""

import re

from metacognitive_validation import review, subject_expected


def relevance_issue(prompt, answer):
    explanation = bool(re.search(r"\bexplain your (?:own )?reasoning\b", prompt, re.I))
    expected = subject_expected(prompt)
    if expected == "mixed" or (expected != "ai" and not explanation):
        return False
    # Only explicitly self-evaluative prompts; avoid global lexical relevance tests.
    if not explanation and not re.search(
        r"\b(?:evaluate|assess|measure|test|monitor|benchmark)\b", prompt, re.I
    ):
        return False
    # Uncertainty is a valid response. Let the existing empty-answer check handle silence.
    if not answer.strip():
        return False
    if re.search(
        r"\b(?:I (?:do not|don't|cannot|can't) (?:know|tell|explain)|not (?:sure|enough (?:information|context)))\b",
        answer,
        re.I,
    ):
        return False
    if explanation and re.search(
        r"\b(?:because|therefore|inferred|deduced|premise|assumption|calculated|added|subtracted|multiplied|divided)\b",
        answer,
        re.I,
    ):
        return False
    return not bool(
        re.search(
            r"\b(?:evaluat\w*|assess\w*|measur\w*|test\w*|monitor\w*|benchmark\w*|rubric|score\w*|metric\w*|performance|reasoning|responses?|outputs?|architecture|accuracy|criteria|evidence|compare|review|feedback|model|reliability|repeatab\w*|reproducib\w*|contradiction\w*|conclusion\w*|judg\w*|improv\w*|correct\w*|mistake\w*|consisten\w*)\b",
            answer,
            re.I,
        )
    )


def live_findings(prompt, answer):
    flags = [f.code for f in review(prompt, answer)]
    if relevance_issue(prompt, answer):
        flags.append("irrelevant_self_evaluation")
    return tuple(sorted(set(flags)))


def requested_word_limit(question):
    """Return a total word ceiling only for explicit upper bounds."""
    match = re.search(
        r"\b(under|fewer than|less than|at most|no more than|up to|within)\s+"
        r"([1-9]\d{0,3})\s+words?\b(?!\s+(?:per|each|for each|or more)\b)",
        question, re.I,
    )
    if not match:
        return None
    count = int(match[2])
    if match[1].lower() in ("under", "fewer than", "less than"):
        count -= 1
    return count or None


def review_artifact(question, answer):
    """Identify editor boilerplate without censoring discussions of manifests."""
    return "manifest" not in question.lower() and bool(re.search(
        r"\b(?:empty|supplied|provided|capability) manifest\b", answer, re.I
    ))


def fits_request(question, answer):
    limit = requested_word_limit(question)
    return not review_artifact(question, answer) and (
        limit is None or len(answer.split()) <= limit
    )
