"""Discrete-event composition of wireless timing and selection reservations."""

from __future__ import annotations

from dataclasses import asdict,dataclass
from typing import Any

from selection_reservation import SelectionReservationError,SelectionReservationLedger,selection_result_digest

SCENARIOS=("NOMINAL_COMMIT","BOUNDARY_LOSS_COMMIT","FEASIBLE_PROFILE_UPDATE","INFEASIBLE_PROFILE_UPDATE","STALE_UPDATE_THEN_COMMIT","COMMIT_CAUSALLY_FIRST","COMMIT_LOSS_B_PLUS_ONE","DEADLINE_SHORT_BY_ONE")

@dataclass(frozen=True)
class TimelineContract:
 contract_id:str;max_consecutive_losses:int;retry_interval_ms:int;max_one_way_delay_ir_ms:int;max_one_way_delay_ri_ms:int;max_processing_ms:int;max_security_processing_ms:int;max_clock_skew_ms:int
 def h_ir(self):return self.max_security_processing_ms+self.max_consecutive_losses*self.retry_interval_ms+self.max_one_way_delay_ir_ms+self.max_processing_ms+2*self.max_clock_skew_ms
 def h_ri(self):return self.max_security_processing_ms+self.max_consecutive_losses*self.retry_interval_ms+self.max_one_way_delay_ri_ms+self.max_processing_ms+2*self.max_clock_skew_ms

def _selection(profile_id,version,mode,wire,latency,deadline):
 digest=selection_result_digest(profile_id=profile_id,profile_version=version,selected_mode=mode,nominal_wire_bytes=wire,corrected_latency_ms=latency,deadline_ms=deadline)
 return {"profileId":profile_id,"profileVersion":version,"selectionResultDigest":digest,"selectedMode":mode,"nominalWireBytes":wire,"correctedWorstLatencyMs":latency,"deadlineMs":deadline}
def _items(amount):return [{"resourceId":"radio.tx","resourceVersion":1,"amount":amount,"unit":"bytes"},{"resourceId":"agent.buffer","resourceVersion":1,"amount":amount,"unit":"bytes"}]

