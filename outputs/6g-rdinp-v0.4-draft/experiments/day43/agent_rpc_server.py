"""Persistent two-role negotiation agent exposed over localhost JSON/HTTP."""

from __future__ import annotations

import argparse,hashlib,json,os,sqlite3
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path

def canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

class Store:
 def __init__(self,path,role,clock_offset):
  self.role=role;self.clock_offset=clock_offset;self.db=sqlite3.connect(str(path),isolation_level=None);self.db.row_factory=sqlite3.Row
  self.db.executescript("""
  CREATE TABLE IF NOT EXISTS negotiations(negotiation_id TEXT PRIMARY KEY,state TEXT NOT NULL,decision TEXT NOT NULL,fencing_token TEXT,selection_digest TEXT,selected_mode TEXT,profile_version INTEGER NOT NULL,amount REAL NOT NULL,capacity REAL NOT NULL,deadline_ms INTEGER NOT NULL,terminal_true_time_ms INTEGER);
  CREATE TABLE IF NOT EXISTS messages(message_id TEXT PRIMARY KEY,request_digest TEXT NOT NULL,response_json TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS events(event_id INTEGER PRIMARY KEY AUTOINCREMENT,negotiation_id TEXT NOT NULL,message_id TEXT NOT NULL,message_type TEXT NOT NULL,true_time_ms INTEGER NOT NULL,state_after TEXT NOT NULL);
  """)
 def row(self,nid):return self.db.execute("SELECT * FROM negotiations WHERE negotiation_id=?",(nid,)).fetchone()
 def response(self,message):
  mid=message["messageId"];digest=hashlib.sha256(canonical({k:v for k,v in message.items() if k!="crashAfterPersist"})).hexdigest();cached=self.db.execute("SELECT * FROM messages WHERE message_id=?",(mid,)).fetchone()
  if cached:
   if cached["request_digest"]!=digest:raise ValueError("IDEMPOTENCY_KEY_REUSE")
   return json.loads(cached["response_json"]),True
  nid=message["negotiationId"];kind=message["messageType"];now=int(message["trueTimeMs"]);deadline=int(message["deadlineMs"]);row=self.row(nid);self.db.execute("BEGIN IMMEDIATE")
  try:
   if abs(self.clock_offset)>int(message["maxClockSkewMs"]):raise ValueError("CLOCK_SKEW_BOUND_EXCEEDED")
   if now+self.clock_offset>deadline+int(message["maxClockSkewMs"]):raise ValueError("DEADLINE_EXPIRED")
   state="";decision="NONE";fence=message.get("fencingToken");sd=message.get("selectionResultDigest");mode=message.get("selectedMode");version=int(message.get("profileVersion",1));amount=float(message.get("amount",0));capacity=float(message.get("capacity",0))
   if self.role=="RESPONDER":
    if kind=="PROPOSE":
     if amount<=0 or amount>capacity:raise ValueError("BUNDLE_RESOURCE_INFEASIBLE")
     if row is None:self.db.execute("INSERT INTO negotiations VALUES(?,?,?,?,?,?,?,?,?,?,?)",(nid,"OFFERED","NONE",fence,sd,mode,version,amount,capacity,deadline,None))
     state="OFFERED"
    elif kind=="PROFILE_UPDATE":
     if row is None or row["state"]!="OFFERED":raise ValueError("PRECONDITION_NOT_MET")
     if version<=row["profile_version"]:raise ValueError("PROFILE_VERSION_NON_MONOTONIC")
     if amount<=0 or amount>capacity:raise ValueError("BUNDLE_RESOURCE_INFEASIBLE")
     self.db.execute("UPDATE negotiations SET fencing_token=?,selection_digest=?,selected_mode=?,profile_version=?,amount=?,capacity=?,deadline_ms=? WHERE negotiation_id=?",(fence,sd,mode,version,amount,capacity,deadline,nid));state="OFFERED"
    elif kind=="COMMIT":
     if row is None or row["state"]!="OFFERED":raise ValueError("PRECONDITION_NOT_MET" if row is None else "TERMINAL_DECISION_CONFLICT")
     if fence!=row["fencing_token"]:raise ValueError("TRANSPORT_RESERVATION_FENCED")
     if sd!=row["selection_digest"] or version!=row["profile_version"]:raise ValueError("TRANSPORT_SELECTION_BINDING_MISMATCH")
     self.db.execute("UPDATE negotiations SET state='COMMITTED',decision='COMMIT',terminal_true_time_ms=? WHERE negotiation_id=?",(now,nid));state="COMMITTED";decision="COMMIT"
    elif kind=="EXPIRE":
     if row is None:raise ValueError("PRECONDITION_NOT_MET")
     if row["state"]=="OFFERED":self.db.execute("UPDATE negotiations SET state='TERMINATED',amount=0,terminal_true_time_ms=? WHERE negotiation_id=?",(now,nid));state="TERMINATED"
     else:state=row["state"];decision=row["decision"]
    else:raise ValueError("UNEXPECTED_MESSAGE")
   else:
    if kind=="LOCAL_PROPOSE":
     if row is None:self.db.execute("INSERT INTO negotiations VALUES(?,?,?,?,?,?,?,?,?,?,?)",(nid,"PROPOSED","NONE",None,sd,mode,version,0,0,deadline,None));state="PROPOSED"
    elif kind=="OFFER":
     if row is None or row["state"] not in {"PROPOSED","OFFERED"}:raise ValueError("PRECONDITION_NOT_MET")
     self.db.execute("UPDATE negotiations SET state='OFFERED',fencing_token=?,selection_digest=?,selected_mode=?,profile_version=?,deadline_ms=? WHERE negotiation_id=?",(fence,sd,mode,version,deadline,nid));state="OFFERED"
    elif kind=="LOCAL_COMMIT":
     if row is None or row["state"] not in {"OFFERED","COMMIT_SENT"}:raise ValueError("PRECONDITION_NOT_MET")
     self.db.execute("UPDATE negotiations SET state='COMMIT_SENT' WHERE negotiation_id=?",(nid,));state="COMMIT_SENT"
    elif kind=="DECISION":
     if row is None or row["state"] not in {"COMMIT_SENT","CONFIRMED"}:raise ValueError("PRECONDITION_NOT_MET")
     if row["selection_digest"]!=sd or row["fencing_token"]!=fence:raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
     self.db.execute("UPDATE negotiations SET state='CONFIRMED',decision='COMMIT',terminal_true_time_ms=? WHERE negotiation_id=?",(now,nid));state="CONFIRMED";decision="COMMIT"
    elif kind=="LOCAL_TIMEOUT":
     if row is None:raise ValueError("PRECONDITION_NOT_MET")
     if row["state"]!="CONFIRMED":self.db.execute("UPDATE negotiations SET state='TERMINATED',terminal_true_time_ms=? WHERE negotiation_id=?",(now,nid));state="TERMINATED"
     else:state="CONFIRMED";decision="COMMIT"
    else:raise ValueError("UNEXPECTED_MESSAGE")
   response={"protocol":"6G-RDINP","version":"0.4-draft","agentRole":self.role,"messageId":mid,"negotiationId":nid,"state":state,"decision":decision,"duplicate":False};self.db.execute("INSERT INTO events(negotiation_id,message_id,message_type,true_time_ms,state_after) VALUES(?,?,?,?,?)",(nid,mid,kind,now,state));self.db.execute("INSERT INTO messages VALUES(?,?,?)",(mid,digest,json.dumps(response,sort_keys=True)));self.db.execute("COMMIT");return response,False
  except Exception:
   if self.db.in_transaction:self.db.execute("ROLLBACK")
   raise
 def snapshot(self,nid):
  row=self.row(nid);events=[dict(r) for r in self.db.execute("SELECT * FROM events WHERE negotiation_id=? ORDER BY event_id",(nid,))];return {"protocol":"6G-RDINP","version":"0.4-draft","agentRole":self.role,"clockOffsetMs":self.clock_offset,"negotiation":None if row is None else dict(row),"events":events}

