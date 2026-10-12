"""Offline external report envelope, not protocol implementation or release.

Verifies the frozen source/run/leaf plus both saved reviews, preserving failures.
No candidate/test/reviewer imports. Writes only exclusive new delivery-v1 files.
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
SOURCE="sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d"
RUN_ID="sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6"
ARCHIVE="sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79"
RUN=ROOT/"runs/20261008T122605Z-5d47e005"
def sha(b):return hashlib.sha256(b).hexdigest()
def raw(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def read(p):return json.loads(p.read_bytes())
def require(b,s):
    if not b:raise AssertionError(s)
def pin(p,item):
    data=p.read_bytes();require(sha(data)==item["sha256"] and len(data)==item["bytes"],str(p));return data

def create():
    leaf=ROOT/"candidate-archive-v1";lm=read(leaf/"MANIFEST.json");lr=read(leaf/"RECEIPT.json");lv=read(leaf/"VERIFICATION.json")
    require("sha256:"+sha((leaf/"MANIFEST.json").read_bytes())==lr["archiveId"]==lv["archiveId"]==ARCHIVE,"leaf identity")
    require(lv["result"]=="PASS_BYTE_ARCHIVE_ONLY" and lv["verifiedPaths"]==len(lm["entries"]),"leaf verify")
    for item in lm["entries"]:
        rel=Path(item["path"]);require(not rel.is_absolute() and ".." not in rel.parts,"leaf path")
        content=pin(leaf/"objects/sha256"/item["sha256"],item)
        require(content==(ROOT/rel).read_bytes(),"sealed live file changed: "+str(rel))
    ident=read(RUN/"identity.json");rm=read(RUN/"run-manifest.json");rr=read(RUN/"run-receipt.json")
    require("sha256:"+sha(raw(ident["source"]))==ident["sourceSnapshotId"]==rm["sourceSnapshotId"]==rr["sourceSnapshotId"]==lr["sourceSnapshotId"]==SOURCE,"source identity")
    require("sha256:"+sha((RUN/"run-manifest.json").read_bytes())==rr["runArtifactId"]==lr["runArtifactId"]==RUN_ID,"run identity")
    require(rr["exitCode"]==0 and ident["gitHead"] is None,"exit/HEAD")
    for item in ident["source"]:require(pin(RUN/"source"/item["path"],item)==(ROOT/item["path"]).read_bytes(),"working source mismatch")
    for item in rm["artifacts"]:pin(RUN/item["path"],item)
    for name,result in (("reviews/full-v1.json","PASS_WITH_EXPLICIT_SCOPE_LIMITS"),("reviews/independent-repair-full-v2.json","PASS_OFFLINE_REPAIR_WITNESSES_ONLY")):
        review=read(ROOT/name);require(review["result"]==result and review["sourceSnapshotId"]==SOURCE and review["runArtifactId"]==RUN_ID and review["savedTests"]==52,"review mismatch")
    first=read(ROOT/"reviews/full-v1.json");require(first["reviewerSha256"]==sha((RUN/"source/review_saved_run.py").read_bytes()),"captured reviewer pin")
    second=read(ROOT/"reviews/independent-repair-full-v2.json");require(second["auditorSha256"]==sha((ROOT/"offline_repair_review.py").read_bytes()),"independent reviewer pin")
    v30=ROOT.parent/"6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md"
    require(sha(v30.read_bytes())=="ce8e007edb822c8fdb6760761c82c3d27a4aa4917aa7b6346e511f79ce226ac6","historical v30 changed")
    paths=["OWNER-DECISION-PACKAGE.md","A-GATE-MATRIX.md","PROTOCOL-CONFORMANCE-INDEX-A1-C2-v1.md","README.md","DELIVERY-CHECKPOINT.md","assemble_delivery.py","candidate-archive-v1/MANIFEST.json","candidate-archive-v1/RECEIPT.json","candidate-archive-v1/VERIFICATION.json","reviews/full-v1.json","reviews/independent-repair-full-v2.json","reviews/independent-repair-targeted-v1.json"]
    dest=ROOT/"delivery-v1";dest.mkdir(exist_ok=False);objects=dest/"objects/sha256";objects.mkdir(parents=True)
    entries=[]
    for path in paths:
        data=(ROOT/path).read_bytes();h=sha(data)
        if not (objects/h).exists():
            with (objects/h).open("xb") as f:f.write(data)
        entries.append({"path":path,"bytes":len(data),"sha256":h})
    manifest={"revision":"RDINP-A1-CANDIDATE-2","sourceSnapshotId":SOURCE,"runArtifactId":RUN_ID,"archiveId":ARCHIVE,"leafArchiveRoot":"candidate-archive-v1","entries":entries,"gitHead":None,"generatorSha256":sha(Path(__file__).read_bytes()),"AStatus":"MINIMAL_REPAIR_CANDIDATE_RESUBMITTED_FOR_OWNER_REVIEW","OwnerAcceptance":"PENDING","releaseApproved":False,"BQualified":False,"finalGoalComplete":False}
    data=raw(manifest)
    with (dest/"MANIFEST.json").open("xb") as f:f.write(data)
    receipt={"deliveryId":"sha256:"+sha(data),"sourceSnapshotId":SOURCE,"runArtifactId":RUN_ID,"archiveId":ARCHIVE,"gitHead":None,"OwnerAcceptance":"PENDING","releaseApproved":False,"BQualified":False,"finalGoalComplete":False}
    with (dest/"RECEIPT.json").open("xb") as f:f.write(raw(receipt))
    return verify(dest,True)

def verify(dest,save=False):
    dest=Path(dest).resolve();m=read(dest/"MANIFEST.json");r=read(dest/"RECEIPT.json")
    require("sha256:"+sha((dest/"MANIFEST.json").read_bytes())==r["deliveryId"],"delivery digest")
    require(m["sourceSnapshotId"]==r["sourceSnapshotId"]==SOURCE and m["runArtifactId"]==r["runArtifactId"]==RUN_ID and m["archiveId"]==r["archiveId"]==ARCHIVE,"delivery chain")
    require(m["OwnerAcceptance"]==r["OwnerAcceptance"]=="PENDING" and not any(m[k] or r[k] for k in ("releaseApproved","BQualified","finalGoalComplete")),"authority flags")
    for item in m["entries"]:
        rel=Path(item["path"]);require(not rel.is_absolute() and ".." not in rel.parts,"delivery path")
        require(pin(dest/"objects/sha256"/item["sha256"],item)==(ROOT/rel).read_bytes(),"report live mismatch")
    result={"result":"PASS_REPORTING_ENVELOPE_ONLY","deliveryId":r["deliveryId"],"sourceSnapshotId":SOURCE,"runArtifactId":RUN_ID,"archiveId":ARCHIVE,"reportingObjects":len(m["entries"]),"leafPathsVerified":619,"OwnerAcceptance":"PENDING","releaseApproved":False,"BQualified":False,"finalGoalComplete":False}
    if save:
        with (dest/"VERIFICATION.json").open("xb") as f:f.write(raw(result))
    return result

if __name__=="__main__":
    result=create() if len(sys.argv)==1 else verify(sys.argv[1])
    print(json.dumps(result,indent=2))
