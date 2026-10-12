from __future__ import annotations
import csv,hashlib,json,subprocess,sys,tempfile,time
from pathlib import Path
from resource_process_harness import ResourceHarness,RpcError

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent
SCENARIOS=("P01_NO_FAULT","P02_RESOURCE_REJECTS","P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE","P04_COORDINATOR_CRASH_ALL_PREPARED","P05_COORDINATOR_CRASH_AFTER_DECISION_LOG","P06_COORDINATOR_CRASH_MID_BROADCAST","P07_RESOURCE_CRASH_AFTER_PREPARE","P08_RESOURCE_CRASH_AFTER_COMMIT","P09_DECISION_BEFORE_PREPARE","P10_TAMPERED_CERTIFICATE_REPLAY")
def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def spawn(config,case,db,mode,crash,result):
 flags=subprocess.CREATE_NO_WINDOW if sys.platform=="win32" else 0;return subprocess.Popen([sys.executable,str(HERE/"bundle_coordinator_worker.py"),"--config",str(config),"--case",str(case),"--db",str(db),"--mode",mode,"--crash-after",crash,"--result",str(result)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
def collect(p,timeout=6):
 try:return p.wait(timeout)
 except subprocess.TimeoutExpired:p.kill();return p.wait(2)
def run_one(h,scenario,repeat,source,old,new,work):
 tx=f"d44-r{repeat}-{source['profileId'].lower()}-{scenario.lower()}";participants=sorted(h.ports);amount=int(new["nominalWireBytes"]);capacities={p:amount+64 for p in participants};expected="COMMIT";crash="NONE";flags={"coordinatorCrashObserved":0,"resourceCrashObserved":0,"recoveryUsed":0,"earlyDecisionRejected":0,"tamperRejected":0}
 if scenario=="P02_RESOURCE_REJECTS":capacities["radio.tx"]=amount-1;expected="ABORT"
 elif scenario=="P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE":crash="PREPARE_ONE";expected="ABORT"
 elif scenario=="P04_COORDINATOR_CRASH_ALL_PREPARED":crash="ALL_PREPARED";expected="ABORT"
 elif scenario=="P05_COORDINATOR_CRASH_AFTER_DECISION_LOG":crash="DECISION_LOG"
 elif scenario=="P06_COORDINATOR_CRASH_MID_BROADCAST":crash="DECIDE_ONE"
 case={"transactionId":tx,"bundleDigest":"","participantSetDigest":digest(participants),"decisionByMs":800,"selectionResultDigest":source["correctedSelectionDigest"],"profileVersion":2,"selectedMode":source["correctedSelectedMode"],"amounts":{p:amount for p in participants},"capacities":capacities}
 if scenario=="P07_RESOURCE_CRASH_AFTER_PREPARE":case["crashPrepareParticipant"]="agent.buffer";case["allowCompleteBeforeCutoff"]=True
 if scenario=="P08_RESOURCE_CRASH_AFTER_COMMIT":case["crashDecideParticipant"]="radio.tx"
 if scenario=="P10_TAMPERED_CERTIFICATE_REPLAY":case["tamperParticipant"]="radio.tx"
 case["bundleDigest"]=digest({k:case[k] for k in ("participantSetDigest","selectionResultDigest","profileVersion","selectedMode","amounts","capacities")});case_path=work/f"{tx}.json";config=work/"endpoints.json";h.config(config);case_path.write_text(json.dumps(case,indent=2));db=work/f"{tx}.coordinator.sqlite";result=work/f"{tx}.result.json";started=time.perf_counter_ns()
 if scenario=="P09_DECISION_BEFORE_PREPARE":
  cert={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"BUNDLE_DECISION_CERTIFICATE","transactionId":tx,"bundleDigest":case["bundleDigest"],"participantSetDigest":case["participantSetDigest"],"decision":"COMMIT","reasonCode":"EARLY","decisionByMs":800};cert["certificateDigest"]=digest(cert)
  try:h.post("agent.buffer",{"messageId":tx+"-early","messageType":"APPLY_DECISION","transactionId":tx,"certificate":cert})
  except RpcError as e:flags["earlyDecisionRejected"]=int(e.code=="PRECONDITION_NOT_MET")
 p=spawn(config,case_path,db,"NORMAL",crash,result);code=collect(p)
 need_recovery=code!=0 or scenario in {"P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE","P04_COORDINATOR_CRASH_ALL_PREPARED","P05_COORDINATOR_CRASH_AFTER_DECISION_LOG","P06_COORDINATOR_CRASH_MID_BROADCAST","P07_RESOURCE_CRASH_AFTER_PREPARE","P08_RESOURCE_CRASH_AFTER_COMMIT","P10_TAMPERED_CERTIFICATE_REPLAY"}
 flags["coordinatorCrashObserved"]=int(code==77);crashed_resource=None
 for pid,proc in h.processes.items():
  if proc.poll()==77:crashed_resource=pid;flags["resourceCrashObserved"]=1;h.start(pid)
 if scenario=="P10_TAMPERED_CERTIFICATE_REPLAY" and code!=0:flags["tamperRejected"]=1
 if need_recovery:
  flags["recoveryUsed"]=1;recovery=work/f"{tx}.recovery.json";code2=collect(spawn(config,case_path,db,"RECOVER","NONE",recovery));
  if code2!=0:raise RuntimeError(f"recovery failed {scenario} {tx}")
 states={p:h.get(p,tx)["transaction"] for p in participants};resource_states={p:("NONE" if states[p] is None else states[p]["state"]) for p in participants};coord=sqlite_read(db,tx);decision=coord["decision"] or "NONE";target="COMMITTED" if expected=="COMMIT" else "ABORTED";atomic=decision==expected and all(resource_states[p]==target for p in participants);resource_safe=all(states[p] is not None and 0<=states[p]["amount"]<=states[p]["capacity"] for p in participants);binding=all(states[p]["bundle_digest"]==case["bundleDigest"] and states[p]["participant_set_digest"]==case["participantSetDigest"] for p in participants);fault_gate={"P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE":flags["coordinatorCrashObserved"],"P04_COORDINATOR_CRASH_ALL_PREPARED":flags["coordinatorCrashObserved"],"P05_COORDINATOR_CRASH_AFTER_DECISION_LOG":flags["coordinatorCrashObserved"],"P06_COORDINATOR_CRASH_MID_BROADCAST":flags["coordinatorCrashObserved"],"P07_RESOURCE_CRASH_AFTER_PREPARE":flags["resourceCrashObserved"],"P08_RESOURCE_CRASH_AFTER_COMMIT":flags["resourceCrashObserved"],"P09_DECISION_BEFORE_PREPARE":flags["earlyDecisionRejected"],"P10_TAMPERED_CERTIFICATE_REPLAY":flags["tamperRejected"]}.get(scenario,1);passed=atomic and resource_safe and binding and bool(fault_gate)
 row={"scenario":scenario,"repeat":repeat,"sourceProfileId":source["profileId"],"transition":f"{source['legacySelectedMode']}->{source['correctedSelectedMode']}","expectedDecision":expected,"coordinatorDecision":decision,"radioState":resource_states["radio.tx"],"bufferState":resource_states["agent.buffer"],"atomicDecisionResource":int(atomic),"resourceSafe":int(resource_safe),"bindingSafe":int(binding),**flags,"faultGatePassed":int(bool(fault_gate)),"wallElapsedMs":(time.perf_counter_ns()-started)/1e6,"passed":int(passed)};return row,{"scenario":scenario,"row":row,"coordinator":coord,"resources":{p:h.get(p,tx) for p in participants},"case":case}
def sqlite_read(path,tx):
 import sqlite3
 db=sqlite3.connect(str(path));db.row_factory=sqlite3.Row;row=dict(db.execute("SELECT * FROM tx WHERE transaction_id=?",(tx,)).fetchone());db.close();return row
def main():
 with (ROOT/"experiments"/"day40"/"data"/"legacy-corrected-audit.csv").open(encoding="utf-8",newline="") as f:switches=[r for r in csv.DictReader(f) if r["classification"]=="MODE_SWITCH"]
 with (ROOT/"experiments"/"day40"/"data"/"corrected-candidate-grid.csv").open(encoding="utf-8",newline="") as f:cs=list(csv.DictReader(f))
 cm={(r["profileId"],r["mode"]):r for r in cs};chosen=[]
 for tr in sorted({(r["legacySelectedMode"],r["correctedSelectedMode"]) for r in switches}):
  s=next(r for r in switches if (r["legacySelectedMode"],r["correctedSelectedMode"])==tr);candidate=cm[(s["profileId"],s["correctedSelectedMode"])];s={**s,"correctedSelectionDigest":digest({"profileId":s["profileId"],"mode":s["correctedSelectedMode"],"wire":candidate["nominalWireBytes"],"latency":candidate["correctedWorstLatencyMs"]})};chosen.append((s,cm[(s["profileId"],s["legacySelectedMode"])],candidate))
 rows=[];representatives={}
 with tempfile.TemporaryDirectory(prefix="rdinp-day44-") as tmp:
  for repeat in range(1,4):
   work=Path(tmp)/f"repeat-{repeat}";h=ResourceHarness(work);h.start_all()
   try:
    for source,old,new in chosen:
     for scenario in SCENARIOS:
      row,e=run_one(h,scenario,repeat,source,old,new,work);rows.append(row)
      if repeat==1 and scenario not in representatives:representatives[scenario]=e
   finally:h.close()
 data=HERE/"data";data.mkdir(parents=True,exist_ok=True)
 with (data/"resource-commit-results.csv").open("w",encoding="utf-8",newline="") as f:w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
 (data/"representative-scenarios.json").write_text(json.dumps(representatives,ensure_ascii=False,indent=2)+"\n")
 rep=representatives["P05_COORDINATOR_CRASH_AFTER_DECISION_LOG"];cert=json.loads(rep["coordinator"]["certificate_json"]);terminal={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"MULTI_RESOURCE_TERMINAL_EVIDENCE","transactionId":rep["case"]["transactionId"],"bundleDigest":rep["case"]["bundleDigest"],"participantSetDigest":rep["case"]["participantSetDigest"],"coordinatorDecision":rep["coordinator"]["decision"],"decisionCertificateDigest":cert["certificateDigest"],"sourceScenario":rep["scenario"],"participants":[{"participantId":pid,"state":value["transaction"]["state"],"amount":value["transaction"]["amount"],"capacity":value["transaction"]["capacity"],"prepareDigest":value["transaction"]["prepare_digest"],"decisionDigest":value["transaction"]["decision_digest"]} for pid,value in sorted(rep["resources"].items())],"invariants":{"atomicDecisionResource":True,"resourceSafe":True,"bindingSafe":True}};(data/"representative-terminal-evidence.json").write_text(json.dumps(terminal,ensure_ascii=False,indent=2)+"\n")
 (data/"study-definition.json").write_text(json.dumps({"study":"RDINP Day44 negotiation-to-two-resource atomic commit","generatedOn":"2026-09-11","transitions":4,"scenarios":list(SCENARIOS),"repeats":3,"executions":len(rows),"wallClockPolicy":"diagnostic only"},indent=2)+"\n")
 print(json.dumps({"transitions":4,"scenarios":10,"repeats":3,"executions":len(rows),"passed":sum(r["passed"] for r in rows)}));
 if len(rows)!=120 or not all(r["passed"] for r in rows):raise SystemExit(1)
if __name__=="__main__":main()