class Handler(BaseHTTPRequestHandler):
 store:Store
 def log_message(self,*_):pass
 def sendj(self,status,value):
  raw=json.dumps(value,sort_keys=True).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  if self.path=="/health":return self.sendj(200,{"status":"UP","role":self.store.role})
  if self.path.startswith("/negotiations/"):return self.sendj(200,self.store.snapshot(self.path.split("/")[-1]))
  self.sendj(404,{"error":{"code":"NOT_FOUND"}})
 def do_POST(self):
  try:
   n=int(self.headers.get("Content-Length","0"));message=json.loads(self.rfile.read(n));response,duplicate=self.store.response(message);response["duplicate"]=duplicate
   if message.get("crashAfterPersist"):os._exit(77)
   self.sendj(200,response)
  except ValueError as error:self.sendj(409,{"error":{"code":str(error)}})
  except Exception as error:self.sendj(400,{"error":{"code":"RPC_REQUEST_INVALID","detail":str(error)}})

def main():
 p=argparse.ArgumentParser();p.add_argument("--role",choices=["INITIATOR","RESPONDER"],required=True);p.add_argument("--db",type=Path,required=True);p.add_argument("--port",type=int,required=True);p.add_argument("--ready",type=Path,required=True);p.add_argument("--clock-offset-ms",type=int,required=True);a=p.parse_args();Handler.store=Store(a.db,a.role,a.clock_offset_ms);server=HTTPServer(("127.0.0.1",a.port),Handler);a.ready.write_text(str(a.port),encoding="utf-8")
 try:server.serve_forever(poll_interval=.03)
 finally:server.server_close()

if __name__=="__main__":main()
