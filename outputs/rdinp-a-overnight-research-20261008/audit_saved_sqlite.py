"""Independent saved-byte review; no original imports, endpoint, tests or writes to old files."""
import base64
import hashlib
import json
from pathlib import Path
import sqlite3
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REL = "outputs/rdinp-v05-commit-lease-tail-audit-candidate-v1/local-run-v2-20261008.json"
EXPECTED = "b9be4f01341556d78b36a8e9c220c27636becbd168e5aecb282797ebeacfeab0"
STABLE = ("protocol", "version", "messageType", "negotiationId", "intentId",
          "requestId", "operationId", "compositionProfileDigest", "phasePlanSha256",
          "sender", "recipient", "body")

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
    return json.loads(raw, object_pairs_hook=unique, parse_constant=bad)

def canonical(value):
    # This saved corpus contains ASCII keys/text and integer-only values;
    # this is a restricted independent encoding, not a general JCS library.
    def check(v):
        if isinstance(v, str):
            v.encode("ascii")
        elif type(v) is dict:
            for k, x in v.items():
                check(k)
                check(x)
        elif type(v) is list:
            for x in v:
                check(x)
        elif v is not None and type(v) not in (int, bool):
            raise ValueError("outside restricted integer corpus")
    check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def decode(value):
    raw = base64.b64decode(value, validate=True)
    if base64.b64encode(raw).decode() != value:
        raise ValueError("noncanonical base64")
    return raw

def verify_body(context, body, field, domain):
    full = {k: context[k] for k in STABLE if k != "body"}
    full["body"] = {k: v for k, v in body.items() if k != field}
    return sha(domain + canonical(full)) == body[field]

