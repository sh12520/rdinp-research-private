"""Read-only independent file/hash/identity checks; output only a new review receipt."""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = HERE / "sealed-archive-v1"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def main():
    output = ARCHIVE / "VERIFICATION-v1.json"
    if output.exists():
        raise ValueError("verification output must be new")
    manifest_raw = (ARCHIVE / "ARCHIVE-MANIFEST.json").read_bytes()
    manifest = json.loads(manifest_raw)
    receipt = json.loads((ARCHIVE / "ARCHIVE-RECEIPT.json").read_bytes())
    failures = []
    checks = 0
    def need(condition, label):
        nonlocal checks
        checks += 1
        if not condition:
            failures.append(label)
    need(sha(manifest_raw) == receipt["manifestSha256"], "manifest external digest")
    need("sha256:" + sha(manifest_raw) == receipt["archiveId"], "archiveId")
    desc_raw = json.dumps(manifest["sourceSnapshotDescriptor"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    need("sha256:" + sha(desc_raw) == manifest["sourceSnapshotId"] == receipt["sourceSnapshotId"], "sourceSnapshotId")
    need(manifest["runArtifactId"] == receipt["runArtifactId"], "runArtifactId")
    need(manifest["gitHead"] is None and receipt["gitHead"] is None, "HEAD remains null")
    entries = manifest["entries"]
    need(len(entries) == receipt["selectedPathCount"], "selected path count")
    need(len({e["workspacePath"] for e in entries}) == len(entries), "unique paths")
    known = {}
    for e in entries:
        path = (ROOT / e["workspacePath"]).resolve()
        obj = (ARCHIVE / e["objectPath"]).resolve()
        need(path.is_relative_to(ROOT) and obj.is_relative_to(ARCHIVE), e["workspacePath"] + " containment")
        need(e["objectPath"] == "objects/sha256/" + e["sha256"], e["workspacePath"] + " content addressing")
        raw = obj.read_bytes()
        need(sha(raw) == e["sha256"] and len(raw) == e["byteLength"], e["workspacePath"] + " copied content")
        need(sha(path.read_bytes()) == e["sha256"], e["workspacePath"] + " workspace unchanged")
        known[e["workspacePath"]] = e
    need(len({e["sha256"] for e in entries}) == receipt["uniqueObjectCount"], "unique object count")
    need(sum(e["byteLength"] for e in entries) == receipt["totalSelectedBytes"], "selected bytes")
    need(sum(p.stat().st_size for p in (ARCHIVE/"objects"/"sha256").iterdir()) == receipt["uniqueObjectBytes"], "object bytes")
    need(all(e["workspacePath"] in known and known[e["workspacePath"]]["sha256"] == e["sha256"] for e in manifest["sourceSnapshotDescriptor"]["entries"]), "source descriptor members")
    for resolution in manifest["historicalGenerationResolutions"]:
        need(all(known[p]["sha256"] == resolution["historicalSha256"] for p in resolution["matchingHistoricalSnapshots"]), "historical generation " + resolution["logicalPath"])
    # Inspect only research Markdown navigation, not protocol conformance.
    research_prefix = HERE.relative_to(ROOT).as_posix() + "/"
    local_links = 0
    for e in entries:
        if e["workspacePath"].startswith(research_prefix) and e["workspacePath"].endswith(".md"):
            text = (ARCHIVE/e["objectPath"]).read_text(encoding="utf-8")
            for link in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
                if "://" in link or link.startswith("#"):
                    continue
                target = (ROOT/e["workspacePath"]).parent.joinpath(link.split("#")[0]).resolve()
                need(target.is_file(), "research link " + e["workspacePath"] + " -> " + link)
                local_links += 1
    for name in ("evidence-review-v2.json","saved-sqlite-review-v1.json"):
        rel = research_prefix + name
        review = json.loads((ARCHIVE/known[rel]["objectPath"]).read_bytes())
        need(review["status"] == "PASS_WITH_EXPLICIT_SCOPE_LIMITS", name + " bounded review status")
        need(review["protocolComplete"] is False and review["domainQualified"] is False, name + " limits")
    result = dict(recordVersion="RDINP-A-ARCHIVE-INDEPENDENT-FILE-VERIFICATION-V1",
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),status="PASS_SCOPED_ARCHIVE_INTEGRITY_ONLY" if not failures else "FAILED",
        checks=checks,failures=failures,localResearchLinksChecked=local_links,
        archiveId=receipt["archiveId"],sourceSnapshotId=receipt["sourceSnapshotId"],runArtifactId=receipt["runArtifactId"],
        selectedPathCount=len(entries),validatorSourceSha256=sha(Path(__file__).read_bytes()),
        originalProgramsExecuted=0,originalTestsExecuted=0,experimentsExecuted=0,gitHead=None,
        protocolComplete=False,domainQualified=False,ownerArchiveAcceptance=False,
        limits="No execution authentication, protocol completeness, real resource/time/loss or operating-domain qualification.")
    with output.open("xb") as stream:
        stream.write(json.dumps(result, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    print(json.dumps(result, indent=2))
    return 0 if not failures else 1

if __name__ == "__main__":
    raise SystemExit(main())
