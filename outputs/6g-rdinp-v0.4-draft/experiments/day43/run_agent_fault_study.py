from __future__ import annotations

import csv,hashlib,json,sys,tempfile,time
from pathlib import Path

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent;sys.path.insert(0,str(ROOT/"reference"))
from selection_reservation import selection_result_digest  # noqa: E402
from agent_process_harness import AgentHarness,RpcError  # noqa: E402

SCENARIOS=("P01_NO_FAULT","P02_DUPLICATE_MESSAGES","P03_REORDERED_COMMIT","P04_RESPONDER_CRASH_AFTER_OFFER","P05_RESPONDER_CRASH_AFTER_COMMIT","P06_INITIATOR_CRASH_AFTER_OFFER","P07_CLOCK_SKEW_BOUNDARY","P08_CLOCK_SKEW_PLUS_ONE","P09_RESPONDER_UNAVAILABLE","P10_PROFILE_UPDATE_FENCES_OLD_COMMIT")

def message(nid,label,kind,t,deadline,selection,wire,capacity,fence,crash=False):
 return {"protocol":"6G-RDINP","version":"0.4-draft","messageId":f"{nid}-{label}","negotiationId":nid,"messageType":kind,"trueTimeMs":t,"deadlineMs":deadline,"maxClockSkewMs":1,"profileVersion":selection["profileVersion"],"selectionResultDigest":selection["selectionResultDigest"],"selectedMode":selection["selectedMode"],"amount":wire,"capacity":capacity,"fencingToken":fence,"crashAfterPersist":crash}
def selection(pid,version,mode,wire,latency,deadline):return {"profileVersion":version,"selectedMode":mode,"selectionResultDigest":selection_result_digest(profile_id=pid,profile_version=version,selected_mode=mode,nominal_wire_bytes=wire,corrected_latency_ms=latency,deadline_ms=deadline)}

