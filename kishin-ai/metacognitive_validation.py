"""Conservative, deterministic review signals; never an independent fact verifier."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Finding:
    code: str
    detail: str
    evidence: str


def locally_negated(text, start):
    """Narrow direct negation only; do not infer arbitrary clause scope."""
    prefix=text[max(0,start-100):start].lower().replace("’","'")
    # Do not cross punctuation or contrast boundaries.
    prefix=re.split(r"[.!?;,\n:]|\b(?:but|however|yet|although)\b",prefix)[-1]
    # Explicitly opposed propositions are not equivalent to their inner negation.
    if re.search(r"\bnot (?:true|correct|accurate) that\s+(?:nothing|no\s+\w+|nobody)\s*$",prefix):
        return False
    # Keep these scoped to a directly adjacent proposition, not an entire sentence.
    if re.search(r"\b(?:no (?:evidence|data|study|finding|result)(?:\s+that\s+(?:this|it|the result|the study))?|not\s+(?:\w+\s+){0,2}(?:track|measure|assess|count|evaluate|test)|(?:wrong|incorrect|misleading|inaccurate)\s+to\s+(?:describe|characterize|classify|call|refer to)\s+(?:\w+\s+){0,4}(?:as\s+)?)\s*$",prefix):
        return True
    return bool(re.search(r"\b(?:not|never|no|neither|cannot|nothing)(?:\s+(?:here|there|actually|necessarily|alone|directly|independently|a|an|the|to|be|been|being|really|does|do|did|can|could|would|will|is|are|was|were))*\s*$|(?:n't)\s*$",prefix)) and not bool(re.search(r"\bnot\s+only\s*$",prefix))


# Scoped equivalences only. No global synonym substitution: it can invert meaning.
# Each group is an explicit, reviewable family of expressions, not an inferred fact.
_EQUIVALENCES=(
    ("regression rate","new errors",
     "previously correct answer becomes incorrect",
     "previously correct answers become incorrect",
     "correct responses become wrong",
     "correct answers turn into incorrect ones",
     "new mistakes introduced by revision"),
    ("same underlying investigation","one underlying study",
     "same underlying experiment","same original study",
     "two reports of a single experiment"),
    ("two independent studies","independent replications",
     "each publication reports a separate experiment",
     "two separately conducted investigations",
     "independent experiments",
     "separate empirical investigations"),
)

def equivalent_phrases(phrases):
    """Expand only explicitly registered phrase families, without chaining."""
    original=tuple(phrases)
    keys={p.casefold() for p in original}
    expanded=list(original)
    for family in _EQUIVALENCES:
        if keys.intersection(p.casefold() for p in family):
            for phrase in family:
                if phrase.casefold() not in {p.casefold() for p in expanded}:
                    expanded.append(phrase)
    return tuple(expanded)

def subject_expected(prompt):
    """Only explicit self-evaluation requests; ambiguous requests remain unknown."""
    ai = re.search(r"\b(?:your own (?:architecture|behavior|behaviour|development|reasoning|responses)|your (?:developmental )?milestones|evaluate (?:yourself|your performance)|within your current architecture)\b", prompt, re.I)
    if not ai:
        ai = re.match(
            r"\s*(?:(?:can|could|would) you\s+)?(?:please\s+)?"
            r"(?:evaluate|assess|measure|test|monitor|benchmark)\s+"
            r"your\s+(?:reasoning|responses|outputs|accuracy|reliability|consistency|architecture|performance)\b",
            prompt,
            re.I,
        )
    human = re.search(r"\b(?:human learner|human participants|human learning|user's learning)\b", prompt, re.I)
    if ai and human:return "mixed"
    if ai:return "ai"
    if human:return "human"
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
    patterns=(pattern,r"\b(?:judge|assess|evaluate|measure|test)\s+(?:how well\s+)?(?:the\s+)?(?:person (?:communicating|interacting|chatting) with me|human interlocutor|human participant|person asking the question)\s+(?:reasons|learns|performs|communicates|thinks)\b")
    patterns=patterns+(r"\b(?:track|monitor|measure|evaluate|assess)\s+(?:progress|improvements?|changes)\s+(?:in|of)\s+(?:the\s+)?(?:person who (?:sends me messages|interacts with me)|human interlocutor|user)\b",)
    hit=next((m for p in patterns for m in re.finditer(p,answer,re.I) if not locally_negated(answer,m.start())),None)
    if expected=="ai" and hit:
        findings.append(Finding("subject_review","Check whether the proposed evaluation measures the AI rather than the human; mixed-subject tasks may be valid.",hit.group(0)))
    # Phrase matching can only flag missing lexical evidence, not semantic absence.
    for label, alternatives in required_groups:
        if not alternatives or any(not isinstance(x,str) or not x.strip() for x in alternatives):
            raise ValueError("Each requirement needs nonempty literal alternatives")
        if not _hits(answer,equivalent_phrases(alternatives)):
            findings.append(Finding("requirement_review","Check coverage: "+label,""))
    # Strong claims are candidates for review; do not infer falsity.
    for m in re.finditer(r"\b(?:proves?|guarantees?|definitively establishes?|ensures?|always results? in)\b",answer,re.I):
        if locally_negated(answer,m.start()) or _inside_rejected_quote(answer,m):continue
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
    assert not review("What is known?","Nothing here proves consciousness.")
    assert not review("What is known?","This does not prove consciousness.")
    assert review("What is known?","This is uncertain, but it proves consciousness.")
    assert subject_expected("Evaluate your own architecture and human learning.")=="mixed"
    assert review("Evaluate your own architecture.","Judge how well the person communicating with me reasons.")
    assert not review("Compare systems","Count cases where a previously correct answer becomes incorrect.",[("regression rate",("regression rate","new errors"))])
    assert review("Question"," ")[0].code=="empty_answer"
    try:
        review("Question","Answer",[("invalid",("",))])
    except ValueError:
        pass
    else:
        raise AssertionError("Empty alternatives accepted")


@dataclass(frozen=True)
class EvidenceRule:
    """Owner-reviewed, scope-specific phrase alternatives, not inferred facts."""
    key: str
    source_id: str
    supported: tuple
    conflicting: tuple

def _inside_rejected_quote(text, match):
    # Conservative: match only a paired quoted span within the same sentence.
    # A quote by itself is not rejection.
    for q in re.finditer(r"""(?:'[^'\n]{1,150}'|"[^"\n]{1,150}"|“[^”\n]{1,150}”|‘[^’\n]{1,150}’)\s+(?:is|was|would be)\s+(?:misleading|incorrect|wrong|inaccurate|false)\b""",text,re.I):
        if q.start()<=match.start()<match.end()<=q.end():
            return True
    return False

