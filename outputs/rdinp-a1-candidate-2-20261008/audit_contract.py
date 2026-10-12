"""Phase 1 static contract audit; not endpoint or network conformance."""
import copy
import json
import sys
from pathlib import Path
from contracts import ROOT, REVISION, PHASES, Contract, example_contract, digest, jcs, sha
from jsonschema import Draft202012Validator


def audit():
    checks=[]
    def check(name,ok):
        checks.append({"name":name,"pass":bool(ok)})
        if not ok: raise AssertionError(name)
    for file in ("message.schema.json","contracts.schema.json","trust.schema.json"):
        schema=json.loads((ROOT/file).read_text(encoding="utf-8")); Draft202012Validator.check_schema(schema)
        check(file+":revision",REVISION in (ROOT/file).read_text(encoding="utf-8"))
    c=example_contract()
    check("acyclic recomputation",c.digest==digest("TIMING",c.timing) and c.policy_digest==digest("POLICY",c.policy))
    check("guardability without successful commit",c.guard_bound<c.plan["leaseNs"])
    check("phase order",tuple(x["phase"] for x in c.plan["phases"])==PHASES)
    check("explicit initial budget",c.plan["initialBudgetMs"]==100 and c.plan["initialBudgetMs"]+c.H[0]<c.cutoff_ms(0))
    for scope,key,value in (("policy","unexpected",True),("timing","phasePlanRawSha256","0"*64),("plan","leaseNs",1),("plan","terminalDeadlineMs",1)):
        p=copy.deepcopy(c.plan);policy=copy.deepcopy(c.policy);t=copy.deepcopy(c.timing)
        {"plan":p,"policy":policy,"timing":t}[scope][key]=value
        if scope=="plan":t["phasePlanRawSha256"]=sha(jcs(p))
        try: Contract(jcs(p),policy,t)
        except Exception: check("reject invalid "+scope+":"+key,True)
        else: check("reject invalid "+scope+":"+key,False)
    api=json.loads((ROOT/"openapi.json").read_text(encoding="utf-8"))
    check("only approved operations",set(api["paths"])=={"/rdinp/intent","/rdinp/commit"} and api["info"]["version"]==REVISION)
    doc=(ROOT/"CONTRACT.md").read_text(encoding="utf-8")
    for term in ("DURABLE_COMMIT_RETURN","PHASE_WINNER_LATCH","UNKNOWN","non-authoritative","CONFIRMED","CONDITIONAL","INTENT_REPLAY","COMMIT_REPLAY"):
        check("contract clause "+term,term in doc)
    check("exact binding supplement",(ROOT/"SIGNING-AND-PREIMAGES.md").is_file())
    check("closed response API",all("content" in api["paths"][p]["post"]["responses"]["200"] for p in api["paths"]))
    files=("CONTRACT.md","SIGNING-AND-PREIMAGES.md","message.schema.json","contracts.schema.json","trust.schema.json","openapi.json","contracts.py","audit_contract.py")
    pins={f:sha((ROOT/f).read_bytes()) for f in files}
    return {"revision":REVISION,"scope":"PHASE_1_STATIC_ONLY","result":"PASS","checks":checks,"checkCount":len(checks),"pins":pins,"sourceSnapshotId":"sha256:"+sha(jcs(pins)),"gitHead":None,"qualified":False}


if __name__=="__main__":
    result=audit()
    if len(sys.argv)>1:
        with Path(sys.argv[1]).open("xb") as f:f.write(jcs(result))
    print(json.dumps(result,ensure_ascii=False,indent=2))
