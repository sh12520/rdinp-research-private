"""Closed local archive and offline replay; never execute archive-supplied SQL."""

import base64
import argparse
import binascii
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import sys

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from bidirectional_exchange_loss_binding import _decode
from complete_negotiation_evidence_v1 import audit_complete_negotiation_evidence_bytes
from jcs_integer_profile import canonicalize
from resource_ledger import ResourceLedger


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "local-evidence-bundle-v1.schema.json"
SCHEMA = _decode(SCHEMA_PATH.read_bytes())
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA)
MAX_BUNDLE_BYTES = 16 * 1024 * 1024
PIN_FILES = (
    "local_evidence_bundle_v1.py", "local-evidence-bundle-v1.schema.json",
    "complete_negotiation_evidence_v1.py", "known_terminal_ledger_binding.py",
    "known_terminal_ledger_binding_v2.py", "known_terminal_ledger_binding_v3.py",
    "resource_ledger.py", "bidirectional_exchange_loss_binding.py",
    "request_loss_egress_binding.py", "loss_stream_scope.py", "negotiation_message.py",
    "negotiation_trace_transcript.py", "negotiation_terminal_trace.py",
    "negotiation_phase_plan.py", "roundtrip_reliability.py", "jcs_integer_profile.py",
    "negotiation-message.schema.json", "negotiation-phase-plan.schema.json",
    "negotiation-terminal-trace.schema.json", "roundtrip-reliability-profile.schema.json",
)
COLUMNS = {
    "metadata": "id physical_cpu physical_bw admission_cpu admission_bw epoch next_token lease_ms profile_digest plan_sha responder_id boot_id".split(),
    "negotiations": "neg_id intent_id initiator_id intent_fingerprint status cpu bw reservation_id fencing_token reserved_epoch lease_until_ns decision_body commit_fingerprint receipt_body decision_context initial_decision_digest receipt_context".split(),
    "request_attempts": "neg_id initiator_id phase_id message_attempt signed_object_sha256 message_id nonce".split(),
    "audit": "seq at_ns event neg_id details".split(),
}
ORDER = {"metadata": "id", "negotiations": "neg_id",
         "request_attempts": "neg_id,phase_id,message_attempt", "audit": "seq"}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _pins():
    return {name: _sha((ROOT / name).read_bytes()) for name in PIN_FILES}


def _bundle_digest(bundle):
    return _sha(canonicalize({key: value for key, value in bundle.items()
                              if key != "bundleJcsSha256"}))


def _capture(ledger):
    """All four audit-relevant tables from one committed read version."""
    if not isinstance(ledger, ResourceLedger) or ledger.db.in_transaction:
        raise ValueError("export requires a committed ResourceLedger")
    main = next((row for row in ledger.db.execute("PRAGMA database_list")
                 if row[1] == "main"), None)
    if main is None or not main[2]:
        raise ValueError("export requires a file-backed ledger")
    now = ledger._checked_clock_ns()
    connection = sqlite3.connect(Path(main[2]).resolve().as_uri() + "?mode=ro",
                                 uri=True, isolation_level=None, timeout=10)
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        snapshot = {}
        for table, columns in COLUMNS.items():
            observed = [row[1] for row in connection.execute("PRAGMA table_info(" + table + ")")]
            if observed != columns:
                raise ValueError("unsupported source ledger columns: " + table)
            snapshot[table] = [list(row) for row in connection.execute(
                "SELECT " + ",".join(columns) + " FROM " + table + " ORDER BY " + ORDER[table])]
        meta = snapshot["metadata"]
        if len(meta) != 1 or tuple(meta[0][7:11]) != (
                ledger.lease_duration_ms, ledger.profile_digest,
                ledger.plan_sha256, ledger.responder_id):
            raise ValueError("source snapshot configuration differs")
        return now, snapshot
    finally:
        connection.close()