def simulate_timeline(*,case_id:str,source_profile_id:str,scenario:str,contract:TimelineContract,old_mode:str,new_mode:str,old_wire:int,new_wire:int,old_latency:int,new_latency:int)->dict[str,Any]:
 if scenario not in SCENARIOS:raise ValueError(scenario)
 h_ir=contract.h_ir();h_ri=contract.h_ri();cycle=h_ir+h_ri
 required={"NOMINAL_COMMIT":2*cycle,"BOUNDARY_LOSS_COMMIT":2*cycle,"FEASIBLE_PROFILE_UPDATE":3*cycle,"INFEASIBLE_PROFILE_UPDATE":2*cycle,"STALE_UPDATE_THEN_COMMIT":3*cycle,"COMMIT_CAUSALLY_FIRST":2*cycle+1,"COMMIT_LOSS_B_PLUS_ONE":2*cycle,"DEADLINE_SHORT_BY_ONE":2*cycle}[scenario]
 deadline=required-1 if scenario=="DEADLINE_SHORT_BY_ONE" else required;profile_id=f"timeline-{source_profile_id.lower()}";events=[]
 def event(at,kind,detail=""):events.append({"atMs":at,"type":kind,"detail":detail})
 ledger=SelectionReservationLedger();capacity=new_wire-1 if scenario=="INFEASIBLE_PROFILE_UPDATE" else new_wire+64;ledger.add_resource("radio.tx",1,"bytes",capacity);ledger.add_resource("agent.buffer",1,"bytes",capacity)
 terminal_status="";result_code="OK";decision="NONE";decision_mode=None;terminal_time=0;old=_selection(profile_id,1,old_mode,old_wire,old_latency,deadline);new=_selection(profile_id,2,new_mode,new_wire,new_latency,deadline)
 if scenario=="DEADLINE_SHORT_BY_ONE":
  event(0,"ADMISSION_REJECT","required path exceeds deadline");terminal_status="REJECTED_TIME_BUDGET";result_code="INSUFFICIENT_TIME_BUDGET"
 else:
  event(0,"PROPOSE_SENT",f"losses={contract.max_consecutive_losses if scenario=='BOUNDARY_LOSS_COMMIT' else 0}");event(h_ir,"PROPOSE_RECEIVED")
  initial=ledger.reserve(negotiation_id=f"neg-{case_id.lower()}",idempotency_key=f"reserve-{case_id}",selection=old,items=_items(old_wire));event(h_ir,"OFFER_CREATED","old transport reservation TENTATIVE");event(cycle,"OFFER_RECEIVED")
  if scenario in {"NOMINAL_COMMIT","BOUNDARY_LOSS_COMMIT"}:
   event(cycle,"COMMIT_SENT",f"losses={contract.max_consecutive_losses if scenario=='BOUNDARY_LOSS_COMMIT' else 0}");ledger.commit(initial["reservationId"],fencing_token=initial["fencingToken"],profile_version=1,selection_result_digest=old["selectionResultDigest"]);event(cycle+h_ir,"COMMIT_PERSISTED");terminal_time=2*cycle;event(terminal_time,"DECISION_RECEIVED");terminal_status="CONFIRMED";decision="COMMIT";decision_mode=old_mode
  elif scenario=="FEASIBLE_PROFILE_UPDATE":
   event(cycle,"PROFILE_UPDATE_SENT","version=2");replacement=ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"reselect-{case_id}",selection=new,items=_items(new_wire));event(cycle+h_ir,"PROFILE_UPDATE_APPLIED","old released; new TENTATIVE")
   try:ledger.commit(initial["reservationId"],fencing_token=initial["fencingToken"],profile_version=1,selection_result_digest=old["selectionResultDigest"])
   except SelectionReservationError as error:event(cycle+h_ir,"OLD_COMMIT_REJECTED",error.code)
   event(2*cycle,"REVISED_OFFER_RECEIVED");event(2*cycle,"COMMIT_SENT");ledger.commit(replacement["reservationId"],fencing_token=replacement["fencingToken"],profile_version=2,selection_result_digest=new["selectionResultDigest"]);event(2*cycle+h_ir,"COMMIT_PERSISTED");terminal_time=3*cycle;event(terminal_time,"DECISION_RECEIVED");terminal_status="CONFIRMED";decision="COMMIT";decision_mode=new_mode
  elif scenario=="INFEASIBLE_PROFILE_UPDATE":
   event(cycle,"PROFILE_UPDATE_SENT","version=2");receipt=ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"reselect-{case_id}",selection=new,items=_items(new_wire));event(cycle+h_ir,"PROFILE_UPDATE_REJECTED",receipt["status"]);terminal_time=2*cycle;event(terminal_time,"REJECT_RECEIVED");terminal_status="REJECTED_RESOURCE_INFEASIBLE";result_code=receipt["status"]
  elif scenario=="STALE_UPDATE_THEN_COMMIT":
   event(cycle,"STALE_UPDATE_SENT","version=1")
   try:ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"stale-{case_id}",selection=_selection(profile_id,1,new_mode,new_wire,new_latency,deadline),items=_items(new_wire))
   except SelectionReservationError as error:result_code=error.code
   event(cycle+h_ir,"STALE_UPDATE_REJECTED",result_code);event(2*cycle,"COMMIT_SENT");ledger.commit(initial["reservationId"],fencing_token=initial["fencingToken"],profile_version=1,selection_result_digest=old["selectionResultDigest"]);event(2*cycle+h_ir,"COMMIT_PERSISTED");terminal_time=3*cycle;event(terminal_time,"DECISION_RECEIVED");terminal_status="CONFIRMED";decision="COMMIT";decision_mode=old_mode
  elif scenario=="COMMIT_CAUSALLY_FIRST":
   event(cycle,"COMMIT_SENT","signed before profile update effective time");ledger.commit(initial["reservationId"],fencing_token=initial["fencingToken"],profile_version=1,selection_result_digest=old["selectionResultDigest"]);event(cycle+h_ir,"COMMIT_PERSISTED");event(cycle+1,"PROFILE_UPDATE_SENT","effective after COMMIT signature")
   try:ledger.reselect(reservation_id=initial["reservationId"],idempotency_key=f"late-{case_id}",selection=new,items=_items(new_wire))
   except SelectionReservationError as error:result_code=error.code
   event(cycle+1+h_ir,"PROFILE_UPDATE_REJECTED",result_code);event(2*cycle,"DECISION_RECEIVED");terminal_time=2*cycle+1;event(terminal_time,"CONFLICT_RECEIVED");terminal_status="CONFIRMED";decision="COMMIT";decision_mode=old_mode
  elif scenario=="COMMIT_LOSS_B_PLUS_ONE":
   event(cycle,"COMMIT_SENT",f"losses={contract.max_consecutive_losses+1}");ledger.expire(initial["reservationId"]);event(cycle+h_ir,"RESERVATION_EXPIRED","no COMMIT received within bound");terminal_time=2*cycle;event(terminal_time,"TERMINATION_GUARD");terminal_status="TERMINATED_ASSUMPTION_BREACH";result_code="ASSUMPTION_BOUND_EXCEEDED"
 snap=ledger.snapshot();resources=snap["resources"];active=[r for r in snap["reservations"] if r["state"] in {"TENTATIVE","COMMITTED"}];committed=[r for r in snap["reservations"] if r["state"]=="COMMITTED"];resource_safe=all(-1e-9<=r["tentative"] and -1e-9<=r["committed"] and r["tentative"]+r["committed"]<=r["capacity"]+1e-9 for r in resources) and len(active)<=1;agreement_safe=(decision=="COMMIT" and len(committed)==1 and committed[0]["selected_mode"]==decision_mode) or (decision=="NONE" and len(committed)==0);terminated=terminal_time<=deadline
 result={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"NEGOTIATION_TERMINAL_TRACE","caseId":case_id,"negotiationId":f"neg-{case_id.lower()}","sourceProfileId":source_profile_id,"scenario":scenario,"timingContract":{**asdict(contract),"hIRMs":h_ir,"hRIMs":h_ri},"deadlineMs":deadline,"requiredBoundMs":required,"terminalTimeMs":terminal_time,"terminalStatus":terminal_status,"resultCode":result_code,"decision":decision,"selectedMode":decision_mode,"resourceState":{"activeTentative":sum(r["state"]=="TENTATIVE" for r in snap["reservations"]),"activeCommitted":len(committed),"releasedProfileUpdate":sum(r["state"]=="RELEASED_PROFILE_UPDATE" for r in snap["reservations"]),"releasedDeadline":sum(r["state"]=="RELEASED_DEADLINE" for r in snap["reservations"]),"tentativeAllocated":sum(r["tentative"] for r in resources)/2,"committedAllocated":sum(r["committed"] for r in resources)/2,"capacity":capacity},"invariants":{"resourceSafe":resource_safe,"agreementSafe":agreement_safe,"terminatedByDeadline":terminated},"events":events}
 ledger.close();return result
