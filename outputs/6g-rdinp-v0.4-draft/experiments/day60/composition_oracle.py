#!/usr/bin/env python3
"""Frozen Day60 transport/resource composition matrix and exact oracle.

This module intentionally uses only Python 3.6-compatible syntax because the
remote Ubuntu host exposes /usr/bin/python3 as Python 3.6.9.
"""

from __future__ import print_function

from collections import Counter


BOUNDS = (0, 1, 2)
EPOCH_CHANGE_POSITIONS = ("BEFORE_RESERVE", "AFTER_RESERVE")
LOSS_DIRECTIONS = ("REQUEST", "RESPONSE")
CONTRACT_CASES = ("IN_BOUND", "B_PLUS_ONE")
REPLICATES = (1, 2, 3)

BASE_CLIENT_PORT = 49600
RETRY_INTERVAL_MS = 50
SERVER_PROCESSING_MS = 30
SEND_JITTER_MS = 20
RECEIVE_JITTER_MS = 20
GUARD_JITTER_MS = 20

REQUESTED_CPU_MILLI = 3000
REQUESTED_BANDWIDTH_KBPS = 12000
EPOCH1_CPU_MILLI = 4000
EPOCH1_BANDWIDTH_KBPS = 20000
EPOCH2_CPU_MILLI = 2000
EPOCH2_BANDWIDTH_KBPS = 10000

FIELDS = (
    "trialId",
    "B",
    "epochChangePosition",
    "lossDirection",
    "contractCase",
    "replicate",
    "clientPort",
    "maxAttempts",
    "dropCount",
    "expectedIntentAttempts",
    "expectedIntentReplayCount",
    "expectedCommitTransmissions",
    "expectedOutcome",
    "expectedReason",
    "expectedResourceEffect",
    "expectedEpochTransition",
    "serverObservationRequired",
    "agreementRequired",
    "expectedPcapPacketCount",
    "responseGuardMs",
    "terminalDeadlineMs",
)


def _bool_text(value):
    return "true" if value else "false"


def expected_pcap_records(bound, position, direction, contract_case):
    """Return exact Linux-any PCAP record count for one trial.

    A forwarded UDP datagram appears twice at the router (ingress and egress).
    A datagram dropped by the router appears once.  Successful in-bound intent
    decisions are deliberately replayed once; AFTER_RESERVE success also sends
    an original and duplicate COMMIT exchange.
    """
    attempts = bound + 1
    if contract_case == "B_PLUS_ONE":
        if direction == "REQUEST":
            return attempts
        return 3 * attempts

    if direction == "REQUEST":
        records = bound + 8
    else:
        records = (3 * bound) + 8
    if position == "AFTER_RESERVE":
        records += 8
    return records


