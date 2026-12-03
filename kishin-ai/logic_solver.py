"""Bounded deterministic verification. No eval, external access, or model calls."""
import re
import itertools

def solve_locations(question):
    """Recognize a narrow, explicit single-item room puzzle. Reject ambiguous input."""
    if len(question)>3500 or not re.search(r"\bexactly one contains\b",question,re.I):
        return None
    target=re.search(r"\bexactly one statement is true\b",question,re.I)
    if not target:return None
    matches=list(re.finditer(r"(?im)^\s*Room\s+([A-Z])\s*:\s*(?:The\s+)?([a-z ]+?)\s+is\s+(not\s+)?in\s+Room\s+([A-Z])\s*\.?\s*$",question))
    if not 2<=len(matches)<=8:return None
    labels=[m.group(1).upper() for m in matches]
    if len(set(labels))!=len(labels):return None
    items={m.group(2).strip().lower() for m in matches}
    if len(items)!=1 or any(m.group(4).upper() not in labels for m in matches):return None
    # Require the declared room list to match the parsed statements.
    intro=question[:matches[0].start()]
    declared=re.search(r"\brooms\s*:\s*([A-Z](?:\s*,\s*[A-Z])*(?:\s*,?\s*and\s+[A-Z])?)\s*\.",intro,re.I)
    if not declared:return None
    room_list=re.findall(r"\b[A-Z]\b",declared.group(1),re.I)
    if set(x.upper() for x in room_list)!=set(labels):return None
    # Do not solve if there are unparsed statement lines or extra constraints.
    if len(re.findall(r"(?im)^\s*Room\s+[A-Z]\s*:",question))!=len(matches):return None
    tail=question[matches[-1].end():]
    if not re.fullmatch(r"\s*Exactly one statement is true\.\s*(?:Determine|Find|Which|Identify|Where)[^?]*[.?]?\s*",tail,re.I):return None
    table=[]
    for location in labels:
        truth=[(location==m.group(4).upper()) != bool(m.group(3)) for m in matches]
        table.append((location,truth,sum(truth)))
    solutions=[location for location,_,count in table if count==1]
    lines=["Checking every possible location against the stated conditions:","| Location | "+" | ".join("Statement "+x for x in labels)+" | True count |","| "+" | ".join(["---"]*(len(labels)+2))+" |"]
    for location,truth,count in table:
        lines.append("| Room "+location+" | "+" | ".join("True" if t else "False" for t in truth)+" | "+str(count)+" |")
    if len(solutions)==1:lines.append("Only Room "+solutions[0]+" satisfies exactly one true statement. The "+next(iter(items))+" is in Room "+solutions[0]+".")
    elif solutions:lines.append("The conditions allow multiple locations: "+", ".join("Room "+x for x in solutions)+". A unique answer cannot be established.")
    else:lines.append("No location satisfies the conditions; the premises are inconsistent.")
    return "\n".join(lines)

def solve_arithmetic(question):
    """Only explicitly requested bounded integer arithmetic; no expression execution."""
    m=re.fullmatch(r"\s*(?:calculate|compute|evaluate|what is)\s+(-?\d{1,8})\s*([+*/-])\s*(-?\d{1,8})\s*[?.]?\s*",question,re.I)
    if not m:return None
    a,b=int(m.group(1)),int(m.group(3))
    op=m.group(2)
    if op=="/":
        if b==0:return "Division by zero is undefined."
        from fractions import Fraction
        result=Fraction(a,b)
    else:result={"+":lambda:a+b,"-":lambda:a-b,"*":lambda:a*b}[op]()
    return f"{a} {op} {b} = {result}."

def solve_supported(question):
    return solve_locations(question) or solve_arithmetic(question)

def self_test():
    q="""A library has three locked rooms: A, B, and C. Exactly one contains a valuable manuscript. Each door has a statement:

Room A: The manuscript is in Room B.
Room B: The manuscript is not in Room C.
Room C: The manuscript is not in Room B.

Exactly one statement is true. Determine which room contains the manuscript, explain your reasoning, and verify that your conclusion satisfies every condition."""
    assert "Only Room C" in solve_supported(q)
    assert solve_supported(q.replace("not in Room C","in Room C")) is not None
    assert solve_supported(q.replace("Exactly one statement is true.","Exactly two statements are true.")) is None
    assert solve_supported("calculate 12 * 7")=="12 * 7 = 84."
    assert solve_supported("calculate 1 / 0")=="Division by zero is undefined."
    assert solve_supported("calculate __import__('os')") is None

if __name__=="__main__":
    self_test()
    print("Deterministic solver checks passed")
