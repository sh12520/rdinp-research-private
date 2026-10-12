"""Independent OFFLINE saved-run review. Never imports/executes protocol modules.

Own integer JCS, public-key verification, SQLite deserialization, event/effect joins.
No endpoint/test rerun. Overrides are private in-memory negative controls only.
"""
import base64
import copy
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import traceback
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from jsonschema import Draft202012Validator

REV="RDINP-A1-CANDIDATE-2"


def canonical(x):
    def text(s):
        if type(s) is not str or any(0xD800<=ord(c)<=0xDFFF for c in s):raise ValueError("Unicode scalar")
        return json.dumps(s,ensure_ascii=False,separators=(",",":"))
    def enc(v):
        if v is None:return "null"
        if type(v) is bool:return "true" if v else "false"
        if type(v) is int:
            if abs(v)>9007199254740991:raise ValueError("unsafe integer")
            return str(v)
        if type(v) is str:return text(v)
        if type(v) is list:return "["+",".join(enc(i) for i in v)+"]"
        if type(v) is dict:return "{"+",".join(text(k)+":"+enc(v[k]) for k in sorted(v,key=lambda k:k.encode("utf-16-be")))+"}"
        raise ValueError("unsupported JSON")
    return enc(x).encode("utf-8")
def load(raw):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("duplicate key")
            d[k]=v
        return d
    def fail(_):raise ValueError("noninteger")
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_float=fail,parse_constant=fail);canonical(value);return value
def sha(raw):return hashlib.sha256(raw).hexdigest()
def hash_object(kind,obj):return sha((REV+":"+kind+"\0").encode()+canonical(obj))
def b64(raw):return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
def deb64(s):
    raw=base64.b64decode(s+"="*(-len(s)%4),altchars=b"-_",validate=True)
    if b64(raw)!=s:raise ValueError("noncanonical base64")
    return raw


