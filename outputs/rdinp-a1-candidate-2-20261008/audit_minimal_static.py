"""Static scope review and exact baseline diff; never executes endpoints/tests."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
def sha(raw):return hashlib.sha256(raw).hexdigest()
def methods(path):
    tree=ast.parse(path.read_bytes())
    return {n.name:ast.dump(n,include_attributes=False) for c in tree.body if isinstance(c,ast.ClassDef) and c.name=="CandidateTests" for n in c.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")}


def audit(out):
    baseline=json.loads((ROOT/"BASELINE-IDENTITY.json").read_bytes());checks=[]
    def check(name,condition):
        checks.append({"name":name,"pass":bool(condition)})
        if not condition:raise AssertionError(name)
    check("approved baseline identity",baseline["sourceSnapshotId"]=="sha256:4183c7e7239be7099adb929593b02bc10d4358f184678582e871a43b046e1ca0")
    diffs=[];changes=[]
    for p in baseline["source"]:
        before=ROOT/"baseline-source"/p["path"];after=ROOT/p["path"]
        check("baseline pin "+p["path"],sha(before.read_bytes())==p["sha256"])
        if before.read_bytes()!=after.read_bytes():
            changes.append({"path":p["path"],"beforeSha256":p["sha256"],"afterSha256":sha(after.read_bytes())})
            diffs.extend(difflib.unified_diff(before.read_text(encoding="utf-8").splitlines(True),after.read_text(encoding="utf-8").splitlines(True),fromfile="Candidate-1/"+p["path"],tofile="Candidate-2/"+p["path"]))
    original=methods(ROOT/"baseline-source/test_candidate.py");current=methods(ROOT/"test_candidate.py")
    check("all original 39 methods unchanged AST",original==current and len(original)==39)
    for name in ("authority.py","endpoint.py","events.py"):
        check("unchanged core "+name,(ROOT/name).read_bytes()==(ROOT/"baseline-source"/name).read_bytes())
    src=(ROOT/"initiator.py").read_text(encoding="utf-8")
    check("formal winner after upper and persist",src.index("upper=self.clock.now()")<src.index("self.state=draft")<src.index("self.winners[phase]=candidate"))
    check("clock fault distinct from ordinary request failure","except ClockError:\n            self.fail_controller" in src)
    starts=[n for n in ast.walk(ast.parse(src)) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="start" for t in n.targets)]
    check("immutable start sampled once",len(starts)==1 and ast.unparse(starts[0].value)=="self.clock.now()")
    check("initial refusal before network worker","elapsed>budget" in src and src.index("elapsed>budget")<src.index("thread=threading.Thread"))
    check("cumulative initial budget included","prefix=p[\"initialBudgetMs\"]" in (ROOT/"contracts.py").read_text(encoding="utf-8"))
    check("receipt knowledge retained separately",src.index("# Retain authenticated effect knowledge")<src.index("draft=copy.deepcopy(before)"))
    out=Path(out);out.mkdir(exist_ok=False)
    for name in ("test_minimal_fixes.py","audit_minimal_static.py"):
        raw=(ROOT/name).read_bytes();changes.append({"path":name,"beforeSha256":None,"afterSha256":sha(raw)})
        diffs.extend(difflib.unified_diff([],raw.decode().splitlines(True),fromfile="/dev/null",tofile="Candidate-2/"+name))
    diff="".join(diffs).encode()
    with (out/"EXACT-SOURCE-DIFF.patch").open("xb") as f:f.write(diff)
    result={"result":"PASS_STATIC_SCOPE_ONLY","baselineSourceSnapshotId":baseline["sourceSnapshotId"],"checks":checks,"checkCount":len(checks),"changes":changes,"diffSha256":sha(diff),"auditorSha256":sha(Path(__file__).read_bytes()),"limits":"AST/text checks plus manual path review; not proof of full program correctness","OwnerAcceptance":"PENDING","BQualified":False}
    with (out/"STATIC-SCOPE-REVIEW.json").open("xb") as f:f.write(json.dumps(result,sort_keys=True,separators=(",",":")).encode())
    print(json.dumps(result,indent=2))


if __name__=="__main__":audit(sys.argv[1])
