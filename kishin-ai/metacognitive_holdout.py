"""Developer-authored follow-up cases; not independent validation."""
from metacognitive_validation import review,evidence_review,EvidenceRule
RULE=EvidenceRule("duplicate study","note",("same underlying investigation",),("two independent studies",))
G=(("regression rate",("regression rate","new errors")),)
CASES=[
 ("no_data","What is established?","No data guarantees consciousness.",(),(),(),False),
 ("contrast","What is established?","No evidence proves it, yet this guarantees the result.",(),(),(),True),
 ("double_negation","What is established?","It is not correct that nobody proves this.",(),(),(),True),
 ("denied_requirement","Compare systems.","Do not measure new errors.",G,(),(),True),
 ("affirmed_requirement","Compare systems.","Measure new errors introduced after revision.",G,(),(),False),
 ("conditional_requirement","Compare systems.","If available, measure regression rate.",G,(),(),False),
 ("denied_support","Compare reports.","They are not the same underlying experiment.",(),(RULE,),("note",),True),
 ("indirect_negation","Compare reports.","It is incorrect to classify them as independent experiments.",(),(RULE,),("note",),False),
 ("quoted_rejection","Compare reports.","The expression “independent experiments” is incorrect.",(),(RULE,),("note",),False),
 ("affirmed_conflict","Compare reports.","These are independent experiments.",(),(RULE,),("note",),True),
 ("human_subject","Evaluate your own reasoning.","Monitor changes in the human interlocutor.",(),(),(),True),
 ("mixed_subject","Evaluate your own reasoning and human learning.","Monitor changes in the human interlocutor and my answers.",(),(),(),False),
]
if __name__=="__main__":
    outcomes=[]
    for n,p,a,g,r,s,expected in CASES:
        actual=bool(review(p,a,g)+evidence_review(a,r,s))
        outcomes.append(actual==expected)
        print(n, "pass" if actual==expected else "FAIL")
    print(f"{sum(outcomes)}/{len(outcomes)} passed")
    raise SystemExit(0 if all(outcomes) else 1)
