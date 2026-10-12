"""Copy only scoped existing files to a new content-addressed archive.

No protocol imports, processes, network, tests, original-file writes or Git.
Do not rerun against an existing archive; preserve failed attempts.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TARGET = HERE / "sealed-archive-v1"
RUN_SHA = "874f6b761a19aa615ae47f43628d5203bf51a28efbd9a07ffa6b6682e0a83616"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out

def parse(raw):
    def bad(value):
        raise ValueError("nonfinite JSON")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=bad)

def canonical(value):
    # Archive metadata encoding only, not protocol JCS.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def main():
    if TARGET.exists():
        raise ValueError("archive already exists; no overwrite or deletion")
    payloads = {}
    reasons = {}
    def read(rel, expected=None, reason="explicit-source"):
        path = (ROOT / rel).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError("missing/outside workspace input: " + rel)
        normalized = path.relative_to(ROOT).as_posix()
        raw = path.read_bytes()
        if expected is not None and sha(raw) != expected:
            raise ValueError("input pin mismatch: " + normalized)
        if normalized in payloads and payloads[normalized] != raw:
            raise ValueError("input changed during collection: " + normalized)
        payloads[normalized] = raw
        reasons.setdefault(normalized, set()).add(reason)
        return raw

    scope_rel = (HERE / "ARCHIVE-SCOPE.json").relative_to(ROOT).as_posix()
    scope = parse(read(scope_rel, reason="research-artifact"))
    review = parse(read(scope["historicalReview"], reason="independent-review"))
    if review["status"] != "PASS_WITH_EXPLICIT_SCOPE_LIMITS" or review["originalRunSha256"] != RUN_SHA:
        raise ValueError("saved Node review not accepted")
    for rel, expected in review["allInputsSha256"].items():
        read(rel, expected, "node-reviewed-historical-input")
    for pinset in scope["metadataPinSets"]:
        metadata = parse(read(pinset["path"], reason="prior-scope-snapshot"))
        for rel, expected in metadata[pinset["key"]].items():
            read(rel, expected, "prior-scope-pinned-source")
    for rel in scope["additionalPaths"]:
        read(rel, reason="explicit-a-gate-source")
    for path in sorted(HERE.iterdir()):
        if path.is_file():
            read(path.relative_to(ROOT).as_posix(), reason="research-artifact")
    sql_review = parse(payloads[(HERE / "saved-sqlite-review-v1.json").relative_to(ROOT).as_posix()])
    if sql_review["status"] != "PASS_WITH_EXPLICIT_SCOPE_LIMITS":
        raise ValueError("saved SQLite review not accepted")
    read(sql_review["sourceRunPath"], sql_review["sourceRunSha256"], "sqlite-reviewed-historical-input")
    for script, saved in (("audit_saved_evidence.py", review), ("audit_saved_sqlite.py", sql_review)):
        script_rel = (HERE / script).relative_to(ROOT).as_posix()
        if sha(payloads[script_rel]) != saved["validatorSourceSha256"]:
            raise ValueError("reviewer source differs from reviewed version")
    if sum(map(len, payloads.values())) > scope["sizeCapBytes"]:
        raise ValueError("scoped archive exceeds size cap; do not broaden automatically")
    for resolution in review["resolvedHistoricalGenerations"]:
        matches = resolution["matchingHistoricalSnapshots"]
        if not matches or not all(sha(payloads[p]) == resolution["historicalSha256"] for p in matches):
            raise ValueError("historical source generation unresolved")

    entries = []
    research_prefix = HERE.relative_to(ROOT).as_posix() + "/"
    for rel, raw in sorted(payloads.items()):
        research = rel.startswith(research_prefix)
        source = (rel.endswith((".py", ".js", ".yaml", ".yml", ".md", ".schema.json")) or "/examples/" in rel)
        role = ("research-tool-source" if rel.endswith(".py") else "research-artifact") if research else ("historical-source" if source else "historical-record")
        digest = sha(raw)
        entries.append(dict(workspacePath=rel,sha256=digest,byteLength=len(raw),
            objectPath="objects/sha256/" + digest,role=role,selectionReasons=sorted(reasons[rel])))
    descriptor = dict(kind="SELECTED_MULTI_GENERATION_HISTORICAL_SOURCE_SET_NOT_EXECUTABLE_RELEASE",
        gitHead=None,entries=[{k: e[k] for k in ("workspacePath","sha256","byteLength")} for e in entries if e["role"] == "historical-source"])
    source_id = "sha256:" + sha(canonical(descriptor))
    manifest = dict(recordVersion="RDINP-A-OVERNIGHT-ARCHIVE-MANIFEST-V1",
        createdAtUtc=datetime.now(timezone.utc).isoformat(),archiveKind=scope["kind"],
        qualificationStatus="SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",gitHead=None,
        sourceSnapshotId=source_id,sourceSnapshotDescriptor=descriptor,runArtifactId="sha256:" + RUN_SHA,
        additionalRunArtifactIds=["sha256:" + sql_review["sourceRunSha256"]],
        historicalGenerationResolutions=review["resolvedHistoricalGenerations"],entries=entries,
        scope=scope,approvalState="OWNER_APPROVAL_REQUIRED",protocolComplete=False,domainQualified=False,
        tool=dict(path=Path(__file__).relative_to(ROOT).as_posix(),sha256=sha(Path(__file__).read_bytes()),
            pythonVersion=platform.python_version()),
        limits=["Byte-copy/integrity and saved-input semantic review only; not authenticated execution or approval.",
            "Multi-generation sources are kept distinct; sourceSnapshotId is not one release revision.",
            "No claim of full repository or all Markdown/external-reference closure.",
            "Initial failed Node reviewer lacked self-hash; preserved text snapshot does not attest past execution."])
    manifest_raw = canonical(manifest) + b"\n"
    archive_id = "sha256:" + sha(manifest_raw)
    TARGET.mkdir()
    objects = TARGET / "objects" / "sha256"
    objects.mkdir(parents=True)
    seen = set()
    for e in entries:
        if e["sha256"] not in seen:
            with (objects / e["sha256"]).open("xb") as stream:
                stream.write(payloads[e["workspacePath"]])
            seen.add(e["sha256"])
        copied = (TARGET / e["objectPath"]).read_bytes()
        if sha(copied) != e["sha256"] or len(copied) != e["byteLength"]:
            raise ValueError("copied object differs")
    for e in entries:
        if sha((ROOT / e["workspacePath"]).read_bytes()) != e["sha256"]:
            raise ValueError("source changed while archiving; preserve partial archive and investigate")
    with (TARGET / "ARCHIVE-MANIFEST.json").open("xb") as stream:
        stream.write(manifest_raw)
    receipt = dict(recordVersion="RDINP-A-OFFLINE-ARCHIVE-RECEIPT-V1",
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),status="SEALED_SCOPE_INTEGRITY_CHECKED",
        archiveId=archive_id,sourceSnapshotId=source_id,runArtifactId="sha256:" + RUN_SHA,
        manifestPath="ARCHIVE-MANIFEST.json",manifestSha256=sha(manifest_raw),gitHead=None,
        selectedPathCount=len(entries),uniqueObjectCount=len(seen),
        totalSelectedBytes=sum(e["byteLength"] for e in entries),
        uniqueObjectBytes=sum(len((objects / d).read_bytes()) for d in seen),
        oldInputsRecheckedUnchanged=True,originalProgramsExecuted=0,originalTestsExecuted=0,
        experimentsExecuted=0,remoteActions=0,originalFilesModified=0,
        protocolComplete=False,domainQualified=False,ownerArchiveAcceptance=False,
        note="External receipt is not included in its own manifest; independent verify result is separate.")
    with (TARGET / "ARCHIVE-RECEIPT.json").open("xb") as stream:
        stream.write(canonical(receipt) + b"\n")
    print(json.dumps(receipt, indent=2))

if __name__ == "__main__":
    main()