def expected_trial(bound, position, direction, contract_case, replicate, port):
    attempts = bound + 1
    in_bound = contract_case == "IN_BOUND"
    request_breach = contract_case == "B_PLUS_ONE" and direction == "REQUEST"

    if in_bound and position == "BEFORE_RESERVE":
        outcome = "RESOURCE_REJECTED"
        reason = "RESOURCE_EPOCH_CHANGED_INFEASIBLE"
        resource_effect = "REJECT_ONCE"
    elif in_bound:
        outcome = "RESOURCE_COMMITTED"
        reason = "COMMIT_APPLIED"
        resource_effect = "RESERVE_COMMIT_ONCE"
    elif direction == "REQUEST":
        outcome = "ASSUMPTION_BOUND_EXCEEDED"
        reason = "LOSS_BOUND_EXCEEDED"
        resource_effect = "NONE"
    elif position == "BEFORE_RESERVE":
        outcome = "ASSUMPTION_BOUND_EXCEEDED"
        reason = "LOSS_BOUND_EXCEEDED"
        resource_effect = "REJECT_ONCE"
    else:
        outcome = "ASSUMPTION_BOUND_EXCEEDED"
        reason = "LOSS_BOUND_EXCEEDED"
        resource_effect = "RESERVE_EXPIRE_ONCE"

    response_guard_ms = (
        bound * RETRY_INTERVAL_MS
        + SEND_JITTER_MS
        + SERVER_PROCESSING_MS
        + RECEIVE_JITTER_MS
    )
    terminal_deadline_ms = response_guard_ms + GUARD_JITTER_MS
    epoch_transition = position == "BEFORE_RESERVE" or not request_breach

    trial_id = "D60-COMP-B{0}-{1}-{2}-{3}-R{4}".format(
        bound, position, direction, contract_case, replicate
    )
    return {
        "trialId": trial_id,
        "B": bound,
        "epochChangePosition": position,
        "lossDirection": direction,
        "contractCase": contract_case,
        "replicate": replicate,
        "clientPort": port,
        "maxAttempts": attempts,
        "dropCount": bound if in_bound else attempts,
        "expectedIntentAttempts": attempts,
        "expectedIntentReplayCount": 1 if in_bound else 0,
        "expectedCommitTransmissions": (
            2 if in_bound and position == "AFTER_RESERVE" else 0
        ),
        "expectedOutcome": outcome,
        "expectedReason": reason,
        "expectedResourceEffect": resource_effect,
        "expectedEpochTransition": _bool_text(epoch_transition),
        "serverObservationRequired": _bool_text(not request_breach),
        "agreementRequired": _bool_text(in_bound),
        "expectedPcapPacketCount": expected_pcap_records(
            bound, position, direction, contract_case
        ),
        "responseGuardMs": response_guard_ms,
        "terminalDeadlineMs": terminal_deadline_ms,
    }


def expected_trials():
    rows = []
    port = BASE_CLIENT_PORT
    for bound in BOUNDS:
        for position in EPOCH_CHANGE_POSITIONS:
            for direction in LOSS_DIRECTIONS:
                for contract_case in CONTRACT_CASES:
                    for replicate in REPLICATES:
                        rows.append(
                            expected_trial(
                                bound,
                                position,
                                direction,
                                contract_case,
                                replicate,
                                port,
                            )
                        )
                        port += 1
    return rows


def summarize(rows):
    return {
        "expectedTrials": len(rows),
        "expectedAggregatePcapRecords": sum(
            row["expectedPcapPacketCount"] for row in rows
        ),
        "byBound": dict(Counter(row["B"] for row in rows)),
        "pcapRecordsByBound": dict(
            (bound, sum(
                row["expectedPcapPacketCount"]
                for row in rows
                if row["B"] == bound
            ))
            for bound in BOUNDS
        ),
        "byOutcome": dict(Counter(row["expectedOutcome"] for row in rows)),
        "byResourceEffect": dict(
            Counter(row["expectedResourceEffect"] for row in rows)
        ),
        "epochTransitions": dict(
            Counter(row["expectedEpochTransition"] for row in rows)
        ),
        "serverObservationRequired": dict(
            Counter(row["serverObservationRequired"] for row in rows)
        ),
        "agreementRequired": dict(
            Counter(row["agreementRequired"] for row in rows)
        ),
    }


def validate_rows(rows):
    errors = []
    expected = expected_trials()
    if len(rows) != 72:
        errors.append("expected 72 rows; found {0}".format(len(rows)))

    trial_ids = [row.get("trialId") for row in rows]
    ports = [row.get("clientPort") for row in rows]
    if len(set(trial_ids)) != len(trial_ids):
        errors.append("trialId values are not unique")
    if len(set(ports)) != len(ports):
        errors.append("clientPort values are not unique")

    for index, expected_row in enumerate(expected):
        if index >= len(rows):
            break
        actual_row = rows[index]
        for field in FIELDS:
            if actual_row.get(field) != expected_row[field]:
                errors.append(
                    "row {0} field {1}: expected {2!r}; found {3!r}".format(
                        index + 1,
                        field,
                        expected_row[field],
                        actual_row.get(field),
                    )
                )

    summary = summarize(rows)
    expected_summary = summarize(expected)
    if summary != expected_summary:
        errors.append("matrix summary differs from frozen oracle")
    return errors

