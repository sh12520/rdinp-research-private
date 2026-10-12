"""Independent persistent resource participant for Day44 certified 2PC."""
from __future__ import annotations
import argparse,hashlib,json,os,sqlite3
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path

def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def cert_digest(v):
 x=dict(v);x.pop("certificateDigest",None);return digest(x)
class Store:
 def __init__(self,path,participant):
  self.participant=participant;self.db=sqlite3.connect(str(path),isolation_level=None);self.db.row_factory=sqlite3.Row;self.db.executescript("""
  CREATE TABLE IF NOT EXISTS transactions(transaction_id TEXT PRIMARY KEY,bundle_digest TEXT NOT NULL,participant_set_digest TEXT NOT NULL,state TEXT NOT NULL,amount REAL NOT NULL,capacity REAL NOT NULL,prepare_digest TEXT NOT NULL,decision_digest TEXT);
  CREATE TABLE IF NOT EXISTS messages(message_id TEXT PRIMARY KEY,request_digest TEXT NOT NULL,response_json TEXT NOT NULL);
  """)
 def process(self,m):
  mid=m["messageId"];rd=digest({k:v for k,v in m.items() if k!="crashAfterPersist"});cached=self.db.execute("SELECT * FROM messages WHERE message_id=?",(mid,)).fetchone()
  if cached:
   if cached["request_digest"]!=rd:raise ValueError("IDEMPOTENCY_KEY_REUSE")
   return json.loads(cached["response_json"]),True
  tx=m["transactionId"];row=self.db.execute("SELECT * FROM transactions WHERE transaction_id=?",(tx,)).fetchone();self.db.execute("BEGIN IMMEDIATE")
  try:
   if m["messageType"]=="PREPARE_RESOURCE":
    amount=float(m["amount"]);capacity=float(m["capacity"]);pd=digest({"transactionId":tx,"participantId":self.participant,"bundleDigest":m["bundleDigest"],"amount":amount,"capacity":capacity});vote="PREPARED" if amount>0 and amount<=capacity else "NO";state=vote if vote=="PREPARED" else "ABORTED"
    if row:
     if (row["bundle_digest"],row["participant_set_digest"],row["amount"],row["capacity"])!=(m["bundleDigest"],m["participantSetDigest"],amount,capacity):raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
     vote="PREPARED" if row["state"] in {"PREPARED","COMMITTED"} else "NO";pd=row["prepare_digest"]
    else:self.db.execute("INSERT INTO transactions VALUES(?,?,?,?,?,?,?,NULL)",(tx,m["bundleDigest"],m["participantSetDigest"],state,amount if vote=="PREPARED" else 0,capacity,pd))
    response={"participantId":self.participant,"transactionId":tx,"vote":vote,"prepareDigest":pd,"state":state}
   elif m["messageType"]=="APPLY_DECISION":
    cert=m["certificate"]
    if cert.get("certificateDigest")!=cert_digest(cert):raise ValueError("DECISION_CERTIFICATE_INVALID")
    created_abort=False
    if row is None:
     if cert.get("decision")!="ABORT":raise ValueError("PRECONDITION_NOT_MET")
     self.db.execute("INSERT INTO transactions VALUES(?,?,?,?,0,0,'NO_PREPARE',?)",(tx,cert["bundleDigest"],cert["participantSetDigest"],"ABORTED",cert["certificateDigest"]));response={"participantId":self.participant,"transactionId":tx,"state":"ABORTED","decision":"ABORT","certificateDigest":cert["certificateDigest"]};created_abort=True
    elif (cert.get("transactionId"),cert.get("bundleDigest"),cert.get("participantSetDigest"))!=(tx,row["bundle_digest"],row["participant_set_digest"]):raise ValueError("DECISION_CERTIFICATE_INVALID")
    if not created_abort:
     target="COMMITTED" if cert["decision"]=="COMMIT" else "ABORTED"
     if target=="COMMITTED" and row["state"] not in {"PREPARED","COMMITTED"}:raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
     if row["state"] in {"COMMITTED","ABORTED"} and row["state"]!=target:raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
     amount=row["amount"] if target=="COMMITTED" else 0;self.db.execute("UPDATE transactions SET state=?,amount=?,decision_digest=? WHERE transaction_id=?",(target,amount,cert["certificateDigest"],tx));response={"participantId":self.participant,"transactionId":tx,"state":target,"decision":cert["decision"],"certificateDigest":cert["certificateDigest"]}
   else:raise ValueError("UNEXPECTED_MESSAGE")
   self.db.execute("INSERT INTO messages VALUES(?,?,?)",(mid,rd,json.dumps(response,sort_keys=True)));self.db.execute("COMMIT");return response,False
  except Exception:
   if self.db.in_transaction:self.db.execute("ROLLBACK")
   raise
 def state(self,tx):
  row=self.db.execute("SELECT * FROM transactions WHERE transaction_id=?",(tx,)).fetchone();return {"protocol":"6G-RDINP","version":"0.4-draft","participantId":self.participant,"transaction":None if row is None else dict(row)}
class Handler(BaseHTTPRequestHandler):
 store:Store
 def log_message(self,*_):pass
 def sendj(self,status,v):raw=json.dumps(v,sort_keys=True).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  if self.path=="/health":return self.sendj(200,{"status":"UP","participantId":self.store.participant})
  if self.path.startswith("/transactions/"):return self.sendj(200,self.store.state(self.path.split("/")[-1]))
  self.sendj(404,{"error":{"code":"NOT_FOUND"}})
 def do_POST(self):
  try:
   m=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))));response,duplicate=self.store.process(m);response["duplicate"]=duplicate
   if m.get("crashAfterPersist"):os._exit(77)
   self.sendj(200,response)
  except ValueError as e:self.sendj(409,{"error":{"code":str(e)}})
  except Exception as e:self.sendj(400,{"error":{"code":"RPC_REQUEST_INVALID","detail":str(e)}})
def main():
 p=argparse.ArgumentParser();p.add_argument("--participant-id",required=True);p.add_argument("--db",type=Path,required=True);p.add_argument("--port",type=int,required=True);p.add_argument("--ready",type=Path,required=True);a=p.parse_args();Handler.store=Store(a.db,a.participant_id);server=HTTPServer(("127.0.0.1",a.port),Handler);a.ready.write_text(str(a.port))
 try:server.serve_forever(poll_interval=.03)
 finally:server.server_close()
if __name__=="__main__":main()