def run_one(h,scenario,repeat,source,old,new):
 nid=f"d43-r{repeat}-{source['profileId'].lower()}-{scenario.lower()}";deadline=1000;capacity=int(new["nominalWireBytes"])+64;pid=f"agent-{source['profileId'].lower()}";old_s=selection(pid,1,source["legacySelectedMode"],int(old["nominalWireBytes"]),int(old["correctedWorstLatencyMs"]),deadline);new_s=selection(pid,2,source["correctedSelectedMode"],int(new["nominalWireBytes"]),int(new["correctedWorstLatencyMs"]),deadline);fo=f"fence-old-{nid}";fn=f"fence-new-{nid}";started=time.perf_counter_ns();flags={"duplicateDeduplicated":0,"reorderRejected":0,"responderRecovery":0,"initiatorRecovery":0,"clockGuardObserved":0,"unavailableObserved":0,"oldFenceRejected":0}
 def post(role,label,kind,t,sel=old_s,wire=None,fence=fo,crash=False):return h.post(role,message(nid,label,kind,t,deadline,sel,int(old["nominalWireBytes"]) if wire is None else wire,capacity,fence,crash))
 def normal_start():post("INITIATOR","local-propose","LOCAL_PROPOSE",0);post("RESPONDER","propose","PROPOSE",100);post("INITIATOR","offer","OFFER",200)
 def normal_commit(sel=old_s,wire=None,fence=fo,t=400):post("INITIATOR",f"local-commit-{sel['profileVersion']}","LOCAL_COMMIT",t-100,sel,wire,fence);post("RESPONDER",f"commit-{sel['profileVersion']}","COMMIT",t,sel,wire,fence);post("INITIATOR",f"decision-{sel['profileVersion']}","DECISION",min(t+100,deadline),sel,wire,fence)
 if scenario=="P01_NO_FAULT":normal_start();normal_commit()
 elif scenario=="P02_DUPLICATE_MESSAGES":
  p=post("INITIATOR","local-propose","LOCAL_PROPOSE",0);q=post("INITIATOR","local-propose","LOCAL_PROPOSE",0);post("RESPONDER","propose","PROPOSE",100);r=post("RESPONDER","propose","PROPOSE",100);post("INITIATOR","offer","OFFER",200);post("INITIATOR","offer","OFFER",200);post("INITIATOR","local-commit-1","LOCAL_COMMIT",300);post("INITIATOR","local-commit-1","LOCAL_COMMIT",300);post("RESPONDER","commit-1","COMMIT",400);post("RESPONDER","commit-1","COMMIT",400);post("INITIATOR","decision-1","DECISION",500);s=post("INITIATOR","decision-1","DECISION",500);flags["duplicateDeduplicated"]=int(q["duplicate"] and r["duplicate"] and s["duplicate"])
 elif scenario=="P03_REORDERED_COMMIT":
  post("INITIATOR","local-propose","LOCAL_PROPOSE",0)
  try:post("RESPONDER","early-commit","COMMIT",50)
  except RpcError as e:flags["reorderRejected"]=int(e.code=="PRECONDITION_NOT_MET")
  post("RESPONDER","propose","PROPOSE",100);post("INITIATOR","offer","OFFER",200);normal_commit()
 elif scenario=="P04_RESPONDER_CRASH_AFTER_OFFER":
  post("INITIATOR","local-propose","LOCAL_PROPOSE",0)
  try:post("RESPONDER","propose","PROPOSE",100,crash=True)
  except RpcError:pass
  h.restart("RESPONDER",1);flags["responderRecovery"]=int(h.get("RESPONDER",nid)["negotiation"]["state"]=="OFFERED");post("INITIATOR","offer","OFFER",200);normal_commit()
 elif scenario=="P05_RESPONDER_CRASH_AFTER_COMMIT":
  normal_start();post("INITIATOR","local-commit-1","LOCAL_COMMIT",300)
  try:post("RESPONDER","commit-1","COMMIT",400,crash=True)
  except RpcError:pass
  h.restart("RESPONDER",1);snap=h.get("RESPONDER",nid);flags["responderRecovery"]=int(snap["negotiation"]["state"]=="COMMITTED" and snap["negotiation"]["decision"]=="COMMIT");post("INITIATOR","decision-1","DECISION",500)
 elif scenario=="P06_INITIATOR_CRASH_AFTER_OFFER":
  post("INITIATOR","local-propose","LOCAL_PROPOSE",0);post("RESPONDER","propose","PROPOSE",100)
  try:post("INITIATOR","offer","OFFER",200,crash=True)
  except RpcError:pass
  h.restart("INITIATOR",-1);flags["initiatorRecovery"]=int(h.get("INITIATOR",nid)["negotiation"]["state"]=="OFFERED");normal_commit()
 elif scenario=="P07_CLOCK_SKEW_BOUNDARY":normal_start();normal_commit(t=1000)
 elif scenario=="P08_CLOCK_SKEW_PLUS_ONE":
  normal_start();post("INITIATOR","local-commit-1","LOCAL_COMMIT",900);h.restart("RESPONDER",2)
  try:post("RESPONDER","commit-1","COMMIT",1000)
  except RpcError as e:flags["clockGuardObserved"]=int(e.code=="CLOCK_SKEW_BOUND_EXCEEDED")
  h.restart("RESPONDER",1);post("RESPONDER","expire","EXPIRE",1000);post("INITIATOR","timeout","LOCAL_TIMEOUT",1000)
 elif scenario=="P09_RESPONDER_UNAVAILABLE":
  post("INITIATOR","local-propose","LOCAL_PROPOSE",0);h.stop("RESPONDER")
  try:post("RESPONDER","propose","PROPOSE",100)
  except RpcError as e:flags["unavailableObserved"]=int(e.code=="AGENT_UNAVAILABLE")
  post("INITIATOR","timeout","LOCAL_TIMEOUT",1000);h.start("RESPONDER",1)
 elif scenario=="P10_PROFILE_UPDATE_FENCES_OLD_COMMIT":
  normal_start();post("RESPONDER","profile-update","PROFILE_UPDATE",300,new_s,int(new["nominalWireBytes"]),fn);post("INITIATOR","revised-offer","OFFER",400,new_s,int(new["nominalWireBytes"]),fn)
  try:post("RESPONDER","old-commit","COMMIT",500)
  except RpcError as e:flags["oldFenceRejected"]=int(e.code=="TRANSPORT_RESERVATION_FENCED")
  normal_commit(new_s,int(new["nominalWireBytes"]),fn,700)
 initiator=h.get("INITIATOR",nid);responder=h.get("RESPONDER",nid);i=initiator["negotiation"];r=responder["negotiation"];expected="NONE" if scenario in {"P08_CLOCK_SKEW_PLUS_ONE","P09_RESPONDER_UNAVAILABLE"} else "COMMIT";observed_i="NONE" if i is None else i["decision"];observed_r="NONE" if r is None else r["decision"];resource_safe=r is None or (r["amount"]>=0 and r["amount"]<=r["capacity"] and (r["state"] in {"OFFERED","COMMITTED"} or r["amount"]==0));agreement=observed_i==observed_r==expected;terminal=max(0 if i is None or i["terminal_true_time_ms"] is None else i["terminal_true_time_ms"],0 if r is None or r["terminal_true_time_ms"] is None else r["terminal_true_time_ms"]);deadline_safe=terminal<=deadline;fault_gate={"P02_DUPLICATE_MESSAGES":flags["duplicateDeduplicated"],"P03_REORDERED_COMMIT":flags["reorderRejected"],"P04_RESPONDER_CRASH_AFTER_OFFER":flags["responderRecovery"],"P05_RESPONDER_CRASH_AFTER_COMMIT":flags["responderRecovery"],"P06_INITIATOR_CRASH_AFTER_OFFER":flags["initiatorRecovery"],"P08_CLOCK_SKEW_PLUS_ONE":flags["clockGuardObserved"],"P09_RESPONDER_UNAVAILABLE":flags["unavailableObserved"],"P10_PROFILE_UPDATE_FENCES_OLD_COMMIT":flags["oldFenceRejected"]}.get(scenario,1);passed=resource_safe and agreement and deadline_safe and bool(fault_gate)
 row={"scenario":scenario,"repeat":repeat,"sourceProfileId":source["profileId"],"transition":f"{source['legacySelectedMode']}->{source['correctedSelectedMode']}","expectedDecision":expected,"initiatorDecision":observed_i,"responderDecision":observed_r,"initiatorState":"NONE" if i is None else i["state"],"responderState":"NONE" if r is None else r["state"],"terminalTrueTimeMs":terminal,"deadlineMs":deadline,"resourceSafe":int(resource_safe),"agreementSafe":int(agreement),"terminatedByDeadline":int(deadline_safe),**flags,"faultGatePassed":int(bool(fault_gate)),"wallElapsedMs":(time.perf_counter_ns()-started)/1e6,"passed":int(passed)}
 return row,{"scenario":scenario,"row":row,"initiator":initiator,"responder":responder}