def main():
    output = HERE / "saved-sqlite-review-v1.json"
    if output.exists():
        raise ValueError("exclusive new review output required")
    raw = (ROOT / REL).read_bytes()
    if sha(raw) != EXPECTED:
        raise ValueError("historical run digest changed")
    run = parse(raw)
    issues = []
    rows = []
    witnesses = set()
    checks = 0
    def need(condition, label):
        nonlocal checks
        checks += 1
        if not condition:
            issues.append(label)
    need((run["testsRun"], run["exitCode"], run["failures"], run["errors"], run["skipped"]) == (7, 0, 0, 0, 0), "saved summary")
    need(len(run["syntheticSqliteObservations"]) == 8, "8 saved observations")
    for index, item in enumerate(run["syntheticSqliteObservations"]):
        label = str(index)
        obs_raw = decode(item["observationBase64"])
        db_raw = decode(item["databaseSnapshotBase64"])
        need(sha(obs_raw) == item["observationSha256"], label + " observation SHA")
        need(sha(db_raw) == item["databaseSnapshotSha256"], label + " SQLite SHA")
        need(db_raw.startswith(b"SQLite format 3\0"), label + " SQLite format")
        obs = parse(obs_raw)
        witnesses.add(sha(obs_raw))
        t_check = obs["finalLeaseCheckServerNs"]
        t_write = obs["stateWriteReturnedServerNs"]
        t_done = obs["durableCommitReturnedServerNs"]
        expiry = obs["leaseExpiryServerNs"]
        need(all(type(x) is int for x in (t_check, t_write, t_done, expiry)), label + " integer time")
        need(t_check < expiry and t_check <= obs["stateWriteEnteredServerNs"] <= t_write <= obs["durableCommitEnteredServerNs"] <= t_done, label + " declared event order")
        need(item["audit"]["durableCommitCompletedStrictlyBeforeExpiry"] == (t_done < expiry), label + " strict durable classification")
        need(item["audit"]["stateWriteCompletedStrictlyBeforeExpiry"] == (t_write < expiry), label + " strict state-write classification")
        db = sqlite3.connect(":memory:")
        try:
            # Deserialize only a saved database into private memory; no original DB
            # connection, no protocol methods, no SQL mutations or fixture execution.
            db.deserialize(db_raw)
            db.execute("PRAGMA query_only=ON")
            need(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), label + " saved DB integrity")
            db_rows = db.execute(
                "SELECT neg_id,status,cpu,bw,reservation_id,fencing_token,reserved_epoch,lease_until_ns,decision_body,receipt_body,decision_context,initial_decision_digest,receipt_context FROM negotiations"
            ).fetchall()
            need(len(db_rows) == 1, label + " one saved negotiation")
            row = db_rows[0]
            neg, status, cpu, bw, reservation, token, epoch, lease, decision_text, receipt_text, decision_context_text, initial_digest, receipt_context_text = row
            receipt = parse(receipt_text)
            decision = parse(decision_text)
            decision_context = parse(decision_context_text)
            receipt_context = parse(receipt_context_text)
            need(status == "CONFIRMED" and lease == expiry, label + " persisted status/expiry")
            need(receipt == item["receiptBody"] == item["replayReceiptBody"], label + " exact saved replay receipt")
            need(receipt["status"] == "RESOURCE_COMMITTED" and receipt["reservationId"] == reservation and receipt["fencingToken"] == token and receipt["acceptedResourceEpoch"] == epoch, label + " stored receipt binding")
            need(initial_digest == decision["decisionDigest"] == receipt["decisionDigest"], label + " decision digest binding")
            need(verify_body(decision_context, decision, "decisionDigest", b"RDINP-DECISION-V0.5-CANDIDATE\0"), label + " independent saved decision preimage")
            need(verify_body(receipt_context, receipt, "receiptDigest", b"RDINP-RECEIPT-V0.5-CANDIDATE\0"), label + " independent saved receipt preimage")
            events = db.execute("SELECT seq,at_ns,event,neg_id,details FROM audit ORDER BY seq").fetchall()
            projection = [dict(seq=s, atServerNs=t, event=e, negotiationId=n, details=parse(d)) for s,t,e,n,d in events]
            need(projection == item["reopenedAuditEvents"], label + " exact saved audit projection")
            need(sum(e[2] == "COMMIT_APPLIED" for e in events) == 1, label + " one effect journal event")
            meta = db.execute("SELECT physical_cpu,physical_bw,epoch,next_token FROM metadata WHERE id=1").fetchone()
            used = db.execute("SELECT COALESCE(SUM(cpu),0),COALESCE(SUM(bw),0) FROM negotiations WHERE status IN ('RESERVED','CONFIRMED')").fetchone()
            need(used == (cpu, bw) and used[0] <= meta[0] and used[1] <= meta[1], label + " saved logical resource invariant")
            snap = item["reopenedLedgerSnapshot"]
            need(snap["used"] == {"cpuMilli": used[0], "bandwidthKbps": used[1]} and snap["resourceEpoch"] == meta[2] and snap["nextFencingToken"] == meta[3], label + " saved ledger summary")
            need(snap["negotiations"] == [dict(negotiationId=neg,status=status,cpuMilli=cpu,bandwidthKbps=bw,reservationId=reservation,fencingToken=token,reservedEpoch=epoch,leaseUntilServerNs=lease)], label + " saved negotiation summary")
            phases = [x[0] for x in db.execute("SELECT phase_id FROM request_attempts ORDER BY phase_id").fetchall()]
            rows.append(dict(index=index,observationSha256=sha(obs_raw),databaseSnapshotSha256=sha(db_raw),
                checkRelativeToExpiry=t_check-expiry,writeRelativeToExpiry=t_write-expiry,durableRelativeToExpiry=t_done-expiry,
                storedStatus=status,commitEffectJournalCount=1,handledPhases=phases,
                strictDurableCounterexample=(t_done >= expiry)))
        finally:
            db.close()
    need(len(witnesses) == 5, "five distinct timing witness bytes")
    need(sum(x["strictDurableCounterexample"] for x in rows) == 4, "four strict tail counterexamples")
    need(sha((ROOT / REL).read_bytes()) == EXPECTED, "historical input unchanged")
    result = dict(recordVersion="RDINP-A-SAVED-SQLITE-REVIEW-V1",recordedAtUtc=datetime.now(timezone.utc).isoformat(),
        status="PASS_WITH_EXPLICIT_SCOPE_LIMITS" if not issues else "FAILED",issues=issues,checks=checks,
        sourceRunPath=REL,sourceRunSha256=EXPECTED,validatorSourceSha256=sha(Path(__file__).read_bytes()),
        observationCount=len(rows),distinctTimingWitnesses=len(witnesses),strictDurableCounterexamples=sum(x["strictDurableCounterexample"] for x in rows),
        results=rows,originalProgramsExecuted=0,originalTestsExecuted=0,experimentsExecuted=0,originalFilesModified=0,
        gitHead=None,protocolComplete=False,domainQualified=False,
        limits=["Private memory SQLite deserialize of saved bytes only, not original protocol execution or crash experiment.",
                "Event and timing records are controlled saved inputs, not authenticated actual clock or persistence linearization.",
                "Same unauthenticated DB consistency/digest arithmetic does not prove original signing, durable execution, or Byzantine resistance.",
                "Restricted ASCII integer preimage review is not a general JCS/signature conformance result."])
    with output.open("xb") as stream:
        stream.write(json.dumps(result, sort_keys=True, indent=2).encode() + b"\n")
    print(json.dumps({k: result[k] for k in ("status","checks","observationCount","distinctTimingWitnesses","strictDurableCounterexamples","issues")}))
    return 0 if not issues else 1

if __name__ == "__main__":
    raise SystemExit(main())
