"""Owner acceptance: saved bytes only; no candidate imports, tests or endpoints.

Reads frozen source/results/archives. SQLite copies are private query-only memory.
Writes only a new audit result next to this script, using exclusive creation.
"""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import traceback
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "rdinp-a1-candidate-20261008"
RUN = BASE / "runs/20261008T094027Z-be8db6aa"
SOURCE = "sha256:4183c7e7239be7099adb929593b02bc10d4358f184678582e871a43b046e1ca0"
RUN_ID = "sha256:d7f81937930e854783a6248f514af35c9c89e2759db8377c3c5bca1d4fa35022"
ARCHIVE = "sha256:9f1cbb5c4f6b93a68ae4a9c4fd8e606687f7c65ccf51f492b6a46f81ee610b71"
REV = "RDINP-A1-CANDIDATE-1"
counts = Counter()
failures = []
details = {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canon(value):
    # Exact integer/scalar profile, not an import of the implementation/reviewer.
    if value is None:
        return b"null"
    if type(value) is bool:
        return b"true" if value else b"false"
    if type(value) is int:
        if abs(value) > 9007199254740991:
            raise ValueError("unsafe integer")
        return str(value).encode("ascii")
    if type(value) is str:
        if any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise ValueError("surrogate")
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if type(value) is list:
        return b"[" + b",".join(map(canon, value)) + b"]"
    if type(value) is dict:
        return b"{" + b",".join(canon(k) + b":" + canon(value[k]) for k in sorted(value, key=lambda s: s.encode("utf-16-be"))) + b"}"
    raise ValueError("non-integer-profile JSON")


def read_json(path):
    return json.loads(path.read_bytes())


def check(name, condition, location):
    counts[name] += 1
    if not condition:
        failures.append({"check": name, "location": str(location)})


def pin(root, item, object_root=None):
    path = Path(item["path"])
    check("safe_relative_path", not path.is_absolute() and ".." not in path.parts, item["path"])
    content = (object_root / item["sha256"] if object_root else root / path).read_bytes()
    check("content_hash_length", sha(content) == item["sha256"] and len(content) == item["bytes"], item["path"])


def url64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def decode64(value):
    data = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    if url64(data) != value:
        raise ValueError("noncanonical b64url")
    return data


def verify_message(raw, pins, config):
    m = json.loads(raw)
    sig = m["signature"]
    p = pins[sig["kid"]]
    protected, detached, signature = sig["value"].split(".")
    header = json.loads(decode64(protected))
    expected = {"alg": "ES256", "crit": ["rdinp_canon", "rdinp_nonce", "rdinp_scope"], "kid": sig["kid"], "rdinp_canon": "JCS-INTEGER-SCALAR-UNICODE", "rdinp_nonce": m["nonce"], "rdinp_scope": REV, "typ": "application/rdinp+jws"}
    check("protected_header", detached == "" and header == expected and decode64(protected) == canon(header), m["messageId"])
    check("signed_context", m["revision"] == REV and m["timingContractDigest"] == config and m["sender"] == p["principal"] and p["role"] == ("initiator" if m["kind"] in ("INTENT", "COMMIT") else "responder"), m["messageId"])
    s = decode64(signature)
    if len(s) != 64:
        raise ValueError("signature width")
    key = serialization.load_pem_public_key(p["publicKeyPem"].encode("ascii"))
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("not P256")
    unsigned = {k: v for k, v in m.items() if k != "signature"}
    key.verify(encode_dss_signature(int.from_bytes(s[:32], "big"), int.from_bytes(s[32:], "big")), (protected + "." + url64(canon(unsigned))).encode("ascii"), ec.ECDSA(hashes.SHA256()))
    counts["independent_ES256_verified"] += 1
    return m


def execute():
    identity = read_json(RUN / "identity.json")
    receipt = read_json(RUN / "run-receipt.json")
    manifest = read_json(RUN / "run-manifest.json")
    check("source_identity", "sha256:" + sha(canon(identity["source"])) == identity["sourceSnapshotId"] == receipt["sourceSnapshotId"] == manifest["sourceSnapshotId"] == SOURCE, "identity.json")
    check("run_identity", "sha256:" + sha((RUN / "run-manifest.json").read_bytes()) == receipt["runArtifactId"] == RUN_ID, "run-manifest.json")
    check("HEAD_null", identity["gitHead"] is None, "identity.json")
    declared = read_json(RUN / "source/SOURCE-FILES.json")["files"]
    check("source_closure", set(declared) == {p["path"] for p in identity["source"]} and len(declared) == 25, "SOURCE-FILES.json")
    for item in identity["source"]:
        pin(RUN / "source", item)
        pin(BASE, item)
    for item in manifest["artifacts"]:
        pin(RUN, item)
    exe = read_json(RUN / "execution.json")
    for stream in ("stdout", "stderr"):
        check("captured_stream", sha(base64.b64decode(exe[stream + "Base64"], validate=True)) == exe[stream + "Sha256"], stream)
    stderr = base64.b64decode(exe["stderrBase64"]).decode()
    check("saved_39_exit_zero", exe["exitCode"] == manifest["exitCode"] == receipt["exitCode"] == 0 and "Ran 39 tests in 21.021s" in stderr and re.search(r"\nOK\s*$", stderr) is not None, "execution.json")
    review = read_json(BASE / "reviews/final-review-v1.json")
    check("review_binding", review["sourceSnapshotId"] == SOURCE and review["runArtifactId"] == RUN_ID and review["reviewerSha256"] == sha((RUN / "source/review_saved_run.py").read_bytes()) and review["totalChecks"] == sum(review["checks"].values()), "final-review-v1.json")
    details["originalReviewChecks"] = review["totalChecks"]
    for directory, id_field, expected in ((BASE / "candidate-archive-v1", "archiveId", ARCHIVE), (BASE / "delivery-v1", "deliveryId", None)):
        m = read_json(directory / "MANIFEST.json")
        r = read_json(directory / "RECEIPT.json")
        calculated = "sha256:" + sha((directory / "MANIFEST.json").read_bytes())
        check("archive_envelope_identity", calculated == r[id_field] and (expected is None or calculated == expected) and m["sourceSnapshotId"] == SOURCE and m["runArtifactId"] == RUN_ID, directory)
        for item in m["entries"]:
            pin(BASE, item, directory / "objects/sha256")
        details[id_field] = calculated
        details[id_field + "Paths"] = len(m["entries"])
        if id_field == "archiveId":
            archived = {p["path"] for p in m["entries"]}
            for p in list((BASE / "runs").rglob("*")) + list((BASE / "reviews").rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    check("all_saved_runs_reviews_archived", p.relative_to(BASE).as_posix() in archived, p)
            for historical in m["historicalPins"]:
                check("historical_v30_unchanged", sha(Path(historical["path"]).read_bytes()) == historical["sha256"], historical["path"])
        else:
            check("delivery_leaf_binding", m["archiveId"] == ARCHIVE and m["A7OwnerAcceptance"] == "PENDING" and not m["releaseApproved"] and not m["BQualified"], directory)
            for item in m["entries"]:
                pin(BASE, item)
    history = []
    for directory in sorted((BASE / "runs").iterdir()):
        if not directory.is_dir():
            continue
        r = read_json(directory / "run-receipt.json")
        x = read_json(directory / "execution.json")
        check("historical_run_identity", r["runArtifactId"] == "sha256:" + sha((directory / "run-manifest.json").read_bytes()), directory)
        history.append({"run": directory.name, "exitCode": x["exitCode"], "sourceSnapshotId": r["sourceSnapshotId"]})
    check("failure_retained", any(h["exitCode"] == 1 for h in history) and read_json(BASE / "reviews/saved-review-v1.json")["result"] == "FAIL", "history")
    details["runHistory"] = history
    static = read_json(BASE / "phase1-static-audit-v3.json")
    details["actualStaticCheckCount"] = len(static["checks"])
    for name, digest in static["pins"].items():
        check("static_subset_matches_final", sha((RUN / "source" / name).read_bytes()) == digest, name)
    details["staticSubsetSnapshotId"] = static["sourceSnapshotId"]
    for input_path in sorted((RUN / "cases").rglob("inputs.json")):
        root = input_path.parent
        fixture = read_json(input_path)
        pins = {p["kid"]: p for p in fixture.get("trust", fixture.get("pins"))}
        config = sha((REV + ":TIMING\0").encode() + canon(fixture["timing"]))
        raw_by_hash = {}
        rows = []
        for log in sorted(root.glob("*.events.jsonl")):
            events = [json.loads(line) for line in log.read_bytes().splitlines()]
            for e in events:
                rows.append(e)
                if "rawBase64" in e:
                    raw = decode64(e["rawBase64"])
                    check("raw_log_hash", sha(raw) == e["rawSha256"], log)
                    raw_by_hash[sha(raw)] = raw
        admitted = {e["rawSha256"] for e in rows if e["event"] in ("AUTHORIZED", "SEND_ACTUAL", "RESPONSE_EGRESS", "TEST_RESPONSE_SUPPRESSED")}
        messages = {h: verify_message(raw_by_hash[h], pins, config) for h in admitted}
        for m in messages.values():
            if m["kind"] in ("INTENT", "COMMIT"):
                continue
            request = messages[m["requestRawSha256"]]
            check("response_correlation", m["requestJcsSha256"] == sha(canon(request)) and m["recipient"] == request["sender"] and all(m[k] == request[k] for k in ("negotiationId", "intentId", "phase", "attempt")), input_path)
        for p in sorted(root.glob("*.sqlite")):
            db = sqlite3.connect(":memory:")
            try:
                db.deserialize(p.read_bytes())
                db.execute("PRAGMA query_only=ON")
                check("offline_sqlite_integrity", db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", p)
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "metadata" in tables:
                    capacity = db.execute("SELECT capacity FROM metadata").fetchone()[0]
                    usage = sum(r[0] for r in db.execute("SELECT units FROM negotiations WHERE state IN ('RESERVED','CONFIRMED')"))
                    check("saved_final_no_oversubscription", 0 <= usage <= capacity, p)
                    duplicate = list(db.execute("SELECT neg FROM effects WHERE event='COMMIT' GROUP BY neg HAVING COUNT(*)>1"))
                    check("saved_no_duplicate_commit", not duplicate, p)
                if "client" in tables:
                    for state, in db.execute("SELECT state FROM client"):
                        state = json.loads(state)
                        for phase, winner in state.get("winners", {}).items():
                            paired = [e for e in rows if e["event"] == "PHASE_WINNER_LATCH" and e.get("negotiationId") == state["negotiationId"] and e.get("phase") == phase and e.get("rawSha256") == winner["responseRawSha256"]]
                            check("saved_winner_has_latch_observation", bool(paired), p)
            finally:
                db.close()
    details["protocolProgramsExecuted"] = False
    details["candidateWritten"] = False


if __name__ == "__main__":
    try:
        execute()
    except Exception:
        failures.append({"unexpectedError": traceback.format_exc()})
    result = {"result": "PASS_SAVED_BASELINE_COHERENCE_ONLY" if not failures else "FAIL", "sourceSnapshotId": SOURCE, "runArtifactId": RUN_ID, "archiveId": ARCHIVE, "checks": dict(counts), "failures": failures, "details": details, "auditorSha256": sha(Path(__file__).read_bytes()), "OwnerAcceptance": "PENDING", "releaseApproved": False, "BQualified": False, "scope": "OFFLINE_BYTES_SIGNATURES_SQL_ONLY_NOT_PROTOCOL_SAFETY_PROOF"}
    with (HERE / "OFFLINE-BASELINE-AUDIT.json").open("xb") as output:
        output.write(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(1 if failures else 0)