class Review:
    def __init__(self,run,overrides=None):self.run=Path(run).resolve();self.overrides=overrides or {};self.counts={};self.premises=[]
    def read(self,path):
        p=Path(path);rel=p.relative_to(self.run).as_posix() if p.is_absolute() else p.as_posix()
        return self.overrides[rel] if rel in self.overrides else (self.run/rel).read_bytes()
    def check(self,name,condition):
        self.counts[name]=self.counts.get(name,0)+1
        if not condition:raise AssertionError(name)
    def signed(self,raw,pins,validator):
        m=load(raw);validator.validate(m);env=m["signature"];pin=pins[env["kid"]]
        self.check("signed principal",m["sender"]==pin["principal"] and pin["revision"]==REV and pin["role"]==("initiator" if m["kind"] in ("INTENT","COMMIT") else "responder"))
        protected,empty,sig=env["value"].split(".");self.check("detached",empty=="")
        header=load(deb64(protected));expected={"alg":"ES256","crit":["rdinp_canon","rdinp_nonce","rdinp_scope"],"kid":env["kid"],"rdinp_canon":"JCS-INTEGER-SCALAR-UNICODE","rdinp_nonce":m["nonce"],"rdinp_scope":REV,"typ":"application/rdinp+jws"}
        self.check("protected header",header==expected and canonical(header)==deb64(protected))
        signature=deb64(sig);self.check("signature size",len(signature)==64)
        unsigned=dict(m);unsigned.pop("signature");key=serialization.load_pem_public_key(pin["publicKeyPem"].encode())
        self.check("P256",isinstance(key,ec.EllipticCurvePublicKey) and isinstance(key.curve,ec.SECP256R1))
        key.verify(encode_dss_signature(int.from_bytes(signature[:32],"big"),int.from_bytes(signature[32:],"big")),(protected+"."+b64(canonical(unsigned))).encode(),ec.ECDSA(hashes.SHA256()))
        self.counts["signature verified"]=self.counts.get("signature verified",0)+1;return m
    def body_digest(self,kind,request,body):
        b=copy.deepcopy(body);b.pop("receiptDigest",None)
        if kind=="DECISION":b.pop("decisionDigest",None)
        return hash_object(kind,{"revision":REV,"negotiationId":request["negotiationId"],"intentId":request["intentId"],"initiator":request["sender"],"authority":request["recipient"],"timingContractDigest":request["timingContractDigest"],"body":b})
    def database(self,path):
        db=sqlite3.connect(":memory:");db.deserialize(self.read(path));db.row_factory=sqlite3.Row;db.execute("PRAGMA query_only=ON")
        self.check("sqlite integrity",db.execute("PRAGMA integrity_check").fetchone()[0]=="ok")
        return db
    def execute(self):
        identity=load(self.read("identity.json"));manifest=load(self.read("run-manifest.json"));receipt=load(self.read("run-receipt.json"));exe=load(self.read("execution.json"))
        self.check("run artifact binding",receipt["runArtifactId"]=="sha256:"+sha(self.read("run-manifest.json")))
        self.check("source identity",identity["sourceSnapshotId"]=="sha256:"+sha(canonical(identity["source"]))==manifest["sourceSnapshotId"]==receipt["sourceSnapshotId"])
        self.check("null HEAD and unqualified",identity["gitHead"] is None and identity["qualification"] is False and receipt["qualified"] is False)
        for entry in manifest["artifacts"]:
            p=Path(entry["path"]);self.check("safe artifact path",not p.is_absolute() and ".." not in p.parts)
            raw=self.read(p);self.check("artifact hash",sha(raw)==entry["sha256"] and len(raw)==entry["bytes"])
        for entry in identity["source"]:self.check("source pin",sha(self.read("source/"+entry["path"]))==entry["sha256"])
        for stream in ("stdout","stderr"):
            raw=base64.b64decode(exe[stream+"Base64"],validate=True);self.check("captured stream",sha(raw)==exe[stream+"Sha256"])
        stderr=base64.b64decode(exe["stderrBase64"]).decode("utf-8")
        self.check("successful saved execution",exe["exitCode"]==manifest["exitCode"]==receipt["exitCode"]==0 and re.search(r"\nOK\s*$",stderr) is not None)
        match=re.search(r"Ran (\d+) tests",stderr);self.check("test count present",match is not None);test_count=int(match[1])
        self.check("test cases retained",len(list((self.run/"cases").iterdir()))==test_count)
        validator=Draft202012Validator(load(self.read("source/message.schema.json")))
        for input_path in sorted((self.run/"cases").rglob("inputs.json")):
            root=input_path.parent;data=load(self.read(input_path));pins={p["kid"]:p for p in data.get("trust",data.get("pins"))};timing=data["timing"]
            self.check("plan/policy preimage",timing["phasePlanRawSha256"]==sha(canonical(data["plan"])) and timing["policyProfileDigest"]==hash_object("POLICY",data["policy"]))
            config=hash_object("TIMING",timing);events={};messages={};verified={}
            for path in sorted(root.glob("*.events.jsonl")):
                rows=[load(line) for line in self.read(path).splitlines()];events[path.name]=rows;last=None
                for index,e in enumerate(rows):
                    self.check("ordinal",e["ordinal"]==index)
                    if e["ns"] is not None:
                        self.check("record clock monotonic",last is None or e["ns"]>=last);last=e["ns"]
                        if e.get("observedNs") is not None:self.check("observed upper record",e["observedNs"]<=e["ns"])
                    else:self.check("invalid clock explicit",e["clockError"] is not None)
                    if e["event"]=="PREMISE_VIOLATION":self.premises.append({"case":root.relative_to(self.run).as_posix(),"claim":e["claim"]})
                    if "rawBase64" in e:
                        raw=deb64(e["rawBase64"]);self.check("event raw hash",sha(raw)==e["rawSha256"]);messages[sha(raw)]=raw
            all_events=[e for rows in events.values() for e in rows]
            admitted={e["rawSha256"] for e in all_events if e["event"] in ("AUTHORIZED","SEND_ACTUAL","RESPONSE_EGRESS","TEST_RESPONSE_SUPPRESSED")}
            for h in admitted:
                self.check("raw evidence retained",h in messages);verified[h]=self.signed(messages[h],pins,validator);self.check("message contract binding",verified[h]["timingContractDigest"]==config)
            for h,m in verified.items():
                if m["kind"] in ("INTENT","COMMIT"):continue
                request=verified[m["requestRawSha256"]]
                self.check("reply request binding",m["requestJcsSha256"]==sha(canonical(request)) and m["recipient"]==request["sender"] and all(m[k]==request[k] for k in ("negotiationId","intentId","phase","attempt")))
                if m["kind"]=="PROBLEM":self.check("problem nonauthority",m["body"]["authoritative"] is False)
                else:self.check("outcome digest",self.body_digest(m["kind"],request,m["body"])==m["body"]["decisionDigest" if m["kind"]=="DECISION" else "receiptDigest"])
            for filename,rows in events.items():
                winners=set();terminal=False
                for e in rows:
                    if e["event"]=="INITIAL_READY":
                        self.check("initial event identity",e["observedNs"]-e["startNs"]==e["initialElapsedNs"] and e["initialBudgetNs"]==data["plan"]["initialBudgetMs"]*1000000)
                        if e["initialElapsedNs"]>e["initialBudgetNs"]:
                            self.check("initial overrun sends nothing",not any(v["event"]=="SEND_ACTUAL" for v in rows) and any(v["event"]=="PREMISE_VIOLATION" and v.get("claim")=="INITIAL_BUDGET" for v in rows))
                    if e["event"]=="CONTROLLER_FAULT":
                        self.check("controller fault stops sends",not any(v["event"]=="SEND_ACTUAL" and v["ordinal"]>e["ordinal"] for v in rows))
                    if e["event"]=="PHASE_WINNER_LATCH":
                        key=(e["negotiationId"],e["phase"]);self.check("unique phase latch",key not in winners and not terminal);winners.add(key)
                        self.check("strict latch cutoff",e["observedNs"] is not None and e["observedNs"]<e["cutoffNs"])
                        self.check("latch verified response",e["rawSha256"] in verified and any(v["event"]=="VERIFY_DONE" and v["rawSha256"]==e["rawSha256"] and v["ordinal"]<e["ordinal"] for v in rows))
                    if e["event"]=="TERMINAL_PUBLISHED":self.check("one terminal publication",not terminal);terminal=True;self.check("persist before publication",any(v["event"]=="TERMINAL_PERSISTED" and v["ordinal"]<e["ordinal"] for v in rows))
                    if e["event"]=="SEND_ACTUAL" and e["phase"].startswith("COMMIT"):
                        self.check("writeahead before commit send",any(v["event"]=="COMMIT_POSSIBLE_PERSISTED" and v["ordinal"]<e["ordinal"] for v in rows))
            for dbpath in sorted(root.glob("*.sqlite")):
                db=self.database(dbpath)
                try:
                    names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if "client" in names:
                        for row in db.execute("SELECT state FROM client"):
                            state=load(row[0].encode())
                            if state.get("initialReadyNs") is not None:
                                self.check("immutable initial start",any(e["event"]=="INITIAL_READY" and e["startNs"]==state["startNs"] and e["observedNs"]==state["initialReadyNs"] for e in all_events))
                            for phase,w in state.get("winners",{}).items():
                                self.check("persisted winner validated event",any(e["event"]=="PHASE_WINNER_LATCH" and e.get("negotiationId")==state["negotiationId"] and e.get("phase")==phase and e["rawSha256"]==w["responseRawSha256"] and e["observedNs"]==w["latchNs"] and e["observedNs"]<e["cutoffNs"] for e in all_events))
                            if state.get("controllerFault"):
                                self.check("persisted fault never confirmed",state["terminal"] is not None and state["terminal"]["confirmationComplete"] is False)
                                for e in all_events:
                                    if e["event"]=="CONTROLLER_FAULT" and e.get("negotiationId")==state["negotiationId"]:
                                        self.check("no ghost winner for failed selection",e["phase"] not in state["winners"])
                    if "metadata" not in names:continue
                    meta=dict(db.execute("SELECT * FROM metadata").fetchone());self.check("database contract",meta["config"]==config and meta["revision"]==REV and 0<=meta["admission"]<=meta["capacity"])
                    negotiations=[dict(r) for r in db.execute("SELECT * FROM negotiations ORDER BY neg")];effects=[dict(r) for r in db.execute("SELECT * FROM effects ORDER BY rowid")];txs={r["id"]:dict(r) for r in db.execute("SELECT * FROM transactions")}
                    usage=0;states={};commits=set()
                    for e in effects:
                        neg=e["neg"];kind=e["event"]
                        if kind=="RESERVE":self.check("one reservation",neg not in states);states[neg]="RESERVED";usage+=e["units"]
                        elif kind=="COMMIT":self.check("one commit and prerequisite reserve",neg not in commits and states.get(neg)=="RESERVED");commits.add(neg);states[neg]="CONFIRMED"
                        elif kind in ("EXPIRE","BOOT_EXPIRE","CLEANUP"):
                            self.check("release tentative only",states.get(neg)=="RESERVED");usage-=e["units"];states[neg]="EXPIRED"
                        self.check("resource prefix invariant",0<=usage<=meta["capacity"])
                        if kind in ("RESERVE","REJECT","COMMIT","EXPIRE","NOT_APPLIED"):self.check("effect transaction link",e["transaction_id"] in txs)
                    final=sum(r["units"] for r in negotiations if r["state"] in ("RESERVED","CONFIRMED"));self.check("resource final invariant",final==usage and final<=meta["capacity"])
                    for r in negotiations:
                        d=load(r["decision"].encode());request={"negotiationId":r["neg"],"intentId":r["intent"],"sender":r["principal"],"recipient":meta["authority"],"timingContractDigest":config}
                        self.check("persisted decision digest",self.body_digest("DECISION",request,d)==d["decisionDigest"] and (d["units"],d["epoch"],d["token"],d["leaseUntilNs"])==(r["units"],r["epoch"],r["token"],r["lease"]))
                        if r["receipt"]:
                            b=load(r["receipt"].encode());self.check("persisted receipt",self.body_digest("RECEIPT",request,b)==b["receiptDigest"] and b["decisionDigest"]==d["decisionDigest"] and (b["status"]=="COMMITTED")== (r["state"]=="CONFIRMED"))
                    for tx in txs.values():
                        request=verified[tx["request_raw"]];self.check("SQL request JCS binding",tx["request_jcs"]==sha(canonical(request)) and all(tx[k]==request[{"neg":"negotiationId","phase":"phase","attempt":"attempt"}[k]] for k in ("neg","phase","attempt")))
                        self.check("SQL arrival admission",any(e["event"]=="AUTHORIZED" and e["arrivalId"]==tx["arrival"] and e["rawSha256"]==tx["request_raw"] for e in all_events))
                    for e in all_events:
                        if e["event"]=="DURABLE_COMMIT_RETURN":self.check("durability SQL join",e["transactionId"] in txs and txs[e["transactionId"]]["request_raw"]==e["rawSha256"])
                        if e["event"] in ("RESPONSE_EGRESS","TEST_RESPONSE_SUPPRESSED"):
                            m=verified[e["rawSha256"]];joined=[tx for tx in txs.values() if tx["arrival"]==e["arrivalId"]]
                            if m["kind"]=="PROBLEM" and m["body"]["code"]=="INTERNAL_UNKNOWN":
                                self.check("ambiguous commit explicitly retained",any(v["event"]=="PROCESS_UNKNOWN" and v["rawSha256"]==m["requestRawSha256"] for v in all_events));continue
                            if joined:
                                self.check("response to atomic SQL body",len(joined)==1 and joined[0]["reply_kind"]==m["kind"] and load(joined[0]["body_jcs"].encode())==m["body"])
                            else:self.check("no SQL only no-effect problem",m["kind"]=="PROBLEM" and m["body"]["code"] in ("ATTEMPT_CONFLICT","NONCE_CONFLICT","IDENTITY","CLOCK"))
                    for e in all_events:
                        if e["event"]=="FINAL_COMMIT_CHECK":
                            rules=data["policy"]["resourceRules"]
                            self.check("tail guard declaration bound",e["tailBudgetNs"]==rules["commitTailBudgetNs"] and e["tailMarginNs"]==rules["commitTailMarginNs"])
                            returns=[v for v in all_events if v["event"]=="DURABLE_COMMIT_RETURN" and v.get("effectTx") and all(v[k]==e[k] for k in ("negotiationId","phase","attempt"))]
                            for returned in returns:
                                self.check("accepted strict guard",e["observedNs"]+e["tailBudgetNs"]+e["tailMarginNs"]<e["leaseUntilNs"])
                                if returned["observedNs"] is None or returned["observedNs"]>=e["leaseUntilNs"] or returned["observedNs"]-e["observedNs"]>e["tailBudgetNs"]:
                                    self.check("tail overrun not hidden",any(v["event"]=="PREMISE_VIOLATION" and v["claim"]=="STRICT_TAIL" and v["effectTx"]==returned["effectTx"] for v in all_events))
                finally:db.close()
        return {"result":"PASS_WITH_EXPLICIT_SCOPE_LIMITS","runArtifactId":receipt["runArtifactId"],"sourceSnapshotId":identity["sourceSnapshotId"],"savedTests":test_count,"checks":self.counts,"totalChecks":sum(self.counts.values()),"premiseViolationsRetained":self.premises,"reviewerSha256":sha(Path(__file__).read_bytes()),"qualification":False,"limitations":["File/signature/SQL coherence, not execution attestation or protocol proof","No qualified host/network/storage/time bounds","Private crash-fixture keys not retained; public verification pins retained","Unit synthetic clocks and intentional premise failures remain distinct from real loopback cases"]}


