"""Conservative, deterministic review signals; never an independent fact verifier."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Finding:
    code: str
    detail: str
    evidence: str

def subject_expected(prompt):
    """Only explicit self-evaluation requests; ambiguous requests remain unknown."""
    if re.search(r"\b(?:your own (?:architecture|behavior|behaviour|development|reasoning|responses)|your (?:developmental )?milestones|evaluate (?:yourself|your performance)|within your current architecture)\b", prompt, re.I):
        return "ai"
    if re.search(r"\b(?:human learner|human participants|human learning|user's learning)\b", prompt, re.I):
        return "human"
    return "unknown"

def review(prompt, answer, required_groups=()):
    """Return review hints, not scores or automatic corrections.
    required_groups: iterable of (label, alternative literal phrases).
    Labels and alternatives must be explicitly defined by the evaluator.
    """
    findings=[]
    if not answer.strip():
        return [Finding("empty_answer","No response text.","")]
    # Restrict subject mismatch to clear evaluation verbs and human targets.
    expected=subject_expected(prompt)
    pattern=r"\b(?:evaluate|evaluating|assess|assessing|analyze|analyzing|measure|measuring|monitor|monitoring)\s+(?:the\s+)?(?:human(?:'s)?|user(?:'s)?)\s+(?:own\s+)?(?:language|behavior|behaviour|personality|reasoning|performance|learning|identity)\b"
    hit=re.search(pattern,answer,re.I)
    if expected=="ai" and hit:
        findings.append(Finding("subject_review","Check whether the proposed evaluation measures the AI rather than the human; mixed-subject tasks may be valid.",hit.group(0)))
    # Phrase matching can only flag missing lexical evidence, not semantic absence.
    for label, alternatives in required_groups:
        if not alternatives or any(not isinstance(x,str) or not x.strip() for x in alternatives):
            raise ValueError("Each requirement needs nonempty literal alternatives")
        if not any(re.search(r"(?<!\w)"+re.escape(x)+r"(?!\w)",answer,re.I) for x in alternatives):
            findings.append(Finding("requirement_review","Check coverage: "+label,""))
    # Strong claims are candidates for review; do not infer falsity.
    for m in re.finditer(r"\b(?:proves|guarantees|definitively establishes|ensures|always results in)\b",answer,re.I):
        findings.append(Finding("certainty_review","Check whether the strength of this claim is supported by evidence.",m.group(0)))
    return findings

def self_test():
    assert subject_expected("Identify your developmental milestones and evaluate your own behavior.")=="ai"
    assert subject_expected("Explain the role of humans in research.")=="unknown"
    assert subject_expected("Evaluate human learning.")=="human"
    assert any(f.code=="subject_review" for f in review("Evaluate your own architecture","We can analyze the user's language and behavior."))
    assert not review("Evaluate human learning","We can analyze the user's learning.")
    assert not review("Evaluate your own architecture","We can evaluate my generated responses.")
    assert any(f.code=="requirement_review" for f in review("Compare systems","Use a baseline.",[("regression rate",("regression rate","new errors"))]))
    assert not review("Compare systems","Measure NEW ERRORS.",[("regression rate",("regression rate","new errors"))])
    assert any(f.code=="certainty_review" for f in review("What is known?","This proves consciousness."))
    assert review("Question"," ")[0].code=="empty_answer"
    try:
        review("Question","Answer",[("invalid",("",))])
    except ValueError:
        pass
    else:
        raise AssertionError("Empty alternatives accepted")

if __name__=="__main__":
    self_test()
    print("Deterministic review signal fixtures passed")
