"""Crashable persistent negotiation coordinator for two resource participants."""
from __future__ import annotations
import argparse,hashlib,json,os,sqlite3,urllib.error,urllib.request
from pathlib import Path
def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def post(url,payload):
 data=json.dumps(payload).encode();req=urllib.request.Request(url+"/event",data=data,headers={"Content-Type":"application/json"})
 try:
  with urllib.request.urlopen(req,timeout=1) as r:return json.loads(r.read())
 except Exception as e:raise RuntimeError("RESOURCE_AGENT_UNAVAILABLE") from e
def get(url,tx):
 with urllib.request.urlopen(url+f"/transactions/{tx}",timeout=1) as r:return json.loads(r.read())
class Log:
 def __init__(self,path):self.db=sqlite3.connect(str(path),isolation_level=None);self.db.row_factory=sqlite3.Row;self.db.executescript("CREATE TABLE IF NOT EXISTS tx(transaction_id TEXT PRIMARY KEY,bundle_digest TEXT,participant_set_digest TEXT,decision_by_ms INTEGER,decision TEXT,certificate_json TEXT);CREATE TABLE IF NOT EXISTS votes(transaction_id TEXT,participant_id TEXT,vote TEXT,prepare_digest TEXT,PRIMARY KEY(transaction_id,participant_id));")
 def create(self,c):self.db.execute("INSERT OR IGNORE INTO tx VALUES(?,?,?,?,NULL,NULL)",(c["transactionId"],c["bundleDigest"],c["participantSetDigest"],c["decisionByMs"]))
 def vote(self,tx,p,v,d):self.db.execute("INSERT OR REPLACE INTO votes VALUES(?,?,?,?)",(tx,p,v,d))
 def decision(self,c,value,reason):
  row=self.db.execute("SELECT * FROM tx WHERE transaction_id=?",(c["transactionId"],)).fetchone()
  if row["decision"]:return json.loads(row["certificate_json"])
  cert={"protocol":"6G-RDINP","version":"0.4-draft","messageType":"BUNDLE_DECISION_CERTIFICATE","transactionId":c["transactionId"],"bundleDigest":c["bundleDigest"],"participantSetDigest":c["participantSetDigest"],"decision":value,"reasonCode":reason,"decisionByMs":c["decisionByMs"]};cert["certificateDigest"]=digest(cert);self.db.execute("UPDATE tx SET decision=?,certificate_json=? WHERE transaction_id=?",(value,json.dumps(cert,sort_keys=True),c["transactionId"]));return cert
 def read(self,tx):return self.db.execute("SELECT * FROM tx WHERE transaction_id=?",(tx,)).fetchone()
def prepare_message(c,p,crash=False):return {"messageId":f"{c['transactionId']}-prepare-{p}","messageType":"PREPARE_RESOURCE","transactionId":c["transactionId"],"bundleDigest":c["bundleDigest"],"participantSetDigest":c["participantSetDigest"],"amount":c["amounts"][p],"capacity":c["capacities"][p],"crashAfterPersist":crash}
def decide_message(c,p,cert,crash=False,tamper=False):
 x=dict(cert)
 if tamper:x["bundleDigest"]="0"*64
 return {"messageId":f"{c['transactionId']}-decide-{p}-{cert['decision'].lower()}","messageType":"APPLY_DECISION","transactionId":c["transactionId"],"certificate":x,"crashAfterPersist":crash}
def main():
 p=argparse.ArgumentParser();p.add_argument("--config",type=Path,required=True);p.add_argument("--case",type=Path,required=True);p.add_argument("--db",type=Path,required=True);p.add_argument("--mode",choices=["NORMAL","RECOVER"],required=True);p.add_argument("--crash-after",default="NONE");p.add_argument("--result",type=Path,required=True);a=p.parse_args();endpoints=json.loads(a.config.read_text())["endpoints"];c=json.loads(a.case.read_text());log=Log(a.db);log.create(c);tx=c["transactionId"]
 try:
  if a.mode=="NORMAL":
   votes=[]
   for index,pid in enumerate(sorted(endpoints)):
    response=post(endpoints[pid],prepare_message(c,pid,c.get("crashPrepareParticipant")==pid));log.vote(tx,pid,response["vote"],response["prepareDigest"]);votes.append(response["vote"])
    if a.crash_after=="PREPARE_ONE" and index==0:os._exit(77)
   if a.crash_after=="ALL_PREPARED":os._exit(77)
   cert=log.decision(c,"COMMIT" if all(v=="PREPARED" for v in votes) else "ABORT","ALL_PREPARED" if all(v=="PREPARED" for v in votes) else "PARTICIPANT_REJECTED")
   if a.crash_after=="DECISION_LOG":os._exit(77)
  else:
   row=log.read(tx)
   if row["decision"]:cert=json.loads(row["certificate_json"])
   else:
    recovered_votes=[]
    for pid in sorted(endpoints):
     state=get(endpoints[pid],tx)["transaction"]
     if state:
      vote="PREPARED" if state["state"] in {"PREPARED","COMMITTED"} else "NO";log.vote(tx,pid,vote,state["prepare_digest"]);recovered_votes.append(vote)
     elif c.get("allowCompleteBeforeCutoff"):
      response=post(endpoints[pid],prepare_message(c,pid));log.vote(tx,pid,response["vote"],response["prepareDigest"]);recovered_votes.append(response["vote"])
    can_commit=c.get("allowCompleteBeforeCutoff") and len(recovered_votes)==len(endpoints) and all(v=="PREPARED" for v in recovered_votes);cert=log.decision(c,"COMMIT" if can_commit else "ABORT","RECOVERED_ALL_PREPARED" if can_commit else "PRESUMED_ABORT_AFTER_CUTOFF")
  applied=[]
  for index,pid in enumerate(sorted(endpoints)):
   response=post(endpoints[pid],decide_message(c,pid,cert,a.mode=="NORMAL" and c.get("crashDecideParticipant")==pid,a.mode=="NORMAL" and c.get("tamperParticipant")==pid));applied.append(response["state"])
   if a.crash_after=="DECIDE_ONE" and index==0:os._exit(77)
  a.result.write_text(json.dumps({"status":"DONE","decision":cert["decision"],"certificate":cert,"states":applied},indent=2))
 except Exception as e:a.result.write_text(json.dumps({"status":"INTERRUPTED","error":str(e)}));raise SystemExit(2)
if __name__=="__main__":main()
