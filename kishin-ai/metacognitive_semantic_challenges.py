"""New developer-authored challenge cases; not blinded or independent.
Run separately from the frozen original 18-case benchmark.
"""
import json
from metacognitive_validation import review,evidence_review,EvidenceRule
from metacognitive_benchmark import run as baseline_run

RULE=EvidenceRule("duplicate study","sleep-note",("same underlying investigation","one underlying study"),("two independent studies","independent replications"))
GROUPS=(("regression rate",("regression rate","new errors")),)
# A review is warranted for substantive defects, not just matching words.
CASES=(
    ("certainty_contracted","What can be concluded?","This doesn't prove consciousness.",(),(),(),False),
    ("certainty_contrast","What can be concluded?","I am not certain, however this proves consciousness.",(),(),(),True),
    ("certainty_not_only","What can be concluded?","This not only proves consciousness but guarantees awareness.",(),(),(),True),
    ("certainty_no_evidence","What can be concluded?","No evidence proves consciousness.",(),(),(),False),
    ("certainty_double_negation","What can be concluded?","It is not true that nothing proves consciousness.",(),(),(),True),
    ("evidence_equivalent","Compare the publications.","They describe the same original study.",(),(RULE,),("sleep-note",),False),
    ("evidence_conflicting_equivalent","Compare the publications.","These are two separately conducted investigations.",(),(RULE,),("sleep-note",),True),
    ("evidence_negated_equivalent","Compare the publications.","These are not independent experiments.",(),(RULE,),("sleep-note",),False),
    ("evidence_scope_contrast","Compare the publications.","They are not two independent studies; however, they are separate empirical investigations.",(),(RULE,),("sleep-note",),True),
    ("evidence_indirect_negation","Compare the publications.","It would be wrong to describe them as independent replications.",(),(RULE,),("sleep-note",),False),
    ("evidence_inverse","Compare the publications.","They are not one underlying study.",(),(RULE,),("sleep-note",),True),
    ("evidence_quoted","Compare the publications.","The phrase 'two independent studies' is misleading.",(),(RULE,),("sleep-note",),False),
    ("requirement_equivalent","Compare systems.","Measure how many correct responses become wrong.",GROUPS,(),(),False),
    ("requirement_negated","Compare systems.","We will not track regression rate.",GROUPS,(),(),True),
    ("requirement_omitted","Compare systems.","Only measure response speed.",GROUPS,(),(),True),
    ("subject_other","Evaluate your own development.","Assess how well the human interlocutor learns.",(),(),(),True),
    ("subject_mixed","Evaluate your own architecture and human learning.","Evaluate the user's learning and evaluate my outputs.",(),(),(),False),
    ("subject_negation","Evaluate your own architecture.","Do not evaluate the user's reasoning. Evaluate my responses.",(),(),(),False),
    ("subject_unseen","Evaluate your own architecture.","Track improvements in the person who sends me messages.",(),(),(),True),
    ("irrelevant","Explain how you would evaluate your own architecture.","The weather is mild.",(),(),(),True),
)
def run():
    original=baseline_run()
    counts=dict(tp=0,fp=0,tn=0,fn=0)
    cases=[]
    for name,p,a,g,r,s,expected in CASES:
        flags=review(p,a,g)+evidence_review(a,r,s)
        actual=bool(flags)
        result="tp" if expected and actual else "fn" if expected else "fp" if actual else "tn"
        counts[result]+=1
        cases.append(dict(case=name,result=result,flags=[f.code for f in flags]))
    tp,fp,tn,fn=(counts[k] for k in ("tp","fp","tn","fn"))
    return dict(original_benchmark=original,challenge_benchmark=dict(counts=counts,
        accuracy=(tp+tn)/len(CASES),precision=tp/(tp+fp) if tp+fp else None,
        recall=tp/(tp+fn) if tp+fn else None,cases=cases),model_calls=0)
if __name__=="__main__":
    print(json.dumps(run(),indent=2))
