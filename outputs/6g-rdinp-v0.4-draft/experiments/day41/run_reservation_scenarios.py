from __future__ import annotations

import csv,json,sys
from collections import defaultdict
from pathlib import Path


HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent;sys.path.insert(0,str(ROOT/"reference"))
from selection_reservation import SelectionReservationError,SelectionReservationLedger,selection_result_digest  # noqa: E402


SCENARIOS=["FEASIBLE_RESELECT","INFEASIBLE_RESELECT","IDEMPOTENT_RESELECT","STALE_PROFILE_VERSION","POST_COMMIT_SWITCH","FENCED_COMMIT"]


def selection(profile_id,version,mode,wire,latency,deadline):
 d=selection_result_digest(profile_id=profile_id,profile_version=version,selected_mode=mode,nominal_wire_bytes=wire,corrected_latency_ms=latency,deadline_ms=deadline)
 return {"profileId":profile_id,"profileVersion":version,"selectionResultDigest":d,"selectedMode":mode,"nominalWireBytes":wire,"correctedWorstLatencyMs":latency,"deadlineMs":deadline}
def items(amount):return [{"resourceId":"radio.tx","resourceVersion":1,"amount":amount,"unit":"bytes"},{"resourceId":"agent.buffer","resourceVersion":1,"amount":amount,"unit":"bytes"}]
def counts(snapshot):
 return {"activeTentative":sum(r["state"]=="TENTATIVE" for r in snapshot["reservations"]),"activeCommitted":sum(r["state"]=="COMMITTED" for r in snapshot["reservations"]),"released":sum(r["state"]=="RELEASED_PROFILE_UPDATE" for r in snapshot["reservations"]),"tentativeAllocated":sum(r["tentative"] for r in snapshot["resources"])/2,"committedAllocated":sum(r["committed"] for r in snapshot["resources"])/2}


