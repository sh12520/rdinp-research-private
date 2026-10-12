from __future__ import annotations

import csv,json,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent;sys.path.insert(0,str(ROOT/"reference"))
from negotiation_timeline import SCENARIOS,TimelineContract,simulate_timeline  # noqa: E402

def contracts():
 result=[]
 for b in (0,1,2):
  for retry in (4,8):
   for delay in (2,5):
    result.append(TimelineContract(f"T-B{b}-R{retry}-D{delay}",b,retry,delay,delay+1,2,1,1))
 return result

def expected(trace,old_mode,new_mode,old_wire,new_wire):
 s=trace["scenario"];state=trace["resourceState"];base=all(trace["invariants"].values())
 checks={
  "NOMINAL_COMMIT":trace["terminalStatus"]=="CONFIRMED" and trace["selectedMode"]==old_mode and state["activeCommitted"]==1 and state["committedAllocated"]==old_wire,
  "BOUNDARY_LOSS_COMMIT":trace["terminalStatus"]=="CONFIRMED" and trace["selectedMode"]==old_mode and trace["terminalTimeMs"]==trace["deadlineMs"],
  "FEASIBLE_PROFILE_UPDATE":trace["terminalStatus"]=="CONFIRMED" and trace["selectedMode"]==new_mode and state["releasedProfileUpdate"]==1 and state["committedAllocated"]==new_wire and any(e["type"]=="OLD_COMMIT_REJECTED" and e["detail"]=="TRANSPORT_RESERVATION_FENCED" for e in trace["events"]),
  "INFEASIBLE_PROFILE_UPDATE":trace["terminalStatus"]=="REJECTED_RESOURCE_INFEASIBLE" and trace["decision"]=="NONE" and state["releasedProfileUpdate"]==1 and state["activeTentative"]+state["activeCommitted"]==0,
  "STALE_UPDATE_THEN_COMMIT":trace["resultCode"]=="PROFILE_VERSION_NON_MONOTONIC" and trace["selectedMode"]==old_mode and state["releasedProfileUpdate"]==0 and state["activeCommitted"]==1,
  "COMMIT_CAUSALLY_FIRST":trace["resultCode"]=="TERMINAL_TRANSPORT_MODE_CONFLICT" and trace["selectedMode"]==old_mode and state["activeCommitted"]==1,
  "COMMIT_LOSS_B_PLUS_ONE":trace["terminalStatus"]=="TERMINATED_ASSUMPTION_BREACH" and trace["resultCode"]=="ASSUMPTION_BOUND_EXCEEDED" and trace["decision"]=="NONE" and state["releasedDeadline"]==1 and state["activeTentative"]+state["activeCommitted"]==0,
  "DEADLINE_SHORT_BY_ONE":trace["terminalStatus"]=="REJECTED_TIME_BUDGET" and trace["deadlineMs"]==trace["requiredBoundMs"]-1 and not trace["events"][0]["type"]=="PROPOSE_SENT" and state["activeTentative"]+state["activeCommitted"]==0,
 }
 return base and checks[s]

def main():
 with (ROOT/"experiments"/"day40"/"data"/"legacy-corrected-audit.csv").open(encoding="utf-8",newline="") as h:switches=[r for r in csv.DictReader(h) if r["classification"]=="MODE_SWITCH"]
 with (ROOT/"experiments"/"day40"/"data"/"corrected-candidate-grid.csv").open(encoding="utf-8",newline="") as h:candidate_rows=list(csv.DictReader(h))
 candidates={(r["profileId"],r["mode"]):r for r in candidate_rows};rows=[];representatives={}
 for source in switches:
  source_id=source["profileId"];old_mode=source["legacySelectedMode"];new_mode=source["correctedSelectedMode"];old=candidates[(source_id,old_mode)];new=candidates[(source_id,new_mode)];old_wire=int(old["nominalWireBytes"]);new_wire=int(new["nominalWireBytes"])
  for contract in contracts():
   for scenario in SCENARIOS:
    case_id=f"{source_id}-{contract.contract_id}-{scenario}";trace=simulate_timeline(case_id=case_id,source_profile_id=source_id,scenario=scenario,contract=contract,old_mode=old_mode,new_mode=new_mode,old_wire=old_wire,new_wire=new_wire,old_latency=int(old["correctedWorstLatencyMs"]),new_latency=int(new["correctedWorstLatencyMs"]));passed=expected(trace,old_mode,new_mode,old_wire,new_wire);rs=trace["resourceState"];tc=trace["timingContract"]
    rows.append({"caseId":case_id,"sourceProfileId":source_id,"timingContractId":contract.contract_id,"scenario":scenario,"maxConsecutiveLosses":contract.max_consecutive_losses,"retryIntervalMs":contract.retry_interval_ms,"maxOneWayDelayIRMs":contract.max_one_way_delay_ir_ms,"maxOneWayDelayRIMs":contract.max_one_way_delay_ri_ms,"hIRMs":tc["hIRMs"],"hRIMs":tc["hRIMs"],"cycleMs":tc["hIRMs"]+tc["hRIMs"],"deadlineMs":trace["deadlineMs"],"requiredBoundMs":trace["requiredBoundMs"],"terminalTimeMs":trace["terminalTimeMs"],"deadlineSlackMs":trace["deadlineMs"]-trace["terminalTimeMs"],"terminalStatus":trace["terminalStatus"],"resultCode":trace["resultCode"],"decision":trace["decision"],"selectedMode":trace["selectedMode"] or "NONE","oldMode":old_mode,"newMode":new_mode,"oldWireBytes":old_wire,"newWireBytes":new_wire,"activeTentative":rs["activeTentative"],"activeCommitted":rs["activeCommitted"],"releasedProfileUpdate":rs["releasedProfileUpdate"],"releasedDeadline":rs["releasedDeadline"],"tentativeAllocated":rs["tentativeAllocated"],"committedAllocated":rs["committedAllocated"],"resourceSafe":trace["invariants"]["resourceSafe"],"agreementSafe":trace["invariants"]["agreementSafe"],"terminatedByDeadline":trace["invariants"]["terminatedByDeadline"],"passed":passed})
    if contract.contract_id=="T-B2-R8-D5" and scenario not in representatives:representatives[scenario]=trace
 data=HERE/"data";data.mkdir(parents=True,exist_ok=True)
 with (data/"timeline-results.csv").open("w",encoding="utf-8",newline="") as h:w=csv.DictWriter(h,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
 (data/"representative-trace.json").write_text(json.dumps(representatives["FEASIBLE_PROFILE_UPDATE"],ensure_ascii=False,indent=2)+"\n",encoding="utf-8");(data/"representative-scenarios.json").write_text(json.dumps(representatives,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 definition={"study":"RDINP Day42 end-to-end negotiation timeline composition","generatedOn":"2026-09-11","sourceModeSwitchProfiles":len(switches),"timingContracts":[{**c.__dict__,"hIRMs":c.h_ir(),"hRIMs":c.h_ri()} for c in contracts()],"scenarios":list(SCENARIOS),"executions":len(rows),"primaryInvariants":["resourceSafe","agreementSafe","terminatedByDeadline"]};(data/"grid-definition.json").write_text(json.dumps(definition,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 print(json.dumps({"profiles":len(switches),"contracts":len(contracts()),"scenarios":len(SCENARIOS),"executions":len(rows),"passed":sum(r["passed"] for r in rows)}))
 if len(switches)!=317 or len(rows)!=30432 or not all(r["passed"] for r in rows):raise SystemExit(1)

if __name__=="__main__":main()
