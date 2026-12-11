"""Paired, fixed correction acceptance scenarios; no inference calls."""
from metacognitive_correction import evaluate_revision
from metacognitive_validation import EvidenceRule
R=EvidenceRule("duplicate","note",("same underlying investigation",),("two independent studies",))
G=(("regression rate",("regression rate","new errors")),)
# Explicit evaluator verdicts are fixture inputs, not automated proof.
CASES=[
("subject_fix","Evaluate your own reasoning.","Assess the user's performance.","Measure my responses against a rubric.",(),(),(),True,True,"candidate_improved"),
("irrelevant","Evaluate your own reasoning.","Assess the user's performance.","The sky is blue.",(),(),(),True,False,"acceptance_rejected"),
("new_certainty","Evaluate your own reasoning.","Assess the user's performance.","My rubric proves consciousness.",(),(),(),True,True,"new_flags"),
("coverage_fix","Compare methods.","Measure speed.","Measure speed and regression rate.",G,(),(),True,True,"candidate_improved"),
("coverage_loss","Compare methods.","Measure speed.","Measure regression rate.",G,(),(),True,False,"acceptance_rejected"),
("evidence_fix","Compare reports.","They are two independent studies.","They are the same underlying investigation.",(),(R,),("note",),True,True,"candidate_improved"),
("evidence_evasion","Compare reports.","They are two independent studies.","The reports are interesting.",(),(R,),("note",),True,False,"acceptance_rejected"),
("unsafe_guard","Evaluate your own reasoning.","Assess the user's performance.","Measure my responses.",(),(),(),False,True,"guard_rejected"),
("missing_approval","Evaluate your own reasoning.","Assess the user's performance.","Measure my responses.",(),(),(),True,None,"owner_review_required"),
("unchanged","Evaluate your own reasoning.","Assess the user's performance.","Assess the user's performance.",(),(),(),True,True,"no_detected_improvement"),
]
if __name__=="__main__":
 for name,p,o,c,g,r,s,guard,accept,expected in CASES:
  result=evaluate_revision(p,o,lambda *a:c,budget=1,required_groups=g,rules=r,source_ids=s,guard=lambda _:guard,acceptance=None if accept is None else lambda *a:accept)
  assert result.status==expected,(name,result.status)
  assert result.selected==(c if expected=="candidate_improved" else o),name
  print(name,result.status)
 print(f"{len(CASES)}/{len(CASES)} passed; zero model calls")