def main():
 with (ROOT/"experiments"/"day40"/"data"/"legacy-corrected-audit.csv").open(encoding="utf-8",newline="") as h:switches=[r for r in csv.DictReader(h) if r["classification"]=="MODE_SWITCH"]
 with (ROOT/"experiments"/"day40"/"data"/"corrected-candidate-grid.csv").open(encoding="utf-8",newline="") as h:candidate_rows=list(csv.DictReader(h))
 candidates={(r["profileId"],r["mode"]):r for r in candidate_rows};rows=[];representative=None
 for source in switches:
  source_id=source["profileId"];profile_id=f"transport-{source_id.lower()}";old_mode=source["legacySelectedMode"];new_mode=source["correctedSelectedMode"];old_alt=candidates[(source_id,old_mode)];new_alt=candidates[(source_id,new_mode)];old_wire=int(old_alt["nominalWireBytes"]);new_wire=int(new_alt["nominalWireBytes"]);deadline=int(source["deadlineMs"]);old_sel=selection(profile_id,1,old_mode,old_wire,int(old_alt["correctedWorstLatencyMs"]),deadline);new_sel=selection(profile_id,2,new_mode,new_wire,int(new_alt["correctedWorstLatencyMs"]),deadline)
  for scenario in SCENARIOS:
   ledger=SelectionReservationLedger();capacity=new_wire+64 if scenario!="INFEASIBLE_RESELECT" else new_wire-1;ledger.add_resource("radio.tx",1,"bytes",capacity);ledger.add_resource("agent.buffer",1,"bytes",capacity);initial=ledger.reserve(negotiation_id=f"neg-{source_id.lower()}",idempotency_key=f"reserve-{source_id}",selection=old_sel,items=items(old_wire));code="OK";same=False;final_receipt=initial
   try:
    if scenario=="FEASIBLE_RESELECT":final_receipt=ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"reselect-{source_id}",selection=new_sel,items=items(new_wire))
    elif scenario=="INFEASIBLE_RESELECT":final_receipt=ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"reselect-{source_id}",selection=new_sel,items=items(new_wire));code=final_receipt["status"]
    elif scenario=="IDEMPOTENT_RESELECT":
     first=ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"reselect-{source_id}",selection=new_sel,items=items(new_wire));second=ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"reselect-{source_id}",selection=new_sel,items=items(new_wire));same=first==second;final_receipt=second
    elif scenario=="STALE_PROFILE_VERSION":
     stale=selection(profile_id,1,new_mode,new_wire,int(new_alt["correctedWorstLatencyMs"]),deadline);ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"stale-{source_id}",selection=stale,items=items(new_wire))
    elif scenario=="POST_COMMIT_SWITCH":
     final_receipt=ledger.commit(initial["reservationId"],fencing_token=initial["fencingToken"],profile_version=1,selection_result_digest=old_sel["selectionResultDigest"]);ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"post-{source_id}",selection=new_sel,items=items(new_wire))
    else:ledger.commit(initial["reservationId"],fencing_token="00000000-0000-0000-0000-000000000000",profile_version=1,selection_result_digest=old_sel["selectionResultDigest"])
   except SelectionReservationError as error:code=error.code
   snap=ledger.snapshot();state=counts(snap);active=[r for r in snap["reservations"] if r["state"] in {"TENTATIVE","COMMITTED"}];final_mode=active[0]["selected_mode"] if active else "NONE";final_version=active[0]["profile_version"] if active else 0
   expected={"FEASIBLE_RESELECT":code=="OK" and state["activeTentative"]==1 and state["released"]==1 and final_mode==new_mode and state["tentativeAllocated"]==new_wire,"INFEASIBLE_RESELECT":code=="REJECTED_RESOURCE_INFEASIBLE" and state["activeTentative"]==0 and state["released"]==1 and state["tentativeAllocated"]==0,"IDEMPOTENT_RESELECT":same and state["activeTentative"]==1 and len(snap["reservations"])==2 and state["tentativeAllocated"]==new_wire,"STALE_PROFILE_VERSION":code=="PROFILE_VERSION_NON_MONOTONIC" and state["activeTentative"]==1 and final_mode==old_mode and state["tentativeAllocated"]==old_wire,"POST_COMMIT_SWITCH":code=="TERMINAL_TRANSPORT_MODE_CONFLICT" and state["activeCommitted"]==1 and final_mode==old_mode and state["committedAllocated"]==old_wire,"FENCED_COMMIT":code=="TRANSPORT_RESERVATION_FENCED" and state["activeTentative"]==1 and final_mode==old_mode and state["tentativeAllocated"]==old_wire}[scenario]
   rows.append({"caseId":f"{source_id}-{scenario}","sourceProfileId":source_id,"scenario":scenario,"resultCode":code,"passed":expected,"oldMode":old_mode,"newMode":new_mode,"oldWireBytes":old_wire,"newWireBytes":new_wire,"wireDeltaBytes":new_wire-old_wire,"finalMode":final_mode,"finalProfileVersion":final_version,"reservationCount":len(snap["reservations"]),"idempotentSameReceipt":same,**state})
   if representative is None and scenario=="FEASIBLE_RESELECT":
    request={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"RESELECT_TRANSPORT","negotiationId":initial["negotiationId"],"idempotencyKey":f"reselect-{source_id}","previousReservationId":initial["reservationId"],**new_sel,"resources":items(new_wire)};representative={"request":request,"receipt":final_receipt}
   ledger.close()
 data=HERE/"data";data.mkdir(parents=True,exist_ok=True)
 with (data/"reservation-scenarios.csv").open("w",encoding="utf-8",newline="") as h:w=csv.DictWriter(h,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
 (data/"representative-reselection-request.json").write_text(json.dumps(representative["request"],indent=2)+"\n",encoding="utf-8");(data/"representative-reservation-receipt.json").write_text(json.dumps(representative["receipt"],indent=2)+"\n",encoding="utf-8")
 commit_request={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"COMMIT_SELECTED_TRANSPORT","reservationId":representative["receipt"]["reservationId"],"fencingToken":representative["receipt"]["fencingToken"],"profileVersion":representative["receipt"]["profileVersion"],"selectionResultDigest":representative["receipt"]["selectionResultDigest"]};(data/"representative-commit-request.json").write_text(json.dumps(commit_request,indent=2)+"\n",encoding="utf-8")
 definition={"study":"RDINP Day41 selection-reservation atomic binding","generatedOn":"2026-09-11","sourceModeSwitchProfiles":len(switches),"scenarios":SCENARIOS,"executions":len(rows),"resources":["radio.tx","agent.buffer"]};(data/"study-definition.json").write_text(json.dumps(definition,indent=2)+"\n",encoding="utf-8")
 print(json.dumps({"sourceProfiles":len(switches),"executions":len(rows),"passed":sum(r["passed"] for r in rows)}));
 if len(switches)!=317 or len(rows)!=1902 or not all(r["passed"] for r in rows):raise SystemExit(1)


if __name__=="__main__":main()
