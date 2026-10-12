"""Offline reporting envelope; separately pinned metadata tool, not protocol source."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def raw_json(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
def sha(raw):return hashlib.sha256(raw).hexdigest()


if __name__=="__main__":
    leaf=ROOT/"candidate-archive-v1";leaf_receipt=json.loads((leaf/"RECEIPT.json").read_bytes());leaf_verify=json.loads((leaf/"VERIFICATION.json").read_bytes())
    if leaf_verify["result"]!="PASS_BYTE_ARCHIVE_ONLY" or leaf_verify["archiveId"]!=leaf_receipt["archiveId"] or leaf_receipt["archiveId"]!="sha256:"+sha((leaf/"MANIFEST.json").read_bytes()):raise ValueError("leaf archive binding")
    run=ROOT/"runs"/"20261008T094027Z-be8db6aa";identity=json.loads((run/"identity.json").read_bytes())
    for pin in identity["source"]:
        if sha((ROOT/pin["path"]).read_bytes())!=pin["sha256"]:raise ValueError("protocol source changed after final regression")
    paths=["OWNER-STATUS-REPORT.md","A-GATE-MATRIX.md","PROTOCOL-CONFORMANCE-INDEX-A1-v1.md","README.md","PROGRESS.md","RUN-LOG.md","assemble_delivery.py","candidate-archive-v1/MANIFEST.json","candidate-archive-v1/RECEIPT.json","candidate-archive-v1/VERIFICATION.json","reviews/final-review-v1.json"]
    delivery=ROOT/"delivery-v1";delivery.mkdir(exist_ok=False);objects=delivery/"objects"/"sha256";objects.mkdir(parents=True)
    entries=[]
    for path in paths:
        raw=(ROOT/path).read_bytes();h=sha(raw)
        with (objects/h).open("xb") as f:f.write(raw)
        entries.append({"path":path,"bytes":len(raw),"sha256":h})
    manifest={"revision":"RDINP-A1-CANDIDATE-1","sourceSnapshotId":leaf_receipt["sourceSnapshotId"],"runArtifactId":leaf_receipt["runArtifactId"],"archiveId":leaf_receipt["archiveId"],"leafArchiveRoot":"candidate-archive-v1","gitHead":None,"entries":entries,"generatorSha256":sha(Path(__file__).read_bytes()),"AStatus":"IMPLEMENTATION_COMPLETE_CANDIDATE_READY_FOR_OWNER_ACCEPTANCE","A7OwnerAcceptance":"PENDING","releaseApproved":False,"BQualified":False,"finalGoalComplete":False}
    raw=raw_json(manifest)
    with (delivery/"MANIFEST.json").open("xb") as f:f.write(raw)
    receipt={"deliveryId":"sha256:"+sha(raw),"sourceSnapshotId":manifest["sourceSnapshotId"],"runArtifactId":manifest["runArtifactId"],"archiveId":manifest["archiveId"],"gitHead":None,"A7OwnerAcceptance":"PENDING","releaseApproved":False,"BQualified":False}
    with (delivery/"RECEIPT.json").open("xb") as f:f.write(raw_json(receipt))
    for entry in entries:
        content=(objects/entry["sha256"]).read_bytes()
        if sha(content)!=entry["sha256"] or len(content)!=entry["bytes"]:raise ValueError("delivery byte verification")
    verification={"result":"PASS_REPORTING_ENVELOPE_ONLY","deliveryId":receipt["deliveryId"],"reportingObjects":len(entries),"leafPathsVerified":leaf_verify["verifiedPaths"],"releaseApproved":False,"BQualified":False}
    with (delivery/"VERIFICATION.json").open("xb") as f:f.write(raw_json(verification))
    print(json.dumps({"receipt":receipt,"verification":verification},indent=2))