def _inputs(bundle):
    wires = {}
    for digest, encoded in bundle["wires"].items():
        raw = base64.b64decode(encoded, validate=True)
        if base64.b64encode(raw).decode("ascii") != encoded or _sha(raw) != digest:
            raise ValueError("wire content does not match canonical base64/hash")
        wires[digest] = raw
    refs = {bundle["planWireSha256"], bundle["traceWireSha256"]}
    pairs, histories, drops, arrivals, response_drops = [], [], [], [], []
    for phase in bundle["phases"]:
        refs.update((phase["selectedRequestWireSha256"], phase["selectedResponseWireSha256"]))
        pairs.append((wires[phase["selectedRequestWireSha256"]],
                      wires[phase["selectedResponseWireSha256"]]))
        requests, request_drops, mapped, reply_drops = [], [], [], []
        for send in phase["requestSends"]:
            refs.add(send["wireSha256"])
            requests.append(wires[send["wireSha256"]])
            request_drops.append(send["dropped"])
        for arrival in phase["arrivals"]:
            refs.update((arrival["requestWireSha256"], arrival["responseWireSha256"]))
            mapped.append((wires[arrival["requestWireSha256"]],
                           [wires[arrival["responseWireSha256"]]]))
            reply_drops.append(arrival["responseDropped"])
        histories.append(requests)
        drops.append(request_drops)
        arrivals.append(mapped)
        response_drops.append(reply_drops)
    if refs != set(wires):
        raise ValueError("wire table must contain exactly all referenced inputs")
    return (wires[bundle["planWireSha256"]], wires[bundle["traceWireSha256"]],
            pairs, histories, drops, arrivals, response_drops)


def _replay_content(bundle):
    inputs = _inputs(bundle)
    meta = bundle["ledgerSnapshot"]["metadata"][0]
    # Constructor is trusted local code on an empty temporary file, never the
    # source DB. Overwrite its seed rows with allowlisted parameterized inserts.
    with tempfile.TemporaryDirectory(prefix="rdinp-evidence-replay-") as temporary:
        ledger = ResourceLedger(Path(temporary) / "ledger.sqlite", meta[1], meta[2],
                                meta[8], inputs[0], meta[10],
                                clock=lambda: bundle["auditNowServerNs"], boot_id=meta[11])
        try:
            with ledger._transaction():
                for table, columns in COLUMNS.items():
                    ledger.db.execute("DELETE FROM " + table)
                    ledger.db.executemany(
                        "INSERT INTO " + table + " (" + ",".join(columns) + ") VALUES (" +
                        ",".join("?" for _ in columns) + ")", bundle["ledgerSnapshot"][table])
            return audit_complete_negotiation_evidence_bytes(*inputs, ledger)
        finally:
            ledger.close()


def export_local_evidence_bundle_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories, ledger):
    """Return canonical bundle bytes; fail without changing the source DB."""
    now, snapshot = _capture(ledger)
    wires = {}

    def add(raw):
        digest = _sha(raw)
        wires[digest] = base64.b64encode(raw).decode("ascii")
        return digest

    if any(not isinstance(items, (list, tuple)) or len(items) != len(pairs)
           for items in (request_histories, request_drop_histories,
                         arrival_histories, response_drop_histories)):
        raise ValueError("one complete history is required per phase")
    phases = []
    for pair, requests, drops, arrivals, response_drops in zip(
            pairs, request_histories, request_drop_histories,
            arrival_histories, response_drop_histories):
        if len(requests) != len(drops) or len(arrivals) != len(response_drops):
            raise ValueError("history observation lengths differ")
        if any(len(entry) != 2 or len(entry[1]) != 1 for entry in arrivals):
            raise ValueError("exactly one response per arrival is required")
        phases.append({"selectedRequestWireSha256": add(pair[0]),
                       "selectedResponseWireSha256": add(pair[1]),
                       "requestSends": [{"wireSha256": add(raw), "dropped": dropped}
                                        for raw, dropped in zip(requests, drops)],
                       "arrivals": [{"requestWireSha256": add(entry[0]),
                                     "responseWireSha256": add(entry[1][0]),
                                     "responseDropped": dropped}
                                    for entry, dropped in zip(arrivals, response_drops)]})
    bundle = {"contract": "RDINP-LOCAL-EVIDENCE-BUNDLE-V1-CANDIDATE",
              "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED", "auditorPins": _pins(),
              "auditNowServerNs": now, "planWireSha256": add(plan_raw),
              "traceWireSha256": add(trace_raw), "phases": phases, "wires": wires,
              "ledgerSnapshot": snapshot, "expectedManifestJcsSha256": "0" * 64,
              "bundleJcsSha256": "0" * 64}
    VALIDATOR.validate(bundle)
    canonicalize(bundle)  # Reject floats, booleans-as-integers and unsafe values.
    audited = _replay_content(bundle)
    if not audited["valid"]:
        raise ValueError("captured evidence rejected: " + "; ".join(audited["errors"]))
    bundle["expectedManifestJcsSha256"] = audited["manifestJcsSha256"]
    bundle["bundleJcsSha256"] = _bundle_digest(bundle)
    raw = canonicalize(bundle)
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("bundle exceeds local archive size limit")
    return raw


