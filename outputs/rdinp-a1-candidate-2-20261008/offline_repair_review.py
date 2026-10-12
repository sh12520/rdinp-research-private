"""Second saved-byte repair review: no protocol/test/reviewer imports or execution.

Independent source/run identities, immutable baseline objects, test discovery,
client SQLite/event witnesses and arithmetic. SQLite is private in-memory only.
Private negative controls never change a saved file. Not whole-program proof.
"""
import ast
import base64
import copy
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import traceback

ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def canon(v):
    if v is None:return b"null"
    if type(v) is bool:return b"true" if v else b"false"
    if type(v) is int:
        if abs(v)>9007199254740991:raise ValueError("unsafe integer")
        return str(v).encode()
    if type(v) is str:
        if any(0xD800<=ord(c)<=0xDFFF for c in v):raise ValueError("surrogate")
        return json.dumps(v,ensure_ascii=False,separators=(",",":")).encode()
    if type(v) is list:return b"["+b",".join(map(canon,v))+b"]"
    if type(v) is dict:return b"{"+b",".join(canon(k)+b":"+canon(v[k]) for k in sorted(v,key=lambda k:k.encode("utf-16-be")))+b"}"
    raise ValueError("integer/scalar JSON only")
def methods(p,klass):
    t=ast.parse(Path(p).read_bytes())
    return {n.name:ast.dump(n,include_attributes=False) for c in t.body if isinstance(c,ast.ClassDef) and c.name==klass for n in c.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")}
def sqlstate(p):
    db=sqlite3.connect(":memory:")
    try:
        db.deserialize(Path(p).read_bytes());db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise AssertionError("SQLite integrity")
        return json.loads(db.execute("SELECT state FROM client WHERE id=1").fetchone()[0])
    finally:db.close()
def rows(p):return [json.loads(b) for b in p.read_bytes().splitlines()]

def fault_invariant(state,ev,phase):
    if phase in state["winners"]:raise AssertionError("ghost winner")
    if state["terminal"]["confirmationComplete"]:raise AssertionError("fault confirmed")
    fault=next(e for e in ev if e["event"]=="CONTROLLER_FAULT")
    if any(e["event"]=="SEND_ACTUAL" and e["ordinal"]>fault["ordinal"] for e in ev):raise AssertionError("post-fault send")
def initial_invariant(state,ev,budget):
    ready=next(e for e in ev if e["event"]=="INITIAL_READY")
    if ready["startNs"]!=state["startNs"] or ready["observedNs"]!=state["initialReadyNs"]:raise AssertionError("initial origin mismatch")
    if state["initialReadyNs"]-state["startNs"]>budget and any(e["event"]=="SEND_ACTUAL" for e in ev):raise AssertionError("initial overrun sent")

def review(run):
    run=Path(run).resolve();checks=[];witnesses=[];controls=[]
    def check(n,b):
        checks.append({"name":n,"pass":bool(b)})
        if not b:raise AssertionError(n)
    ident=read(run/"identity.json");manifest=read(run/"run-manifest.json");receipt=read(run/"run-receipt.json")
    check("source manifest digest",ident["sourceSnapshotId"]=="sha256:"+sha(canon(ident["source"])))
    check("run manifest digest",receipt["runArtifactId"]=="sha256:"+sha((run/"run-manifest.json").read_bytes()))
    check("identity chain",ident["sourceSnapshotId"]==manifest["sourceSnapshotId"]==receipt["sourceSnapshotId"] and ident["revision"]=="RDINP-A1-CANDIDATE-2" and ident["gitHead"] is None)
    for item in manifest["artifacts"]:
        p=Path(item["path"]);check("safe run path "+str(p),not p.is_absolute() and ".." not in p.parts)
        raw=(run/p).read_bytes();check("run pin "+str(p),sha(raw)==item["sha256"] and len(raw)==item["bytes"])
    for item in ident["source"]:
        raw=(run/"source"/item["path"]).read_bytes()
        check("captured/live source "+item["path"],sha(raw)==item["sha256"] and raw==(ROOT/item["path"]).read_bytes())
    base=read(ROOT/"BASELINE-IDENTITY.json")
    old=ROOT.parent/"rdinp-a1-candidate-20261008";arc=old/"candidate-archive-v1"
    am=read(arc/"MANIFEST.json")
    check("original archive identity",sha((arc/"MANIFEST.json").read_bytes())=="9f1cbb5c4f6b93a68ae4a9c4fd8e606687f7c65ccf51f492b6a46f81ee610b71")
    for item in am["entries"]:
        raw=(arc/"objects/sha256"/item["sha256"]).read_bytes()
        check("original archive object "+item["path"],sha(raw)==item["sha256"] and len(raw)==item["bytes"])
        if item["path"].startswith(("runs/","reviews/")) or item["path"] in {p["path"] for p in base["source"]}:
            check("original frozen source/evidence file "+item["path"],raw==(old/item["path"]).read_bytes())
    # Reporting metadata was finalized AFTER the original leaf seal; its own
    # immutable external envelope, not an earlier leaf copy, is its reference.
    delivery=old/"delivery-v1";dm=read(delivery/"MANIFEST.json")
    check("original delivery identity",sha((delivery/"MANIFEST.json").read_bytes())=="49205e34a20b97f50934d6f087121dc809e5318cd09489ab30ca8cf2061dbe44")
    for item in dm["entries"]:
        raw=(delivery/"objects/sha256"/item["sha256"]).read_bytes()
        check("original delivery object/live file "+item["path"],sha(raw)==item["sha256"] and len(raw)==item["bytes"] and raw==(old/item["path"]).read_bytes())
    check("original accepted submission run",sha((old/"runs/20261008T094027Z-be8db6aa/run-manifest.json").read_bytes())=="d7f81937930e854783a6248f514af35c9c89e2759db8377c3c5bca1d4fa35022")
    for item in base["source"]:check("baseline source pin "+item["path"],sha((ROOT/"baseline-source"/item["path"]).read_bytes())==item["sha256"])
    original=methods(ROOT/"baseline-source/test_candidate.py","CandidateTests")
    check("original 39 method bodies unchanged",original==methods(run/"source/test_candidate.py","CandidateTests") and len(original)==39)
    extra=methods(run/"source/test_minimal_fixes.py","MinimalFixTests")
    execution=read(run/"execution.json");stderr=base64.b64decode(execution["stderrBase64"]).decode()
    passed=re.findall(r"^(test_\w+) \(.*\) \.\.\. ok\s*$",stderr,re.M)
    expected=set(extra) if ident["suite"]=="TARGETED" else set(original)|set(extra)
    check("exact discovered methods and exits",set(passed)==expected and len(passed)==len(expected) and execution["exitCode"]==manifest["exitCode"]==receipt["exitCode"]==0)
    check("reported method count",int(re.search(r"Ran (\d+) tests",stderr)[1])==len(expected))
    check("actual static count correction",len(read(old/"phase1-static-audit-v3.json")["checks"])==21 and len(read(ROOT/"phase1-static-audit-v1.json")["checks"])==22)
    pairs={"test_b01_intent_single_post_store_clock_error_then_recovers":"INTENT_INITIAL","test_b01_commit_single_post_store_clock_error_keeps_receipt":"COMMIT_INITIAL","test_b01_confirm_clock_error_keeps_previous_success":"COMMIT_REPLAY","test_b01_preempted_draft_and_transient_error_no_ghost":"INTENT_INITIAL","test_b01_competing_attempts_cannot_rescue_failed_controller":"INTENT_INITIAL","test_b01_winner_persist_exception_before_and_after_commit":"COMMIT_INITIAL"}
    for name,phase in pairs.items():
        case=next((run/"cases").glob(name+"-*"))
        for fixture in sorted(case.glob("fixture-*")):
            state=sqlstate(fixture/"client.sqlite");ev=rows(fixture/"client.events.jsonl")
            fault_invariant(state,ev,phase)
            check("sticky fault saved "+name,state["controllerFault"] in ("CLOCK","WINNER_PERSIST_ERROR"))
            expected_effect="COMMITTED" if phase.startswith("COMMIT") else "NO_COMMIT_SENT"
            check("effect knowledge preserved "+name,state["effectKnowledge"]==state["terminal"]["effectKnowledge"]==expected_effect)
            if phase.startswith("COMMIT"):check("receipt retained "+name,state["receipt"] is not None and state["receipt"]["status"]=="COMMITTED")
            next_phase={"INTENT_INITIAL":"INTENT_REPLAY","COMMIT_INITIAL":"COMMIT_REPLAY"}.get(phase)
            if next_phase:check("no next phase "+name,not any(e["event"]=="SEND_ACTUAL" and e.get("phase")==next_phase for e in ev))
            witnesses.append({"case":fixture.relative_to(run).as_posix(),"fault":state["controllerFault"],"absentWinner":phase,"effectKnowledge":state["effectKnowledge"]})
            bad=copy.deepcopy(state);bad["winners"][phase]={"attempt":0}
            try:fault_invariant(bad,ev,phase)
            except AssertionError as e:check("private ghost negative control",str(e)=="ghost winner")
            else:raise AssertionError("ghost accepted")
    controls.append({"name":"PRIVATE_STATE_GHOST_WINNER","rejected":True,"savedEvidenceModified":False})
    case=next((run/"cases").glob("test_b01_process_exit_during_provisional_commit-*"));fixture=case/"fixture-0"
    state=sqlstate(fixture/"crash-client.sqlite");check("private draft crash durable evidence",state["receipt"]["status"]=="COMMITTED" and "COMMIT_INITIAL" not in state["winners"])
    for name,expected_elapsed in (("test_b02_initial_budget_sufficient",99999999),("test_b02_initial_budget_equality_with_global_strict_slack",100000000),("test_b02_initial_budget_exceeded_by_one",100000001),("test_b02_finite_900ms_initial_persistence_no_sliding_deadline",900000000)):
        fixture=next((run/"cases").glob(name+"-*"))/"fixture-0";state=sqlstate(fixture/"client.sqlite");ev=rows(fixture/"client.events.jsonl");inputs=read(fixture/"inputs.json")
        plan=inputs["plan"];budget=plan["initialBudgetMs"]*1000000;initial_invariant(state,ev,budget)
        check("immutable start and actual injected I "+name,state["startNs"]==1000000000 and state["initialReadyNs"]-state["startNs"]==expected_elapsed)
        check("fixed deadlines/lease "+name,plan["terminalDeadlineMs"]==5000 and plan["rejectDeadlineMs"]==2500 and plan["leaseNs"]==10000000000)
        r=state["terminal"];check("initial admission outcome "+name,(r["status"]=="COMMITTED" and r["confirmationComplete"]) if expected_elapsed<=budget else (r["status"]=="ASSUMPTION_FAILURE" and not r["confirmationComplete"] and r["effectKnowledge"]=="NO_COMMIT_SENT"))
        prefix=plan["initialBudgetMs"];calculation=[]
        for i,p in enumerate(plan["phases"]):
            k=(p["requestLossBound"]+1)*(p["responseLossBound"]+1);h=(k-1)*p["retryMs"]+p["cleanMs"]
            end=prefix+h;t=inputs["timing"];deadline=plan["rejectDeadlineMs"] if i<2 else plan["terminalDeadlineMs"];publish=t["successRejectPublishBudget"] if i<2 else t["successCommitPublishBudget"]
            cutoff=min(p["cutoffMs"],deadline-publish-t["deadlineSafetyMargin"],plan["terminalDeadlineMs"]-t["failureDispatchBudget"]-t["failurePublishBudget"]-t["deadlineSafetyMargin"])
            check("independent cumulative strict slack "+name+str(i),end<cutoff)
            calculation.append({"phase":p["phase"],"K":k,"H_ms":h,"latchUpperMs":end,"effectiveCutoffMs":cutoff,"strictSlackMs":cutoff-end});prefix=end+p["transitionMs"]
        witnesses.append({"case":fixture.relative_to(run).as_posix(),"I_ns":expected_elapsed,"I_budget_ns":budget,"status":r["status"],"sequenceBudget":calculation})
        if expected_elapsed<=budget:
            bad=copy.deepcopy(state);bad["initialReadyNs"]=bad["startNs"]+budget+1
            changed=copy.deepcopy(ev);ready=next(e for e in changed if e["event"]=="INITIAL_READY");ready["observedNs"]=bad["initialReadyNs"]
            try:initial_invariant(bad,changed,budget)
            except AssertionError as e:check("private overrun negative control",str(e)=="initial overrun sent")
            else:raise AssertionError("initial overrun accepted")
    controls.append({"name":"PRIVATE_INITIAL_OVERRUN_WITH_SEND","rejected":True,"savedEvidenceModified":False})
    return {"result":"PASS_OFFLINE_REPAIR_WITNESSES_ONLY","sourceSnapshotId":ident["sourceSnapshotId"],"runArtifactId":receipt["runArtifactId"],"savedTests":len(expected),"originalMethods":39,"newMethods":len(extra),"checks":checks,"checkCount":len(checks),"witnesses":witnesses,"negativeControls":controls,"auditorSha256":sha(Path(__file__).read_bytes()),"OwnerAcceptance":"PENDING","releaseApproved":False,"BQualified":False,"limits":"Independent saved byte/state/arithmetic corroboration, not fresh endpoint execution, execution attestation, hard bounds or whole-program proof"}

if __name__=="__main__":
    out=Path(sys.argv[2]);status=0
    try:result=review(sys.argv[1])
    except Exception as e:status=1;result={"result":"FAIL","error":str(e),"traceback":traceback.format_exc(),"auditorSha256":sha(Path(__file__).read_bytes()),"OwnerAcceptance":"PENDING","BQualified":False}
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("xb") as f:f.write(canon(result))
    print(json.dumps({k:v for k,v in result.items() if k not in ("checks","witnesses")},indent=2));sys.exit(status)
