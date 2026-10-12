#!/usr/bin/env python3
"""Cross-check v3b2 canonical wire vectors and plan digest on a local Python runtime."""
import hashlib
import json
import argparse
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
LEDGER = HERE / "rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json"
PLAN = HERE / "rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v8-20260924.json"


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=str(PLAN), help="candidate plan JSON to verify")
    args = parser.parse_args()
    ledger_bytes = LEDGER.read_bytes()
    ledger = json.loads(ledger_bytes.decode("utf-8"))
    checked = 0
    for message_type, item in ledger["messages"].items():
        vector = item["maxVector"]
        body = canonical_bytes(vector)
        if len(body) != item["maximumCanonicalUtf8Bytes"]:
            raise SystemExit("byte-length mismatch: " + message_type)
        if hashlib.sha256(body).hexdigest() != item["maximumVectorSha256"]:
            raise SystemExit("vector digest mismatch: " + message_type)
        if len(body) > ledger["maximumUdpPayloadBytes"]:
            raise SystemExit("payload cap exceeded: " + message_type)
        checked += 1

    plan_path = Path(args.plan)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    declared_plan_digest = plan.pop("planSha256")
    calculated_plan_digest = hashlib.sha256(canonical_bytes(plan)).hexdigest()
    if declared_plan_digest != calculated_plan_digest:
        raise SystemExit("plan digest mismatch")
    if plan["runtimeProfile"]["wireVectorLedgerSha256"] != hashlib.sha256(ledger_bytes).hexdigest():
        raise SystemExit("plan does not bind this wire-vector ledger")
    if plan["runtimeProfile"]["schemaSha256"] != ledger["schemaSha256"]:
        raise SystemExit("plan and ledger do not bind the same schema")
    runtime = plan["runtimeProfile"]
    expected_chunks = (runtime["maximumCertificateBytes"] + runtime["certificateChunkRawBytes"] - 1) // runtime["certificateChunkRawBytes"]
    if runtime["maximumCertificateChunks"] != expected_chunks:
        raise SystemExit("maximum certificate chunk count is inconsistent")
    if runtime["transferPhaseDeadlinesMs"].get("CERTIFICATE_GET") != 1000:
        raise SystemExit("maximum certificate GET deadline must be 1000 ms")
    expected_transfer_max = 6 * (27 + expected_chunks)
    if plan["matrix"]["trials"][0]["finalizeTransfer"]["expectedTransferDatagramsMaximum"] != expected_transfer_max:
        raise SystemExit("per-trial maximum transfer datagram count is inconsistent")
    pcap = plan["expectedAggregate"]["pcapRecordsAtExternalPortCapture"]
    if pcap["minimumAggregateRecords"] > pcap["maximumAggregateRecords"]:
        raise SystemExit("aggregate capture bounds are inverted")
    trials = plan["matrix"]["trials"]
    aggregate = plan["expectedAggregate"]
    probe_client_sends = sum(row["probe"]["expectedClientSends"] for row in trials)
    probe_request_drops = sum(len(row["probe"]["requestDropAttempts"]) for row in trials)
    probe_server_responses = sum(row["probe"]["expectedServerResponses"] for row in trials)
    probe_response_drops = sum(len(row["probe"]["responseDropAttempts"]) for row in trials)
    probe_client_responses = sum(row["probe"]["expectedClientResponses"] for row in trials)
    if aggregate["probeRequestDatagramsIngress"] != probe_client_sends:
        raise SystemExit("probe request ingress differs from preregistered client sends")
    if aggregate["probeRequestDatagramsDropped"] != probe_request_drops:
        raise SystemExit("probe request drops differ from preregistered loss vectors")
    if aggregate["probeRequestDatagramsForwarded"] != probe_client_sends - probe_request_drops:
        raise SystemExit("probe request forwarded count is inconsistent")
    if aggregate["probeResponseDatagramsIngress"] != probe_server_responses:
        raise SystemExit("probe response ingress differs from preregistered server sends")
    if aggregate["probeResponseDatagramsDropped"] != probe_response_drops:
        raise SystemExit("probe response drops differ from preregistered loss vectors")
    if aggregate["probeResponseDatagramsForwarded"] != probe_client_responses:
        raise SystemExit("probe response forwarded count differs from client receives")

    print(json.dumps({
        "python": sys.version.split()[0],
        "plan": plan_path.name,
        "vectorsChecked": checked,
        "largestPayloadBytes": ledger["maximumCanonicalUtf8Bytes"],
        "wireLedgerSha256": hashlib.sha256(ledger_bytes).hexdigest(),
        "schemaSha256": ledger["schemaSha256"],
        "planSha256": calculated_plan_digest,
        "planBindsWireLedger": True,
        "valid": True,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