def negative_controls(run):
    run=Path(run).resolve();normal=next(run.glob("cases/test_v2_actual_four_phase_chain-*/fixture-0/client.events.jsonl"))
    rows=[load(line) for line in normal.read_bytes().splitlines()];index=next(i for i,e in enumerate(rows) if e["event"]=="PHASE_WINNER_LATCH")
    rows[index]["cutoffNs"]=rows[index]["observedNs"]
    rel=normal.relative_to(run).as_posix();changed=b"".join(canonical(e)+b"\n" for e in rows)
    manifest=load((run/"run-manifest.json").read_bytes())
    for item in manifest["artifacts"]:
        if item["path"]==rel:item["sha256"]=sha(changed);item["bytes"]=len(changed)
    raw=canonical(manifest);receipt=load((run/"run-receipt.json").read_bytes());receipt["runArtifactId"]="sha256:"+sha(raw)
    overrides={rel:changed,"run-manifest.json":raw,"run-receipt.json":canonical(receipt)}
    try:Review(run,overrides).execute()
    except AssertionError as e:
        if str(e)!="strict latch cutoff":raise
        return [{"control":"HASH_CONSISTENT_PRIVATE_VIEW_LATCH_EQUALITY","result":"REJECTED","reason":str(e),"originalEvidenceModified":False}]
    raise AssertionError("semantic negative control accepted")


if __name__=="__main__":
    run=Path(sys.argv[1]);out=Path(sys.argv[2]);exit_code=0
    try:
        report=Review(run).execute();report["negativeControls"]=negative_controls(run)
    except Exception as e:
        exit_code=1;report={"result":"FAIL","errorType":type(e).__name__,"error":str(e),"traceback":traceback.format_exc(),"runManifestSha256":sha((run/"run-manifest.json").read_bytes()),"reviewerSha256":sha(Path(__file__).read_bytes()),"qualification":False}
    out.parent.mkdir(exist_ok=True,parents=True)
    with out.open("xb") as f:f.write(canonical(report))
    print(json.dumps(report,indent=2,ensure_ascii=False))
    sys.exit(exit_code)
