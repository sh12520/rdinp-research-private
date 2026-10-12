#!/usr/bin/env python3
"""Pair exact client/server request-response records for one operation.

This is an identity/content join only. It never subtracts clocks from
different hosts and never labels an unmatched send as network loss.
"""
from __future__ import print_function

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
INVENTORY_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
SHARED_IDENTITY_FIELDS = (
    "studyRunId", "attemptOrdinal", "independentBlockId", "runtimeStratumId",
    "operationClassId", "initiator", "logicalOperationId",
)


def _event_id(row):
    return "%s:%s" % (row["recordIndex"], row["recordSha256"])


def _parse_selected(raw, expected_role, operation_id):
    checked = ledger_verifier.verify_event_ledger_bytes(raw)
    if not checked["valid"]:
        return None, ["%s ledger validation failed: %s" % (expected_role, "; ".join(checked["errors"]))]
    rows = [json.loads(line.decode("utf-8")) for line in raw[:-1].split(b"\n")]
    selected = [row for row in rows if row.get("logicalOperationId") == operation_id]
    if not selected:
        return None, ["%s ledger has no rows for requested logical operation" % expected_role]
    if any(row.get("endpointRole") != expected_role for row in selected):
        return None, ["%s ledger contains a row with the wrong endpointRole" % expected_role]
    identity = {field: selected[0].get(field) for field in SHARED_IDENTITY_FIELDS}
    if any(any(row.get(field) != identity[field] for field in SHARED_IDENTITY_FIELDS)
           for row in selected[1:]):
        return None, ["%s operation rows change shared identity" % expected_role]
    return {"identity": identity, "rows": selected,
            "clockDomainId": selected[0].get("localClockDomainId")}, []


def _bucket(rows, key_fn):
    result = defaultdict(list)
    for row in rows:
        result[key_fn(row)].append(row)
    return result


def _pair_buckets(left, right, pair_name, key_fn):
    left_buckets = _bucket(left, key_fn)
    right_buckets = _bucket(right, key_fn)
    pairs = []
    unmatched = []
    conflicts = []
    for key in sorted(set(left_buckets) | set(right_buckets), key=lambda item: repr(item)):
        left_group = left_buckets.get(key, [])
        right_group = right_buckets.get(key, [])
        if len(left_group) > 1 or len(right_group) > 1:
            conflicts.append({"kind": "AMBIGUOUS_DUPLICATE_IDENTITY", "pairType": pair_name,
                              "identityKey": key,
                              "leftEventIds": [_event_id(row) for row in left_group],
                              "rightEventIds": [_event_id(row) for row in right_group]})
        elif not left_group or not right_group:
            unmatched.append({"kind": "NO_COUNTERPART_RECORD_CAUSE_UNKNOWN", "pairType": pair_name,
                              "identityKey": key,
                              "leftEventIds": [_event_id(row) for row in left_group],
                              "rightEventIds": [_event_id(row) for row in right_group]})
        else:
            if pair_name == "REQUEST_SEND_TO_PEER_RECEIVE":
                initiator_row, peer_row = left_group[0], right_group[0]
            else:
                peer_row, initiator_row = left_group[0], right_group[0]
            pairs.append({"pairType": pair_name, "identityKey": key,
                           "initiatorEventRecordId": _event_id(initiator_row),
                           "peerEventRecordId": _event_id(peer_row)})
    return pairs, unmatched, conflicts