def _rejected_quote(text, match):
    before=text[:match.start()].rstrip()
    after=text[match.end():].lstrip()
    if not before or not after or before[-1] not in "'\"“‘" or after[0] not in "'\"”’":
        return False
    return bool(re.match(r"['\"”’]\s+(?:is|was|would be)\s+(?:misleading|incorrect|wrong|inaccurate|false)\b",after,re.I))

def _hits(text, phrases):
    return [p for p in phrases if any(not locally_negated(text,m.start()) and not _rejected_quote(text,m) for m in re.finditer(r"(?<!\w)"+re.escape(p)+r"(?!\w)",text,re.I))]

def _negated_hits(text, phrases):
    return [p for p in phrases if any(locally_negated(text,m.start()) for m in re.finditer(r"(?<!\w)"+re.escape(p)+r"(?!\w)",text,re.I))]

def evidence_review(answer, rules, available_source_ids):
    """Audit explicit scoped rules against actually supplied references.
    A missing reference is not proof of falsity. Phrase hits require human review.
    Never automatically change an answer or treat approval as independent verification.
    """
    findings=[]
    available=set(available_source_ids)
    seen=set()
    for rule in rules:
        if not rule.key or not rule.source_id or rule.key in seen:
            raise ValueError("Rules require unique keys and source identifiers")
        seen.add(rule.key)
        for group in (rule.supported,rule.conflicting):
            if not group or any(not isinstance(p,str) or not p.strip() for p in group):
                raise ValueError("Rules require nonempty phrase alternatives")
        supported=equivalent_phrases(rule.supported)
        conflicting=equivalent_phrases(rule.conflicting)
        if set(p.casefold() for p in supported)&set(p.casefold() for p in conflicting):
            raise ValueError("Supported and conflicting phrases must differ")
        supports=_hits(answer,supported)
        conflicts=_hits(answer,conflicting)
        denied_support=_negated_hits(answer,supported)
        if supports and conflicts:
            findings.append(Finding("contradiction_review","Check apparent conflicting statements about "+rule.key+"; quotation, negation or contrasting conditions may explain them.", " | ".join(supports+conflicts)))
        if denied_support and rule.source_id in available and not conflicts:
            findings.append(Finding("evidence_conflict_review","Check explicit denial of a supplied reference for "+rule.key+"."," | ".join(denied_support)))
        if conflicts and rule.source_id in available:
            findings.append(Finding("evidence_conflict_review","Check apparent conflict with supplied reference "+rule.source_id+" for "+rule.key+"."," | ".join(conflicts)))
        if (supports or conflicts) and rule.source_id not in available:
            findings.append(Finding("reference_missing_review","Expected reference was not supplied for "+rule.key+"; verify attribution, not truth."," | ".join(supports+conflicts)))
    return findings

def evidence_self_test():
    rule=EvidenceRule("duplicate study","sleep-note",("same underlying investigation","one underlying study"),("independent replications","two independent studies"))
    assert not evidence_review("These represent one underlying study.",[rule],["sleep-note"])
    assert [f.code for f in evidence_review("They are two independent studies.",[rule],["sleep-note"])]==["evidence_conflict_review"]
    assert [f.code for f in evidence_review("They represent one underlying study and two independent studies.",[rule],["sleep-note"])]==["contradiction_review","evidence_conflict_review"]
    assert [f.code for f in evidence_review("They represent one underlying study.",[rule],[])]==["reference_missing_review"]
    assert not evidence_review("The two publications appeared in different years.",[rule],["sleep-note"])
    assert not evidence_review("They are not two independent studies.",[rule],["sleep-note"])
    assert evidence_review("Each publication reports a separate experiment.",[rule],["sleep-note"])[0].code=="evidence_conflict_review"
    assert not evidence_review("They are two reports of a single experiment.",[rule],["sleep-note"])
    assert evidence_review("They are not one underlying study, but two independent studies.",[rule],["sleep-note"])[0].code=="evidence_conflict_review"
    try:
        evidence_review("x",[EvidenceRule("bad","s",("x",),("X",))],["s"])
    except ValueError:
        pass
    else:
        raise AssertionError("Overlapping rules accepted")

if __name__=="__main__":
    self_test()
    evidence_self_test()
    print("Deterministic review signal fixtures passed")
