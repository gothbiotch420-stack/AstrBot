"""Offline correction controller. Candidate acceptance is not proof of correctness."""
from collections import Counter
from dataclasses import dataclass
from metacognitive_validation import review, evidence_review

@dataclass(frozen=True)
class CorrectionResult:
    original: str
    candidate: str
    selected: str
    status: str
    before: tuple
    after: tuple
    revision_calls: int

def _counts(findings):
    return Counter((f.code,f.detail,f.evidence.casefold()) for f in findings)

def evaluate_revision(prompt, original, revise, *, budget=0, required_groups=(),
                      rules=(), source_ids=(), guard=None, acceptance=None, max_chars=12000):
    """Invoke a caller-supplied revision callback at most once.
    Caller must enforce the real provider quota, permissions, timeout and safety.
    Guard is mandatory for candidate acceptance and returns True on passing.
    No network, storage, deployment or model access occurs in this module itself.
    """
    if type(budget) is not int or budget not in (0,1):
        raise ValueError("Budget must be 0 or 1")
    groups=tuple((label,tuple(phrases)) for label,phrases in required_groups)
    rules=tuple(rules)
    source_ids=tuple(source_ids)
    def audit(answer):
        return tuple(review(prompt,answer,groups)+evidence_review(answer,rules,source_ids))
    before=audit(original)
    def result(status,candidate="",after=(),calls=0,selected=None):
        return CorrectionResult(original,candidate,original if selected is None else selected,status,before,after,calls)
    if not before:
        return result("no_flags")
    if budget==0 or guard is None:
        return result("review_only")
    try:
        candidate=revise(prompt,original,before)
        if not isinstance(candidate,str) or not candidate.strip() or len(candidate)>max_chars:
            return result("invalid_candidate",calls=1)
        after=audit(candidate)
        if not guard(candidate):
            return result("guard_rejected",candidate,after,1)
    except Exception:
        return result("revision_failed",calls=1)
    if _counts(after)-_counts(before):
        return result("new_flags",candidate,after,1)
    if len(after)>=len(before):
        return result("no_detected_improvement",candidate,after,1)
    # Lexical flags cannot establish relevance or preservation of correct content.
    # Require a separate evaluator to explicitly approve the original/candidate pair.
    if acceptance is None:
        return result("owner_review_required",candidate,after,1)
    try:
        approved=acceptance(prompt,original,candidate) is True
    except Exception:
        approved=False
    if not approved:
        return result("acceptance_rejected",candidate,after,1)
    return result("candidate_improved",candidate,after,1,selected=candidate)

def metrics(results):
    """Descriptive proxy measurements, not factual correction/accuracy rates."""
    results=tuple(results)
    attempted=[r for r in results if r.revision_calls]
    return {"responses":len(results),"flagged_originals":sum(bool(r.before) for r in results),
            "revision_attempts":len(attempted),
            "candidates_improved":sum(r.status=="candidate_improved" for r in results),
            "new_flags_rejected":sum(r.status=="new_flags" for r in results),
            "guard_rejected":sum(r.status=="guard_rejected" for r in results),
            "revision_failures":sum(r.status in ("revision_failed","invalid_candidate") for r in results)}

def self_test():
    p="Evaluate your own architecture."
    original="We can analyze the user's language."
    calls=[]
    def revise(prompt,answer,findings):
        calls.append(1)
        return "Evaluate my generated responses."
    assert evaluate_revision(p,original,revise).status=="review_only"
    assert not calls
    assert evaluate_revision(p,original,revise,budget=1).status=="review_only"
    good=evaluate_revision(p,original,revise,budget=1,guard=lambda s:True,acceptance=lambda p,o,c: c=="Evaluate my generated responses.")
    assert good.status=="candidate_improved" and good.selected!=original and len(calls)==1
    pending=evaluate_revision(p,original,revise,budget=1,guard=lambda s:True)
    assert pending.status=="owner_review_required" and pending.selected==original
    irrelevant=evaluate_revision(p,original,lambda *a:"The sky is blue.",budget=1,guard=lambda s:True,acceptance=lambda *a:False)
    assert irrelevant.status=="acceptance_rejected" and irrelevant.selected==original
    bad=evaluate_revision(p,original,lambda *a:"This proves consciousness.",budget=1,guard=lambda s:True)
    assert bad.status=="new_flags" and bad.selected==original
    unchanged=evaluate_revision(p,original,lambda *a:original,budget=1,guard=lambda s:True)
    assert unchanged.status=="no_detected_improvement"
    blocked=evaluate_revision(p,original,revise,budget=1,guard=lambda s:False)
    assert blocked.status=="guard_rejected" and blocked.selected==original
    empty=evaluate_revision(p,original,lambda *a:" ",budget=1,guard=lambda s:True)
    assert empty.status=="invalid_candidate"
    def broken(*args):
        raise RuntimeError("fixture")
    failed=evaluate_revision(p,original,broken,budget=1,guard=lambda s:True)
    assert failed.status=="revision_failed" and failed.revision_calls==1
    clean=evaluate_revision(p,"Evaluate my generated responses.",revise,budget=1,guard=lambda s:True)
    assert clean.status=="no_flags" and clean.revision_calls==0
    assert metrics([good,bad,unchanged,blocked,empty,failed,clean])=={
        "responses":7,"flagged_originals":6,"revision_attempts":6,
        "candidates_improved":1,"new_flags_rejected":1,"guard_rejected":1,"revision_failures":2}
if __name__=="__main__":
    self_test()
    print("Correction controller fixtures passed")