def join_endpoint_ledgers(client_raw, server_raw, logical_operation_id,
                          inventory, operation_class_id=None):
    client, client_errors = _parse_selected(client_raw, "CLIENT", logical_operation_id)
    server, server_errors = _parse_selected(server_raw, "SERVER", logical_operation_id)
    errors = client_errors + server_errors
    if errors:
        return _result(False, False, errors, [], [], [], None)

    if client["identity"] != server["identity"]:
        errors.append("client and server ledgers have different shared operation identity")
    if client["identity"]["logicalOperationId"] != logical_operation_id:
        errors.append("requested logicalOperationId does not match ledger identity")
    if operation_class_id is not None and client["identity"]["operationClassId"] != operation_class_id:
        errors.append("requested operationClassId differs from ledger identity")
    class_id = client["identity"]["operationClassId"]
    family_map = {item["operationClassId"]: item for item in inventory.get("operationFamilies", [])}
    family = family_map.get(class_id)
    if family is None:
        errors.append("operationClassId is absent from the bound operation inventory")
        return _result(False, False, errors, [], [], [], client["identity"])

    expected_initiator = "CLIENT" if family["initiator"] == "client_to_server" else "SERVER"
    if client["identity"]["initiator"] != expected_initiator:
        errors.append("ledger initiator does not match operation inventory direction")
    if client["clockDomainId"] == server["clockDomainId"]:
        # Equal labels are not impossible on their own, but risk hiding an
        # accidental cross-host clock subtraction in downstream consumers.
        errors.append("client and server must declare distinct local clock-domain IDs")

    initiator = expected_initiator
    if initiator == "CLIENT":
        initiator_rows = client["rows"]
        peer_rows = server["rows"]
        initiator_role, peer_role = "CLIENT", "SERVER"
    else:
        initiator_rows = server["rows"]
        peer_rows = client["rows"]
        initiator_role, peer_role = "SERVER", "CLIENT"

    unexpected = []
    request_sends = []
    response_receives = []
    for row in initiator_rows:
        if row["eventType"] == "DATAGRAM_SEND_SUCCEEDED" and row["messageType"] == family["requestType"]:
            if row["responseToAttempt"] is not None:
                errors.append("initiator request send unexpectedly has responseToAttempt")
            if row["payloadSha256"] != row["requestPayloadSha256"]:
                errors.append("initiator request send payload digest differs from request digest")
            request_sends.append(row)
        elif row["eventType"] == "DATAGRAM_RECEIVE_PROCESSED" and row["messageType"] == family["responseType"]:
            if not isinstance(row["responseToAttempt"], int):
                errors.append("initiator response receive is missing responseToAttempt")
            response_receives.append(row)
        elif row["eventType"] not in ("RTO_EXPIRED", "OPERATION_TERMINAL"):
            unexpected.append({"endpointRole": initiator_role, "eventRecordId": _event_id(row),
                               "eventType": row["eventType"], "messageType": row["messageType"]})

    request_receives = []
    response_sends = []
    for row in peer_rows:
        if row["eventType"] == "DATAGRAM_RECEIVE_PROCESSED" and row["messageType"] == family["requestType"]:
            if row["responseToAttempt"] is not None:
                errors.append("peer request receive unexpectedly has responseToAttempt")
            if row["payloadSha256"] != row["requestPayloadSha256"]:
                errors.append("peer request receive payload digest differs from request digest")
            request_receives.append(row)
        elif row["eventType"] == "DATAGRAM_SEND_SUCCEEDED" and row["messageType"] == family["responseType"]:
            if not isinstance(row["responseToAttempt"], int):
                errors.append("peer response send is missing responseToAttempt")
            response_sends.append(row)
        elif row["eventType"] not in ("RTO_EXPIRED", "OPERATION_TERMINAL"):
            unexpected.append({"endpointRole": peer_role, "eventRecordId": _event_id(row),
                               "eventType": row["eventType"], "messageType": row["messageType"]})
    if unexpected:
        errors.append("operation ledger contains unsupported datagram event types")
    if not request_sends:
        errors.append("initiator ledger has no successful request send to pair")

    request_key = lambda row: (row["messageAttempt"], row["payloadSha256"])
    request_pairs, request_unmatched, request_conflicts = _pair_buckets(
        request_sends, request_receives, "REQUEST_SEND_TO_PEER_RECEIVE", request_key)
    response_key = lambda row: (row["responseToAttempt"], row["requestPayloadSha256"], row["payloadSha256"])
    response_pairs, response_unmatched, response_conflicts = _pair_buckets(
        response_sends, response_receives, "RESPONSE_SEND_TO_INITIATOR_RECEIVE", response_key)
    conflicts = request_conflicts + response_conflicts

    # Detect the most dangerous non-match explicitly instead of allowing it to
    # appear merely as two unrelated unmatched records.
    def group_by(rows, key_fn):
        result = defaultdict(list)
        for row in rows:
            result[key_fn(row)].append(row)
        return result

    send_by_attempt = group_by(request_sends, lambda row: row["messageAttempt"])
    receive_by_attempt = group_by(request_receives, lambda row: row["messageAttempt"])
    for attempt in sorted(set(send_by_attempt) & set(receive_by_attempt)):
        for sent in send_by_attempt[attempt]:
            for received in receive_by_attempt[attempt]:
                if sent["payloadSha256"] != received["payloadSha256"]:
                    conflicts.append({"kind": "REQUEST_DIGEST_CONFLICT", "attempt": attempt,
                                      "initiatorEventRecordId": _event_id(sent), "peerEventRecordId": _event_id(received)})

    for row in response_sends + response_receives:
        attempt = row["responseToAttempt"]
        matching_requests = send_by_attempt.get(attempt, [])
        if not matching_requests:
            conflicts.append({"kind": "RESPONSE_REFERENCES_UNKNOWN_REQUEST", "responseToAttempt": attempt,
                              "eventRecordId": _event_id(row)})
        elif len(matching_requests) != 1 or row["requestPayloadSha256"] != matching_requests[0]["payloadSha256"]:
            conflicts.append({"kind": "RESPONSE_NOT_BOUND_TO_REQUEST_DIGEST", "responseToAttempt": attempt,
                              "eventRecordId": _event_id(row),
                              "requestEventRecordIds": [_event_id(item) for item in matching_requests]})

    response_send_by_attempt = group_by(response_sends, lambda row: row["responseToAttempt"])
    response_receive_by_attempt = group_by(response_receives, lambda row: row["responseToAttempt"])
    for attempt in sorted(set(response_send_by_attempt) & set(response_receive_by_attempt)):
        for sent in response_send_by_attempt[attempt]:
            for received in response_receive_by_attempt[attempt]:
                if sent["payloadSha256"] != received["payloadSha256"]:
                    conflicts.append({"kind": "RESPONSE_DIGEST_CONFLICT", "responseToAttempt": attempt,
                                      "peerEventRecordId": _event_id(sent), "initiatorEventRecordId": _event_id(received)})
                if sent["requestPayloadSha256"] != received["requestPayloadSha256"]:
                    conflicts.append({"kind": "RESPONSE_REQUEST_DIGEST_CONFLICT", "responseToAttempt": attempt,
                                      "peerEventRecordId": _event_id(sent), "initiatorEventRecordId": _event_id(received)})

    unmatched = request_unmatched + response_unmatched
    complete = not unmatched and not conflicts and not errors
    return _result(not errors and not conflicts, complete, errors, conflicts,
                   unmatched, request_pairs + response_pairs, client["identity"])


