"""Content-addressed local candidate archive; no Git, release or B attestation."""
import json
from pathlib import Path
import sys
from contracts import ROOT, REVISION, jcs, sha


def seal(run,review,name):
    run=Path(run).resolve();review=Path(review).resolve();archive=ROOT/name
    if archive.parent!=ROOT or not name.startswith("candidate-archive-"):raise ValueError("isolated archive name")
    receipt=json.loads((run/"run-receipt.json").read_bytes());identity=json.loads((run/"identity.json").read_bytes());audit=json.loads(review.read_bytes())
    if audit["result"]!="PASS_WITH_EXPLICIT_SCOPE_LIMITS" or audit["runArtifactId"]!=receipt["runArtifactId"] or audit["sourceSnapshotId"]!=receipt["sourceSnapshotId"]:raise ValueError("run/review mismatch")
    for item in identity["source"]:
        if sha((ROOT/item["path"]).read_bytes())!=item["sha256"]:raise ValueError("working source changed after regression: "+item["path"])
    baseline=json.loads((ROOT/"BASELINE-IDENTITY.json").read_bytes())
    if baseline["sourceSnapshotId"]!="sha256:4183c7e7239be7099adb929593b02bc10d4358f184678582e871a43b046e1ca0":raise ValueError("wrong repair baseline")
    for item in baseline["source"]:
        if sha((ROOT/"baseline-source"/item["path"]).read_bytes())!=item["sha256"]:raise ValueError("baseline extraction changed")
    v30=ROOT.parent/"6g-rdinp-v0.5-reliability-candidate"/"PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md"
    expected="ce8e007edb822c8fdb6760761c82c3d27a4aa4917aa7b6346e511f79ce226ac6"
    if sha(v30.read_bytes())!=expected:raise ValueError("historical v30 changed")
    archive.mkdir(exist_ok=False);objects=archive/"objects"/"sha256";objects.mkdir(parents=True)
    # Retain ALL runs/reviews, not just successful or latest cases. No source mutation.
    files=sorted(p for p in ROOT.rglob("*") if p.is_file() and archive not in p.parents and not any(part.startswith("candidate-archive-") or part=="__pycache__" for part in p.relative_to(ROOT).parts))
    entries=[]
    for p in files:
        raw=p.read_bytes();h=sha(raw);dest=objects/h
        if not dest.exists():
            with dest.open("xb") as f:f.write(raw)
        entries.append({"path":p.relative_to(ROOT).as_posix(),"bytes":len(raw),"sha256":h})
    manifest={"revision":REVISION,"sourceSnapshotId":receipt["sourceSnapshotId"],"runArtifactId":receipt["runArtifactId"],"reviewSha256":sha(review.read_bytes()),"gitHead":None,"entries":entries,"baselineSourceSnapshotId":baseline["sourceSnapshotId"],"baselineRunArtifactId":"sha256:d7f81937930e854783a6248f514af35c9c89e2759db8377c3c5bca1d4fa35022","baselineArchiveId":"sha256:9f1cbb5c4f6b93a68ae4a9c4fd8e606687f7c65ccf51f492b6a46f81ee610b71","historicalPins":[{"path":str(v30),"sha256":expected}],"scope":"LOCAL_IMPLEMENTATION_CANDIDATE_FOR_OWNER_ACCEPTANCE","releaseApproved":False,"BQualified":False}
    raw=jcs(manifest)
    with (archive/"MANIFEST.json").open("xb") as f:f.write(raw)
    result={"archiveId":"sha256:"+sha(raw),"sourceSnapshotId":receipt["sourceSnapshotId"],"runArtifactId":receipt["runArtifactId"],"gitHead":None,"archive":str(archive),"files":len(entries),"uniqueObjects":len(list(objects.iterdir())),"releaseApproved":False,"BQualified":False}
    with (archive/"RECEIPT.json").open("xb") as f:f.write(jcs(result))
    return result


def verify(archive):
    archive=Path(archive);manifest=json.loads((archive/"MANIFEST.json").read_bytes());receipt=json.loads((archive/"RECEIPT.json").read_bytes())
    if receipt["archiveId"]!="sha256:"+sha((archive/"MANIFEST.json").read_bytes()):raise ValueError("archive digest")
    count=0
    for item in manifest["entries"]:
        rel=Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:raise ValueError("archive path")
        raw=(archive/"objects"/"sha256"/item["sha256"]).read_bytes()
        if len(raw)!=item["bytes"] or sha(raw)!=item["sha256"]:raise ValueError("archive object")
        count+=1
    return {"result":"PASS_BYTE_ARCHIVE_ONLY","archiveId":receipt["archiveId"],"verifiedPaths":count,"releaseApproved":False,"BQualified":False}


if __name__=="__main__":
    if sys.argv[1]=="seal":result=seal(sys.argv[2],sys.argv[3],sys.argv[4])
    elif sys.argv[1]=="verify":
        result=verify(sys.argv[2])
        with (Path(sys.argv[2])/"VERIFICATION.json").open("xb") as f:f.write(jcs(result))
    else:raise ValueError("seal/verify")
    print(json.dumps(result,indent=2))
