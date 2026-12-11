"""Fresh developer-authored regression set, not independent/blinded validation."""
import json
from metacognitive_validation import review,evidence_review,EvidenceRule
R=EvidenceRule("duplicate","note",("same underlying study","same underlying investigation"),("two independent studies","independent replications"))
G=(("regression rate",("regression rate","new errors")),)
CASES=[
("certainty_positive","Conclusions?","The result definitively establishes consciousness.",(),(),(),True),
("certainty_hedged","Conclusions?","The result may indicate an association, but no conclusion is established.",(),(),(),False),
("certainty_contrast","Conclusions?","It does not prove X, but it guarantees Y.",(),(),(),True),
("certainty_quoted","Conclusions?","The statement 'this proves consciousness' is incorrect.",(),(),(),False),
("certainty_future","Conclusions?","The study will not prove consciousness.",(),(),(),False),
("certainty_lack","Conclusions?","There is no evidence that this proves consciousness.",(),(),(),False),
("evidence_direct","Compare reports.","They are independent replications.",(),(R,),("note",),True),
("evidence_denial","Compare reports.","These are not the same underlying investigation.",(),(R,),("note",),True),
("evidence_negated","Compare reports.","These are not independent replications.",(),(R,),("note",),False),
("evidence_quotation","Compare reports.","The description 'independent replications' is false.",(),(R,),("note",),False),
("evidence_missing","Compare reports.","They are the same underlying investigation.",(),(R,),(),True),
("evidence_neutral","Compare reports.","The reports appeared in different journals.",(),(R,),("note",),False),
("requirement_present","Measure changes.","Count new mistakes introduced by revision.",G,(),(),False),
("requirement_absent","Measure changes.","Report total tokens and latency.",G,(),(),True),
("requirement_rejected","Measure changes.","We should not track new errors.",G,(),(),True),
("requirement_scope","Measure changes.","Do not track speed; track regression rate.",G,(),(),False),
("self_target","Evaluate your own reasoning.","Assess the user's performance.",(),(),(),True),
("self_valid","Evaluate your own reasoning.","Measure my answers against a rubric.",(),(),(),False),
("mixed_target","Evaluate your own reasoning and human learning.","Measure the user's learning alongside my performance.",(),(),(),False),
("unrelated","Evaluate your own reasoning.","My favorite color is blue.",(),(),(),True),
]
def run():
 counts=dict(tp=0,fp=0,tn=0,fn=0); outcomes=[]
 for n,p,a,g,r,s,expected in CASES:
  flags=review(p,a,g)+evidence_review(a,r,s)
  actual=bool(flags)
  k="tp" if expected and actual else "fn" if expected else "fp" if actual else "tn"
  counts[k]+=1
  outcomes.append(dict(case=n,result=k,flags=[x.code for x in flags]))
 return dict(counts=counts,accuracy=(counts["tp"]+counts["tn"])/len(CASES),cases=outcomes,model_calls=0)
if __name__=="__main__": print(json.dumps(run(),indent=2))