def _result(evaluable, complete, errors, conflicts, unmatched, pairs, identity):
    return {
        "evaluable": bool(evaluable),
        "endpointRecordPairingComplete": bool(complete),
        "sharedOperationIdentity": identity,
        "errors": list(errors),
        "pairingConflicts": list(conflicts),
        "unmatchedRecordsCauseUnresolved": list(unmatched),
        "matchedPairs": list(pairs),
        "lossAttributionVerified": False,
        "crossHostMonotonicSubtractionPerformed": False,
        "hostEvidenceQualified": False,
        "scope": "EXACT_ENDPOINT_IDENTITY_CONTENT_PAIRING_ONLY; unmatched send/receive is cause-unknown without relay/capture evidence; no clock subtraction or host qualification",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-ledger", required=True)
    parser.add_argument("--server-ledger", required=True)
    parser.add_argument("--logical-operation-id", required=True)
    parser.add_argument("--operation-class-id")
    parser.add_argument("--inventory", default=str(INVENTORY_PATH))
    args = parser.parse_args()
    inventory = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
    result = join_endpoint_ledgers(Path(args.client_ledger).read_bytes(),
                                   Path(args.server_ledger).read_bytes(),
                                   args.logical_operation_id, inventory,
                                   args.operation_class_id)
    result["clientLedgerSha256"] = ledger_verifier.sha256_file(args.client_ledger)
    result["serverLedgerSha256"] = ledger_verifier.sha256_file(args.server_ledger)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["evaluable"] else 1


if __name__ == "__main__":
    sys.exit(main())
