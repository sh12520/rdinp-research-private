#!/usr/bin/env python3
"""Validate one candidate endpoint operation-timing JSONL ledger.

This checks canonical row bytes, the local hash chain, closed event shapes, and
internal timestamp order. It does not prove where the instrumentation sampled
timestamps, join endpoints, infer loss, or qualify a host.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json"
ZERO_HASH = "0" * 64
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class DuplicateKeyError(ValueError):
    pass


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError("duplicate JSON key: " + key)
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("non-finite JSON constant: " + value)


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_event_ledger_bytes(raw):
    errors = []
    format_errors = []
    schema_errors = []
    chain_errors = []
    timestamp_errors = []
    identity_errors = []

    def add(category, message):
        category.append(message)
        errors.append(message)

    def parse_time(value, label):
        prior_count = len(errors)
        parsed = _parse_ns(value, label, errors)
        if len(errors) > prior_count:
            timestamp_errors.extend(errors[prior_count:])
        return parsed

    rows = []
    if raw.startswith(b"\xef\xbb\xbf"):
        add(format_errors, "UTF-8 BOM is forbidden")
    if b"\r" in raw:
        add(format_errors, "CR/CRLF line endings are forbidden; use LF")
    if not raw:
        add(format_errors, "ledger is empty")
    elif not raw.endswith(b"\n"):
        add(format_errors, "ledger must end with one LF")

    try:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
    except Exception as exc:
        message = "candidate schema could not be loaded: %s" % exc
        return _result(False, [message], rows, None, False, False, False, False, False)

    body = raw[:-1] if raw.endswith(b"\n") else raw
    lines = body.split(b"\n") if body else []
    if any(line == b"" for line in lines):
        add(format_errors, "empty JSONL row is forbidden")

    previous_hash = ZERO_HASH
    previous_event_mono = None
    stream_identity = None
    for index, line in enumerate(lines):
        try:
            text = line.decode("utf-8", errors="strict")
            row = json.loads(text, object_pairs_hook=_no_duplicate_keys,
                             parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError) as exc:
            add(format_errors, "row %d JSON/UTF-8 parse failed: %s" % (index, exc))
            continue
        if not isinstance(row, dict):
            add(format_errors, "row %d is not a JSON object" % index)
            continue
        if canonical_bytes(row) != line:
            add(format_errors, "row %d is not RDINP-CJSON-1 canonical bytes" % index)
        for schema_error in validator.iter_errors(row):
            add(schema_errors, "row %d schema: %s" % (index, schema_error.message))

        if row.get("recordIndex") != index:
            add(chain_errors, "row %d recordIndex is not contiguous" % index)
        if row.get("previousRecordSha256") != previous_hash:
            add(chain_errors, "row %d previousRecordSha256 mismatch" % index)
        claimed_hash = row.get("recordSha256")
        if not isinstance(claimed_hash, str) or not SHA256_RE.match(claimed_hash):
            add(chain_errors, "row %d has invalid recordSha256" % index)
            claimed_hash = None
        else:
            preimage = dict(row)
            preimage.pop("recordSha256", None)
            actual_hash = sha256_bytes(canonical_bytes(preimage))
            if claimed_hash != actual_hash:
                add(chain_errors, "row %d recordSha256 mismatch" % index)

        identity = (row.get("studyRunId"), row.get("attemptOrdinal"),
                    row.get("endpointRole"), row.get("localClockDomainId"))
        if stream_identity is None:
            stream_identity = identity
        elif identity != stream_identity:
            add(identity_errors, "row %d changes run/attempt/endpoint/clock-domain stream identity" % index)

        event_mono = parse_time(row.get("eventMonoNs"), "row %d eventMonoNs" % index)
        if event_mono is not None:
            if previous_event_mono is not None and event_mono < previous_event_mono:
                add(timestamp_errors, "row %d eventMonoNs decreases within this endpoint ledger" % index)
            previous_event_mono = event_mono

        event_type = row.get("eventType")
        if event_type == "DATAGRAM_SEND_SUCCEEDED":
            call_start = parse_time(row.get("sendtoCallStartMonoNs"), "row %d sendtoCallStartMonoNs" % index)
            send_return = parse_time(row.get("sendtoReturnMonoNs"), "row %d sendtoReturnMonoNs" % index)
            if call_start is not None and send_return is not None and call_start > send_return:
                add(timestamp_errors, "row %d sendto call start follows successful return" % index)
            if event_mono is not None and send_return is not None and event_mono != send_return:
                add(timestamp_errors, "row %d eventMonoNs must equal the captured sendtoReturnMonoNs" % index)
            if row.get("sendErrorCode") is not None:
                add(schema_errors, "row %d successful send carries a sendErrorCode" % index)
        elif event_type == "DATAGRAM_SEND_FAILED":
            call_start = parse_time(row.get("sendtoCallStartMonoNs"), "row %d sendtoCallStartMonoNs" % index)
            if call_start is not None and event_mono is not None and call_start > event_mono:
                add(timestamp_errors, "row %d failed send event precedes its call start" % index)
            if row.get("sendtoReturnMonoNs") is not None:
                add(schema_errors, "row %d failed send must not fabricate sendtoReturnMonoNs" % index)
        elif event_type == "DATAGRAM_RECEIVE_PROCESSED":
            received = parse_time(row.get("recvfromReturnMonoNs"), "row %d recvfromReturnMonoNs" % index)
            decision = parse_time(row.get("semanticDecisionMonoNs"), "row %d semanticDecisionMonoNs" % index)
            if received is not None and decision is not None and decision < received:
                add(timestamp_errors, "row %d semantic decision precedes recvfrom return" % index)
            if decision is not None and event_mono is not None and event_mono < decision:
                add(timestamp_errors, "row %d eventMonoNs precedes semantic decision" % index)
        elif event_type == "RTO_EXPIRED":
            deadline = parse_time(row.get("timeoutDeadlineMonoNs"), "row %d timeoutDeadlineMonoNs" % index)
            callback = parse_time(row.get("timeoutCallbackMonoNs"), "row %d timeoutCallbackMonoNs" % index)
            if deadline is not None and callback is not None and callback < deadline:
                add(timestamp_errors, "row %d timeout callback precedes its registered RTO deadline" % index)
            if callback is not None and event_mono is not None and event_mono != callback:
                add(timestamp_errors, "row %d eventMonoNs must equal the captured timeoutCallbackMonoNs" % index)
        elif event_type == "OPERATION_TERMINAL":
            if event_mono is None:
                add(timestamp_errors, "row %d terminal event has no valid local timestamp" % index)

        rows.append({"recordIndex": index, "recordSha256": claimed_hash,
                     "eventType": event_type, "eventMonoNs": row.get("eventMonoNs")})
        previous_hash = claimed_hash if claimed_hash is not None else ""

    parsed_row_count = len(rows)
    return _result(not errors, errors, rows, previous_hash,
                   not chain_errors and parsed_row_count == len(lines),
                   not format_errors,
                   not schema_errors and parsed_row_count == len(lines),
                   not timestamp_errors and parsed_row_count == len(lines),
                   not identity_errors and parsed_row_count == len(lines))


def _parse_ns(value, label, errors):
    if not isinstance(value, str) or not re.match(r"^(0|[1-9][0-9]{0,19})$", value):
        errors.append(label + " is not canonical decimal nanoseconds")
        return None
    return int(value)


def _result(valid, errors, rows, chain_head=None, chain_verified=False,
            canonical_bytes_verified=False, schema_validated=False,
            timestamps_consistent=False, identity_consistent=False):
    event_names = sorted(set(row.get("eventType") for row in rows
                             if isinstance(row.get("eventType"), str)))
    return {
        "valid": bool(valid),
        "errors": list(errors),
        "recordCount": len(rows),
        "eventIds": ["%s:%s" % (row["recordIndex"], row["recordSha256"])
                     for row in rows if row.get("recordSha256")],
        "eventTypeCounts": dict((name, sum(1 for row in rows if row.get("eventType") == name))
                                for name in event_names),
        "eventChainHead": chain_head,
        "ledgerHashChainVerified": bool(chain_verified),
        "canonicalBytesVerified": bool(canonical_bytes_verified),
        "eventSchemaValidated": bool(schema_validated),
        "timestampOrderInternallyConsistent": bool(timestamps_consistent),
        "streamIdentityConsistent": bool(identity_consistent),
        "timestampSamplingPlacementVerified": False,
        "crossEndpointJoinVerified": False,
        "pcapRelayJoinVerified": False,
        "hostEvidenceQualified": False,
        "scope": "ONE_LEDGER_SYNTAX_CHAIN_AND_LOCAL_ORDER_ONLY; no source-code sampling proof, endpoint join, network-loss inference, or host qualification",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True, help="One endpoint JSONL ledger file")
    parser.add_argument("--expected-sha256", help="Optional independently recorded ledger SHA-256")
    args = parser.parse_args()
    path = Path(args.ledger)
    raw = path.read_bytes()
    result = verify_event_ledger_bytes(raw)
    ledger_sha = sha256_bytes(raw)
    result["ledgerPath"] = str(path)
    result["ledgerSha256"] = ledger_sha
    if args.expected_sha256 is not None and args.expected_sha256 != ledger_sha:
        result["valid"] = False
        result["ledgerHashChainVerified"] = False
        result["errors"].append("ledger SHA-256 differs from externally supplied expected digest")
    result["verifierSha256"] = sha256_file(Path(__file__).resolve())
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