def replay_local_evidence_bundle_bytes(raw, expected_bundle_sha256=None):
    """Recompute without any source object; optional external digest pin is not authentication."""
    result = {"valid": False, "errors": [], "bundleDigestVerified": False,
              "externalBundleDigestMatched": False, "offlineReplayVerified": False,
              "archiveSourceAuthenticated": False, "hostEvidenceQualified": False,
              "fullProtocolQualified": False}
    try:
        if type(raw) is not bytes or len(raw) > MAX_BUNDLE_BYTES:
            raise ValueError("expected bounded bundle bytes")
        bundle = _decode(raw)
        VALIDATOR.validate(bundle)
        if canonicalize(bundle) != raw:
            raise ValueError("bundle must use canonical integer-profile JCS bytes")
        if _bundle_digest(bundle) != bundle["bundleJcsSha256"]:
            raise ValueError("bundle JCS digest mismatch")
        result["bundleDigestVerified"] = True
        if expected_bundle_sha256 is not None:
            if expected_bundle_sha256 != bundle["bundleJcsSha256"]:
                raise ValueError("external bundle digest mismatch")
            result["externalBundleDigestMatched"] = True
        if bundle["auditorPins"] != _pins():
            raise ValueError("local auditor/code/schema pins differ from archive")
        audited = _replay_content(bundle)
        result["jointAudit"] = audited
        if not audited["valid"]:
            raise ValueError("offline evidence rejected: " + "; ".join(audited["errors"]))
        if audited["manifestJcsSha256"] != bundle["expectedManifestJcsSha256"]:
            raise ValueError("recomputed manifest digest differs")
        result.update({"valid": True, "offlineReplayVerified": True,
                       "bundleJcsSha256": bundle["bundleJcsSha256"]})
    except (ValueError, TypeError, KeyError, IndexError, AttributeError,
            OSError, sqlite3.Error, binascii.Error, json.JSONDecodeError) as exc:
        result["errors"].append(str(exc))
    except ValidationError as exc:
        result["errors"].append("bundle Schema rejected: " + exc.message)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, help="local archive path, or - for stdin")
    parser.add_argument("--expected-jcs-sha256", help="optional external bundle content digest")
    args = parser.parse_args()
    try:
        if args.bundle == "-":
            raw = sys.stdin.buffer.read(MAX_BUNDLE_BYTES + 1)
        else:
            with Path(args.bundle).open("rb") as source:
                raw = source.read(MAX_BUNDLE_BYTES + 1)
        result = replay_local_evidence_bundle_bytes(raw, args.expected_jcs_sha256)
    except OSError as exc:
        result = {"valid": False, "errors": [str(exc)], "offlineReplayVerified": False,
                  "archiveSourceAuthenticated": False, "hostEvidenceQualified": False,
                  "fullProtocolQualified": False}
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