def main():
 with (ROOT/"experiments"/"day40"/"data"/"legacy-corrected-audit.csv").open(encoding="utf-8",newline="") as f:switches=[r for r in csv.DictReader(f) if r["classification"]=="MODE_SWITCH"]
 with (ROOT/"experiments"/"day40"/"data"/"corrected-candidate-grid.csv").open(encoding="utf-8",newline="") as f:cr=list(csv.DictReader(f))
 candidates={(r["profileId"],r["mode"]):r for r in cr};chosen=[]
 for transition in sorted({(r["legacySelectedMode"],r["correctedSelectedMode"]) for r in switches}):chosen.append(next(r for r in switches if (r["legacySelectedMode"],r["correctedSelectedMode"])==transition))
 rows=[];representatives={}
 with tempfile.TemporaryDirectory(prefix="rdinp-day43-") as tmp:
  for repeat in range(1,4):
   h=AgentHarness(Path(tmp)/f"repeat-{repeat}");h.start_all()
   try:
    for source in chosen:
     old=candidates[(source["profileId"],source["legacySelectedMode"])];new=candidates[(source["profileId"],source["correctedSelectedMode"])]
     for scenario in SCENARIOS:
      row,evidence=run_one(h,scenario,repeat,source,old,new);rows.append(row)
      if repeat==1 and scenario not in representatives:representatives[scenario]=evidence
   finally:h.close()
 data=HERE/"data";data.mkdir(parents=True,exist_ok=True)
 with (data/"agent-fault-results.csv").open("w",encoding="utf-8",newline="") as f:w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
 (data/"representative-scenarios.json").write_text(json.dumps(representatives,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");(data/"representative-recovered-state.json").write_text(json.dumps(representatives["P05_RESPONDER_CRASH_AFTER_COMMIT"]["responder"],ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 definition={"study":"RDINP Day43 two-agent persistent RPC fault injection","generatedOn":"2026-09-11","representativeTransitions":[f"{r['legacySelectedMode']}->{r['correctedSelectedMode']}" for r in chosen],"scenarios":list(SCENARIOS),"repeats":3,"executions":len(rows),"wallClockPolicy":"diagnostic only; logical deadline guards drive deterministic claims"};(data/"study-definition.json").write_text(json.dumps(definition,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 print(json.dumps({"transitions":len(chosen),"scenarios":len(SCENARIOS),"repeats":3,"executions":len(rows),"passed":sum(r["passed"] for r in rows)}))
 if len(rows)!=120 or not all(r["passed"] for r in rows):raise SystemExit(1)

if __name__=="__main__":main()
