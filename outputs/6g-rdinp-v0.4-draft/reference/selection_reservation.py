"""SQLite ledger binding transport selection, Profile version, and resources."""

from __future__ import annotations

import hashlib,json,sqlite3,uuid
from datetime import datetime,timezone
from pathlib import Path
from typing import Any


class SelectionReservationError(RuntimeError):
 def __init__(self,code:str,detail:str):super().__init__(f"{code}: {detail}");self.code=code;self.detail=detail


def canonical(value:Any)->bytes:return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def selection_result_digest(*,profile_id:str,profile_version:int,selected_mode:str,nominal_wire_bytes:int,corrected_latency_ms:int,deadline_ms:int)->str:
 return hashlib.sha256(canonical({"profileId":profile_id,"profileVersion":profile_version,"selectedMode":selected_mode,"nominalWireBytes":nominal_wire_bytes,"correctedWorstLatencyMs":corrected_latency_ms,"deadlineMs":deadline_ms})).hexdigest()


class SelectionReservationLedger:
 def __init__(self,path: str|Path=":memory:"):
  self.db=sqlite3.connect(str(path),isolation_level=None);self.db.row_factory=sqlite3.Row;self.db.execute("PRAGMA foreign_keys=ON")
  self.db.executescript("""
  CREATE TABLE IF NOT EXISTS transport_resources(resource_id TEXT PRIMARY KEY,version INTEGER NOT NULL,unit TEXT NOT NULL,capacity REAL NOT NULL,tentative REAL NOT NULL DEFAULT 0,committed REAL NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS transport_reservations(reservation_id TEXT PRIMARY KEY,negotiation_id TEXT NOT NULL,profile_id TEXT NOT NULL,profile_version INTEGER NOT NULL,selection_digest TEXT NOT NULL,selected_mode TEXT NOT NULL,nominal_wire_bytes INTEGER NOT NULL,corrected_latency_ms INTEGER NOT NULL,deadline_ms INTEGER NOT NULL,idempotency_key TEXT NOT NULL UNIQUE,fencing_token TEXT NOT NULL,state TEXT NOT NULL,supersedes_id TEXT);
  CREATE TABLE IF NOT EXISTS transport_items(reservation_id TEXT NOT NULL,resource_id TEXT NOT NULL,resource_version INTEGER NOT NULL,amount REAL NOT NULL,unit TEXT NOT NULL,PRIMARY KEY(reservation_id,resource_id));
  CREATE TABLE IF NOT EXISTS reselection_results(idempotency_key TEXT PRIMARY KEY,request_digest TEXT NOT NULL,result_json TEXT NOT NULL);
  """)
 def close(self):self.db.close()
 def add_resource(self,resource_id:str,version:int,unit:str,capacity:float):
  if version<1 or capacity<0:raise SelectionReservationError("RESOURCE_VECTOR_INVALID","invalid resource")
  self.db.execute("INSERT INTO transport_resources VALUES(?,?,?,?,0,0) ON CONFLICT(resource_id) DO UPDATE SET version=excluded.version,unit=excluded.unit,capacity=excluded.capacity",(resource_id,version,unit,capacity))
 def set_capacity(self,resource_id:str,capacity:float):
  if capacity<0:raise SelectionReservationError("RESOURCE_VECTOR_INVALID","negative capacity")
  self.db.execute("UPDATE transport_resources SET capacity=? WHERE resource_id=?",(capacity,resource_id))
 def _normalize(self,items):
  result=sorted(({"resourceId":str(i["resourceId"]),"resourceVersion":int(i["resourceVersion"]),"amount":float(i["amount"]),"unit":str(i["unit"])} for i in items),key=lambda x:x["resourceId"])
  if len(result)<2 or len({i["resourceId"] for i in result})!=len(result) or any(i["amount"]<=0 for i in result):raise SelectionReservationError("RESOURCE_VECTOR_INVALID","requires at least two unique positive resource dimensions")
  return result
 def _verify_binding(self,selection):
  expected=selection_result_digest(profile_id=selection["profileId"],profile_version=int(selection["profileVersion"]),selected_mode=selection["selectedMode"],nominal_wire_bytes=int(selection["nominalWireBytes"]),corrected_latency_ms=int(selection["correctedWorstLatencyMs"]),deadline_ms=int(selection["deadlineMs"]))
  if selection["selectionResultDigest"]!=expected:raise SelectionReservationError("TRANSPORT_SELECTION_BINDING_MISMATCH","selection fields do not match digest")
 def _check_items(self,items):
  for item in items:
   row=self.db.execute("SELECT * FROM transport_resources WHERE resource_id=?",(item["resourceId"],)).fetchone()
   if row is None or row["version"]!=item["resourceVersion"] or row["unit"]!=item["unit"]:raise SelectionReservationError("RESOURCE_VERSION_CONFLICT","resource identity/version mismatch")
   if row["tentative"]+row["committed"]+item["amount"]>row["capacity"]:raise SelectionReservationError("BUNDLE_RESOURCE_INFEASIBLE","transport resource capacity insufficient")
 def _receipt(self,reservation_id):
  row=self.db.execute("SELECT * FROM transport_reservations WHERE reservation_id=?",(reservation_id,)).fetchone()
  return {"protocol":"6G-RDINP","version":"0.4-draft","messageType":"TRANSPORT_RESERVATION_RECEIPT","reservationId":row["reservation_id"],"previousReservationId":row["supersedes_id"],"negotiationId":row["negotiation_id"],"profileId":row["profile_id"],"profileVersion":row["profile_version"],"selectionResultDigest":row["selection_digest"],"selectedMode":row["selected_mode"],"nominalWireBytes":row["nominal_wire_bytes"],"correctedWorstLatencyMs":row["corrected_latency_ms"],"deadlineMs":row["deadline_ms"],"fencingToken":row["fencing_token"],"status":row["state"]}
 def _insert(self,negotiation_id,idempotency_key,selection,items,supersedes_id=None):
  rid=str(uuid.uuid4());token=str(uuid.uuid4());self.db.execute("INSERT INTO transport_reservations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,negotiation_id,selection["profileId"],selection["profileVersion"],selection["selectionResultDigest"],selection["selectedMode"],selection["nominalWireBytes"],selection["correctedWorstLatencyMs"],selection["deadlineMs"],idempotency_key,token,"TENTATIVE",supersedes_id))
  for item in items:self.db.execute("INSERT INTO transport_items VALUES(?,?,?,?,?)",(rid,item["resourceId"],item["resourceVersion"],item["amount"],item["unit"]));self.db.execute("UPDATE transport_resources SET tentative=tentative+? WHERE resource_id=?",(item["amount"],item["resourceId"]))
  return rid
 def reserve(self,*,negotiation_id,idempotency_key,selection,items):
  self._verify_binding(selection);items=self._normalize(items);self.db.execute("BEGIN IMMEDIATE")
  try:
   old=self.db.execute("SELECT * FROM transport_reservations WHERE idempotency_key=?",(idempotency_key,)).fetchone()
   if old:
    old_items=[{"resourceId":r["resource_id"],"resourceVersion":r["resource_version"],"amount":r["amount"],"unit":r["unit"]} for r in self.db.execute("SELECT * FROM transport_items WHERE reservation_id=? ORDER BY resource_id",(old["reservation_id"],)).fetchall()]
    same=old["negotiation_id"]==negotiation_id and old["selection_digest"]==selection["selectionResultDigest"] and old_items==items
    if not same:raise SelectionReservationError("BUNDLE_ATOMICITY_CONFLICT","reservation idempotency key reused with different binding")
    self.db.execute("COMMIT");return self._receipt(old["reservation_id"])
   self._check_items(items);rid=self._insert(negotiation_id,idempotency_key,selection,items);self.db.execute("COMMIT");return self._receipt(rid)
  except Exception:
   if self.db.in_transaction:self.db.execute("ROLLBACK")
   raise
 def reselect(self,*,reservation_id,idempotency_key,selection,items):
  self._verify_binding(selection);items=self._normalize(items);request_digest=hashlib.sha256(canonical({"reservationId":reservation_id,"selection":selection,"items":items})).hexdigest();self.db.execute("BEGIN IMMEDIATE")
  try:
   cached=self.db.execute("SELECT * FROM reselection_results WHERE idempotency_key=?",(idempotency_key,)).fetchone()
   if cached:
    if cached["request_digest"]!=request_digest:raise SelectionReservationError("BUNDLE_ATOMICITY_CONFLICT","reselection idempotency key reused")
    self.db.execute("COMMIT");return json.loads(cached["result_json"])
   old=self.db.execute("SELECT * FROM transport_reservations WHERE reservation_id=?",(reservation_id,)).fetchone()
   if old is None:raise SelectionReservationError("BUNDLE_ATOMICITY_CONFLICT","unknown reservation")
   if old["state"]=="COMMITTED":raise SelectionReservationError("TERMINAL_TRANSPORT_MODE_CONFLICT","committed transport mode is immutable")
   if old["state"]!="TENTATIVE":raise SelectionReservationError("BUNDLE_ATOMICITY_CONFLICT","reservation is not replaceable")
   if selection["profileId"]!=old["profile_id"] or int(selection["profileVersion"])<=old["profile_version"]:raise SelectionReservationError("PROFILE_VERSION_NON_MONOTONIC","reselection must pin a newer version of the same Profile")
   old_items=self.db.execute("SELECT * FROM transport_items WHERE reservation_id=?",(reservation_id,)).fetchall()
   for item in old_items:self.db.execute("UPDATE transport_resources SET tentative=tentative-? WHERE resource_id=?",(item["amount"],item["resource_id"]))
   self.db.execute("UPDATE transport_reservations SET state='RELEASED_PROFILE_UPDATE' WHERE reservation_id=?",(reservation_id,))
   try:self._check_items(items)
   except SelectionReservationError as error:
    if error.code!="BUNDLE_RESOURCE_INFEASIBLE":raise
    result={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"TRANSPORT_RESERVATION_RECEIPT","reservationId":None,"previousReservationId":reservation_id,"negotiationId":old["negotiation_id"],"profileId":selection["profileId"],"profileVersion":selection["profileVersion"],"selectionResultDigest":selection["selectionResultDigest"],"selectedMode":None,"nominalWireBytes":selection["nominalWireBytes"],"correctedWorstLatencyMs":selection["correctedWorstLatencyMs"],"deadlineMs":selection["deadlineMs"],"fencingToken":None,"status":"REJECTED_RESOURCE_INFEASIBLE"}
    self.db.execute("INSERT INTO reselection_results VALUES(?,?,?)",(idempotency_key,request_digest,json.dumps(result,sort_keys=True)));self.db.execute("COMMIT");return result
   rid=self._insert(old["negotiation_id"],idempotency_key,selection,items,reservation_id);result=self._receipt(rid);self.db.execute("INSERT INTO reselection_results VALUES(?,?,?)",(idempotency_key,request_digest,json.dumps(result,sort_keys=True)));self.db.execute("COMMIT");return result
  except Exception:
   if self.db.in_transaction:self.db.execute("ROLLBACK")
   raise
 def commit(self,reservation_id,*,fencing_token,profile_version,selection_result_digest):
  self.db.execute("BEGIN IMMEDIATE")
  try:
   row=self.db.execute("SELECT * FROM transport_reservations WHERE reservation_id=?",(reservation_id,)).fetchone()
   if row is None or row["fencing_token"]!=fencing_token:raise SelectionReservationError("TRANSPORT_RESERVATION_FENCED","unknown reservation or fencing mismatch")
   if row["state"] in {"RELEASED_PROFILE_UPDATE","RELEASED_DEADLINE"}:raise SelectionReservationError("TRANSPORT_RESERVATION_FENCED","reservation fence is no longer active")
   if row["profile_version"]!=profile_version or row["selection_digest"]!=selection_result_digest:raise SelectionReservationError("TRANSPORT_SELECTION_BINDING_MISMATCH","commit does not match reserved selection")
   if row["state"]=="COMMITTED":self.db.execute("COMMIT");return self._receipt(reservation_id)
   if row["state"]!="TENTATIVE":raise SelectionReservationError("TERMINAL_TRANSPORT_MODE_CONFLICT","reservation is not commit eligible")
   for item in self.db.execute("SELECT * FROM transport_items WHERE reservation_id=?",(reservation_id,)).fetchall():self.db.execute("UPDATE transport_resources SET tentative=tentative-?,committed=committed+? WHERE resource_id=?",(item["amount"],item["amount"],item["resource_id"]))
   self.db.execute("UPDATE transport_reservations SET state='COMMITTED' WHERE reservation_id=?",(reservation_id,));self.db.execute("COMMIT");return self._receipt(reservation_id)
  except Exception:
   if self.db.in_transaction:self.db.execute("ROLLBACK")
   raise
 def expire(self,reservation_id):
  """Release an uncommitted reservation at its deterministic time guard."""
  self.db.execute("BEGIN IMMEDIATE")
  try:
   row=self.db.execute("SELECT * FROM transport_reservations WHERE reservation_id=?",(reservation_id,)).fetchone()
   if row is None:raise SelectionReservationError("BUNDLE_ATOMICITY_CONFLICT","unknown reservation")
   if row["state"]=="RELEASED_DEADLINE":self.db.execute("COMMIT");return
   if row["state"]!="TENTATIVE":raise SelectionReservationError("TERMINAL_TRANSPORT_MODE_CONFLICT","only tentative reservation may expire")
   for item in self.db.execute("SELECT * FROM transport_items WHERE reservation_id=?",(reservation_id,)).fetchall():self.db.execute("UPDATE transport_resources SET tentative=tentative-? WHERE resource_id=?",(item["amount"],item["resource_id"]))
   self.db.execute("UPDATE transport_reservations SET state='RELEASED_DEADLINE' WHERE reservation_id=?",(reservation_id,));self.db.execute("COMMIT")
  except Exception:
   if self.db.in_transaction:self.db.execute("ROLLBACK")
   raise
 def snapshot(self):return {"resources":[dict(r) for r in self.db.execute("SELECT * FROM transport_resources ORDER BY resource_id")],"reservations":[dict(r) for r in self.db.execute("SELECT * FROM transport_reservations ORDER BY rowid")],"items":[dict(r) for r in self.db.execute("SELECT * FROM transport_items ORDER BY reservation_id,resource_id")]}
