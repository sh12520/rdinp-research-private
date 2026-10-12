#!/usr/bin/env python3
"""Reduce one validated endpoint event ledger to one operation timing record.

Synthetic candidate only. It checks retry/RTO linkage and derives local D/R
values, but cannot verify timestamp sampling placement, peer-ledger joins,
PCAP/relay identity, preregistration binding, or qualify a host.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
from pathlib import Path

import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
PROFILE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
IDENTITY_FIELDS = (
    "studyRunId", "attemptOrdinal", "independentBlockId", "runtimeStratumId",
    "operationClassId", "initiator", "endpointRole", "localClockDomainId",
    "logicalOperationId",
)


def _event_id(row):
    return "%s:%s" % (row["recordIndex"], row["recordSha256"])


def _integer(row, field, errors):
    value = row.get(field)
    if not isinstance(value, str) or not value.isdigit() or (len(value) > 1 and value[0] == "0"):
        errors.append("event %s has invalid %s" % (_event_id(row), field))
        return None
    return int(value)


def reduce_operation_ledger(raw, logical_operation_id, profile):
    """Verify and reduce one operation; all monotonic arithmetic stays local."""
    checked = ledger_verifier.verify_event_ledger_bytes(raw)
    if not checked["valid"]:
        return {
            "evaluable": False, "errors": ["raw ledger validation failed"] + checked["errors"],
            "violations": [], "reducedOperation": None,
            "ledgerHashChainVerified": checked["ledgerHashChainVerified"],
            "rawEventContentCrossChecked": False, "crossEndpointJoinVerified": False,
            "hostEvidenceQualified": False,
            "scope": "ONE_ENDPOINT_OPERATION_REDUCTION_ONLY; invalid raw ledger; no host qualification",
        }

    try:
        rto_ns = int(profile["rtoNs"])
        max_attempts = int(profile["maxAttempts"])
        d_cap = int(profile["maxRetryDispatchLagNs"])
        r_cap = int(profile["maxSuccessfulResponseLatencyNs"])
        if min(rto_ns, max_attempts, d_cap, r_cap) <= 0:
            raise ValueError("timing profile values must be positive")
    except (KeyError, TypeError, ValueError):
        return {
            "evaluable": False, "errors": ["invalid timing profile"], "violations": [],
            "reducedOperation": None, "ledgerHashChainVerified": True,
            "rawEventContentCrossChecked": False, "crossEndpointJoinVerified": False,
            "hostEvidenceQualified": False,
            "scope": "ONE_ENDPOINT_OPERATION_REDUCTION_ONLY; invalid profile; no host qualification",
        }

    rows = [json.loads(line.decode("utf-8")) for line in raw[:-1].split(b"\n")]
    operation_rows = [row for row in rows if row.get("logicalOperationId") == logical_operation_id]
    errors = []
    violations = []
    if not operation_rows:
        return {
            "evaluable": False, "errors": ["logical operation has no ledger rows"],
            "violations": [], "reducedOperation": None, "ledgerHashChainVerified": True,
            "rawEventContentCrossChecked": True, "crossEndpointJoinVerified": False,
            "hostEvidenceQualified": False,
            "scope": "ONE_ENDPOINT_OPERATION_REDUCTION_ONLY; no host qualification",
        }

    identity = {field: operation_rows[0].get(field) for field in IDENTITY_FIELDS}
    if identity["logicalOperationId"] != logical_operation_id:
        errors.append("requested logicalOperationId mismatch")
    for row in operation_rows[1:]:
        if any(row.get(field) != identity[field] for field in IDENTITY_FIELDS):
            errors.append("operation rows change identity field")

    sends_by_attempt = {}
    send_failures = []
    rtos_by_attempt = {}
    accepted_rows = []
    terminal_rows = []
    for row in operation_rows:
        event_type = row["eventType"]
        if event_type == "DATAGRAM_SEND_SUCCEEDED":
            attempt = row["messageAttempt"]
            if attempt in sends_by_attempt:
                errors.append("duplicate successful send for messageAttempt %s" % attempt)
            else:
                sends_by_attempt[attempt] = row
        elif event_type == "DATAGRAM_SEND_FAILED":
            send_failures.append(row)
        elif event_type == "RTO_EXPIRED":
            attempt = row["messageAttempt"]
            if attempt in rtos_by_attempt:
                errors.append("duplicate RTO_EXPIRED for messageAttempt %s" % attempt)
            else:
                rtos_by_attempt[attempt] = row
        elif event_type == "DATAGRAM_RECEIVE_PROCESSED" and row["accepted"] is True:
            accepted_rows.append(row)
        elif event_type == "OPERATION_TERMINAL":
            terminal_rows.append(row)

    if send_failures:
        errors.append("one or more local sendto calls failed; operation must fail closed")
    if len(terminal_rows) != 1:
        errors.append("operation must have exactly one terminal record")
    elif any(row["recordIndex"] > terminal_rows[0]["recordIndex"] for row in operation_rows):
        errors.append("operation has ledger events after its terminal record")
    if not sends_by_attempt:
        errors.append("operation has no successful send")

    send_attempts = []
    retry_transitions = []
    operation_start_ns = None
    operation_deadline_ns = None
    send_numbers = sorted(sends_by_attempt)
    if send_numbers:
        expected_numbers = list(range(1, len(send_numbers) + 1))
        if send_numbers != expected_numbers:
            errors.append("successful send attempts must be contiguous starting at 1")
        if len(send_numbers) > max_attempts:
            errors.append("successful send attempt count exceeds profile maxAttempts")
        first = sends_by_attempt[send_numbers[0]]
        operation_start_ns = _integer(first, "sendtoReturnMonoNs", errors)
        if operation_start_ns is not None:
            operation_deadline_ns = operation_start_ns + max_attempts * rto_ns

        for attempt in send_numbers:
            row = sends_by_attempt[attempt]
            send_return = _integer(row, "sendtoReturnMonoNs", errors)
            call_start = _integer(row, "sendtoCallStartMonoNs", errors)
            if attempt > 1:
                prior_attempt = attempt - 1
                prior_send = sends_by_attempt.get(prior_attempt)
                timeout = rtos_by_attempt.get(prior_attempt)
                if prior_send is None:
                    errors.append("retry attempt %s has no immediately preceding successful attempt" % attempt)
                if timeout is None:
                    errors.append("retry attempt %s has no RTO_EXPIRED event for prior attempt %s" %
                                  (attempt, prior_attempt))
                elif prior_send is not None:
                    prior_return = _integer(prior_send, "sendtoReturnMonoNs", errors)
                    deadline = _integer(timeout, "timeoutDeadlineMonoNs", errors)
                    callback = _integer(timeout, "timeoutCallbackMonoNs", errors)
                    if prior_return is not None and deadline is not None and deadline != prior_return + rto_ns:
                        errors.append("RTO_EXPIRED deadline is not prior sendto return plus registered RTO")
                    if callback is not None and call_start is not None and call_start < callback:
                        errors.append("retry sendto call starts before the RTO callback")
                    if deadline is not None and send_return is not None:
                        dispatch = send_return - deadline
                        retry_transitions.append({
                            "fromAttempt": prior_attempt,
                            "toAttempt": attempt,
                            "rtoEventRecordId": _event_id(timeout),
                            "timeoutDeadlineMonoNs": str(deadline),
                            "timeoutCallbackMonoNs": str(callback) if callback is not None else None,
                            "nextSendtoReturnMonoNs": str(send_return),
                            "retryDispatchLagNs": str(dispatch),
                        })
                        if dispatch < 0:
                            violations.append("retry dispatched before prior RTO deadline")
                        elif dispatch > d_cap:
                            violations.append("retry dispatch lag exceeded synthetic profile cap")
            if send_return is not None and operation_deadline_ns is not None and send_return >= operation_deadline_ns:
                violations.append("send attempt occurred at or after immutable operation deadline")
            send_attempts.append({
                "messageAttempt": attempt,
                "sendtoCallStartMonoNs": str(call_start) if call_start is not None else None,
                "sendtoReturnMonoNs": str(send_return) if send_return is not None else None,
                "eventRecordId": _event_id(row),
                "requestPayloadSha256": row["requestPayloadSha256"],
            })

    known_attempts = set(sends_by_attempt)
    for attempt, timeout in rtos_by_attempt.items():
        if attempt not in known_attempts:
            errors.append("RTO_EXPIRED references an unsent messageAttempt %s" % attempt)
        else:
            sent = sends_by_attempt[attempt]
            sent_return = _integer(sent, "sendtoReturnMonoNs", errors)
            deadline = _integer(timeout, "timeoutDeadlineMonoNs", errors)
            if sent_return is not None and deadline is not None and deadline != sent_return + rto_ns:
                errors.append("RTO_EXPIRED deadline is not prior sendto return plus registered RTO")

    accepted_response = None
    if len(accepted_rows) > 1:
        errors.append("operation has more than one semantically accepted response")
    elif accepted_rows:
        response = accepted_rows[0]
        response_attempt = response["responseToAttempt"]
        sent = sends_by_attempt.get(response_attempt)
        if sent is None:
            errors.append("accepted response references an unsent request attempt")
        else:
            receive_ns = _integer(response, "recvfromReturnMonoNs", errors)
            decision_ns = _integer(response, "semanticDecisionMonoNs", errors)
            send_ns = _integer(sent, "sendtoReturnMonoNs", errors)
            if response["requestPayloadSha256"] != sent["requestPayloadSha256"]:
                errors.append("accepted response request digest differs from matched request attempt")
            latency = None
            if decision_ns is not None and receive_ns is not None and decision_ns < receive_ns:
                errors.append("semantic decision precedes receive return")
            if decision_ns is not None and send_ns is not None:
                latency = decision_ns - send_ns
                if latency < 0:
                    errors.append("semantic decision precedes matched successful send")
                if latency > r_cap:
                    violations.append("semantic response latency exceeded synthetic profile cap")
                if operation_deadline_ns is not None:
                    cutoff = min(send_ns + rto_ns, operation_deadline_ns)
                    if decision_ns >= cutoff:
                        violations.append("semantic response decision is at or after strict attempt/deadline cutoff")
            accepted_response = {
                "responseToAttempt": response_attempt,
                "receiveMonoNs": str(receive_ns) if receive_ns is not None else None,
                "semanticDecisionMonoNs": str(decision_ns) if decision_ns is not None else None,
                "initiatorEventRecordId": _event_id(response),
                "requestPayloadSha256": response["requestPayloadSha256"],
                "responsePayloadSha256": response["payloadSha256"],
                "semanticResponseLatencyNs": str(latency) if latency is not None else None,
            }

    if len(terminal_rows) == 1:
        terminal = terminal_rows[0]
        if terminal["terminalState"] == "COMPLETED" and len(accepted_rows) != 1:
            errors.append("COMPLETED operation must have exactly one accepted response")
        if terminal["terminalState"] == "FAILED" and accepted_rows:
            errors.append("FAILED operation cannot also contain an accepted response")
        terminal_latch_ns = _integer(terminal, "eventMonoNs", errors)
        terminal_response_latency_ns = None
        terminal_semantic_to_latch_ns = None
        terminal_deadline_relation = "NOT_EVALUABLE"
        terminal_rmax_within = None
        if terminal_latch_ns is not None and operation_deadline_ns is not None:
            if terminal_latch_ns < operation_deadline_ns:
                terminal_deadline_relation = "BEFORE"
            elif terminal_latch_ns == operation_deadline_ns:
                terminal_deadline_relation = "AT"
            else:
                terminal_deadline_relation = "AFTER"
        if (terminal["terminalState"] == "COMPLETED" and accepted_response is not None
                and terminal_latch_ns is not None):
            response_attempt = accepted_response["responseToAttempt"]
            matched_send = sends_by_attempt.get(response_attempt)
            if matched_send is not None:
                matched_send_ns = _integer(matched_send, "sendtoReturnMonoNs", errors)
                semantic_ns = int(accepted_response["semanticDecisionMonoNs"])
                if matched_send_ns is not None:
                    terminal_response_latency_ns = terminal_latch_ns - matched_send_ns
                    if terminal_response_latency_ns < 0:
                        errors.append("terminal latch precedes matched successful send")
                    terminal_rmax_within = terminal_response_latency_ns <= r_cap
                if semantic_ns is not None:
                    terminal_semantic_to_latch_ns = terminal_latch_ns - semantic_ns
                    if terminal_semantic_to_latch_ns < 0:
                        errors.append("terminal latch precedes accepted semantic decision")
        terminal_result = {
            "state": terminal["terminalState"], "semantic": terminal["terminalSemantic"],
            "eventRecordId": _event_id(terminal), "eventMonoNs": terminal["eventMonoNs"],
            "terminalLatchMonoNs": str(terminal_latch_ns) if terminal_latch_ns is not None else None,
            "terminalLatchMeaning": "CANDIDATE_FROM_OP_TERMINAL_EVENT_MONO",
            "candidateTerminalResponseLatencyNs": (
                str(terminal_response_latency_ns)
                if terminal_response_latency_ns is not None else None),
            "candidateTerminalSemanticToLatchNs": (
                str(terminal_semantic_to_latch_ns)
                if terminal_semantic_to_latch_ns is not None else None),
            "candidateTerminalVsOperationDeadline": terminal_deadline_relation,
            "candidateTerminalResponseWithinRmax": terminal_rmax_within,
        }
    else:
        terminal_result = None

    for attempt, timeout in rtos_by_attempt.items():
        if attempt < max(send_numbers or [0]):
            continue
        # A final RTO is legitimate when it terminates the final wait; it is
        # retained in the reduction even if no subsequent retry was sent.

    all_operation_ids = [_event_id(row) for row in operation_rows]
    operation = None
    if operation_start_ns is not None and operation_deadline_ns is not None:
        operation = {
            "identity": identity,
            "sourceLedgerSha256": hashlib.sha256(raw).hexdigest(),
            "sourceEventRecordIds": all_operation_ids,
            "operationStartMonoNs": str(operation_start_ns),
            "operationDeadlineMonoNs": str(operation_deadline_ns),
            "sendAttempts": send_attempts,
            "retryTransitions": retry_transitions,
            "acceptedResponse": accepted_response,
            "terminal": terminal_result,
        }
    return {
        "evaluable": not errors,
        "errors": errors,
        "violations": violations,
        "reducedOperation": operation,
        "ledgerHashChainVerified": True,
        "rawEventContentCrossChecked": True,
        "crossEndpointJoinVerified": False,
        "hostEvidenceQualified": False,
        "scope": "ONE_ENDPOINT_OPERATION_REDUCTION_ONLY; local D/R arithmetic and RTO linkage; no peer/PCAP join, preregistration binding, or host qualification",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--logical-operation-id", required=True)
    parser.add_argument("--profile", default=str(PROFILE_PATH))
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    raw = Path(args.ledger).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    result = reduce_operation_ledger(raw, args.logical_operation_id, profile)
    result["ledgerPath"] = args.ledger
    result["ledgerSha256"] = digest
    result["reducerSha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if args.expected_sha256 is not None and digest != args.expected_sha256:
        result["evaluable"] = False
        result["errors"].append("ledger SHA-256 differs from externally supplied expected digest")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["evaluable"] else 1


if __name__ == "__main__":
    sys.exit(main())
