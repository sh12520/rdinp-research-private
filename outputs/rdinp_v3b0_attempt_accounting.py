#!/usr/bin/env python3
"""Synthetic reference for separating planned drops from observed retries.

Each call represents one preregistered stop-and-wait logical operation. Every
planned operation contributes one denominator row, including malformed,
incomplete, and fail-closed traces. Fault activation is checked against the
observed raw relay event identity, including Schema-selected attempt field and
wire direction. This module does not establish network or runtime qualification.
"""
from __future__ import print_function

from collections import Counter
import hashlib
import json
from pathlib import Path


WIRE_DIRECTIONS = ("CLIENT_TO_SERVER", "SERVER_TO_CLIENT")
DROP_STATES = ("DELIVERED", "PLANNED_DROP", "UNPLANNED_DROP")
ATTEMPT_MAP_PATH = Path(__file__).resolve().with_name(
    "rdinp-v3b0-message-attempt-reference-map-v1-20260924.json")
EXPECTED_ATTEMPT_MAP_SHA256 = "8409aae8524afb7aa950aedbae89b2a1035285cb901245e4b35588b24dabcf88"


def _load_attempt_reference_map():
    try:
        raw_map = ATTEMPT_MAP_PATH.read_bytes()
        if hashlib.sha256(raw_map).hexdigest() != EXPECTED_ATTEMPT_MAP_SHA256:
            return {}, None, "attempt-reference-map-hash-mismatch"
        document = json.loads(raw_map.decode("utf-8"))
        if not isinstance(document, dict):
            return {}, None, "attempt-reference-map-not-object"
        if (document.get("schemaVersion") != "rdinp-v3b0-message-attempt-reference-map-v1" or
                document.get("mapId") != "RDINP-V3B0-MESSAGE-ATTEMPT-REFERENCE-MAP-V1-20260924" or
                document.get("status") != "CANDIDATE_FOR_REVIEW" or
                document.get("normalizationId") !=
                "ATTEMPT_REFERENCE_FROM_PINNED_MESSAGE_TYPE_SCHEMA_FIELD_PRESERVE_RAW_FIELD"):
            return {}, None, "attempt-reference-map-metadata-mismatch"
        source_hashes = document["sourceSchemaSha256"]
        if not isinstance(source_hashes, dict) or not isinstance(document.get("messages"), list):
            return {}, None, "attempt-reference-map-content-invalid"
        for filename, expected in source_hashes.items():
            source = ATTEMPT_MAP_PATH.with_name(filename)
            actual = hashlib.sha256(source.read_bytes()).hexdigest()
            if actual != expected:
                return {}, None, "attempt-reference-source-schema-hash-mismatch:" + filename
        rows = document["messages"]
        mapping = {}
        for row in rows:
            message_type = row["messageType"]
            if (message_type in mapping or row.get("direction") not in WIRE_DIRECTIONS or
                    row.get("attemptField") not in ("messageAttempt", "responseToAttempt") or
                    row.get("schemaFile") not in source_hashes):
                return {}, None, "attempt-reference-map-row-invalid"
            mapping[message_type] = {
                "direction": row["direction"],
                "attemptField": row["attemptField"],
            }
        if not mapping:
            return {}, None, "attempt-reference-map-empty"
        return mapping, document.get("mapId"), None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {}, None, "attempt-reference-map-unreadable:%s" % type(exc).__name__


ATTEMPT_REFERENCE_MAP, ATTEMPT_REFERENCE_MAP_ID, ATTEMPT_REFERENCE_MAP_ERROR = (
    _load_attempt_reference_map())


def _plain_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _event_pairs(events, label, plan_identity, max_attempts, errors, attempt_map,
                 reject_duplicates=True, classify_events=False):
    if not isinstance(events, list):
        errors.append(label + "-not-list")
        return {"PLANNED": Counter(), "UNPLANNED": Counter()} if classify_events else Counter()
    pairs = {"PLANNED": [], "UNPLANNED": []} if classify_events else {"PLANNED": []}
    for index, event in enumerate(events):
        required_fields = {"trialId", "logicalOperationId", "messageType", "direction",
                           "attemptField", "attemptReference"}
        if classify_events:
            required_fields.add("faultClass")
        allowed_fields = required_fields
        if (not isinstance(event, dict) or not required_fields.issubset(event) or
                set(event) - allowed_fields):
            errors.append("%s-shape:%d" % (label, index))
            continue
        direction = event.get("direction")
        message_type = event.get("messageType")
        attempt = event.get("attemptReference")
        message_spec = attempt_map.get(message_type) if isinstance(message_type, str) else None
        known_message_type = message_type in (plan_identity["requestMessageType"],
                                              plan_identity["responseMessageType"])
        identity_matches = (
            isinstance(plan_identity["trialId"], str) and
            isinstance(plan_identity["logicalOperationId"], str) and
            event.get("trialId") == plan_identity["trialId"] and
            event.get("logicalOperationId") == plan_identity["logicalOperationId"] and
            known_message_type
        )
        if not identity_matches:
            errors.append("%s-identity:%d" % (label, index))
            continue
        if message_spec is None:
            errors.append("%s-message-map:%d" % (label, index))
            continue
        if direction != message_spec["direction"]:
            errors.append("%s-wire-direction:%d" % (label, index))
            continue
        if event.get("attemptField") != message_spec["attemptField"]:
            errors.append("%s-attempt-field:%d" % (label, index))
            continue
        if (direction not in WIRE_DIRECTIONS or not _plain_int(attempt) or
                not 1 <= attempt <= max_attempts):
            errors.append("%s-value:%d" % (label, index))
            continue
        fault_class = event.get("faultClass", "PLANNED")
        if not isinstance(fault_class, str) or fault_class not in pairs:
            errors.append("%s-class:%d" % (label, index))
            continue
        pairs[fault_class].append((plan_identity["trialId"],
                                   plan_identity["logicalOperationId"],
                                   message_type, direction, attempt))
    counts = {key: Counter(value) for key, value in pairs.items()}
    if reject_duplicates and any(count > 1 for count in counts["PLANNED"].values()):
        errors.append(label + "-duplicate")
    return counts if classify_events else counts["PLANNED"]


def evaluate(plan, trace):
    """Return independent plan-activation, retry-sequence, and loss-bound gates."""
    errors = []
    if not isinstance(plan, dict) or not isinstance(trace, dict):
        return {
            "attemptAccountingValid": False,
            "attemptTraceEligible": False,
            "plannedFaultActivationPass": False,
            "lossBoundSatisfied": False,
            "trialDenominatorContribution": 1,
            "errors": ["plan-and-trace-must-be-objects"],
        }

    max_attempts = plan.get("maxAttempts")
    burst_bound = plan.get("maxConsecutiveLossPerDirection")
    plan_identity = {key: plan.get(key) for key in (
        "trialId", "logicalOperationId", "requestMessageType", "responseMessageType")}
    attempt_map = ATTEMPT_REFERENCE_MAP
    if ATTEMPT_REFERENCE_MAP_ERROR:
        errors.append(ATTEMPT_REFERENCE_MAP_ERROR)
    identity_valid = all(isinstance(value, str) and bool(value)
                         for value in plan_identity.values())
    identity_valid = (identity_valid and
                      plan_identity["requestMessageType"] != plan_identity["responseMessageType"] and
                      plan_identity["requestMessageType"] in attempt_map and
                      plan_identity["responseMessageType"] in attempt_map)
    plan_shape_valid = (_plain_int(max_attempts) and max_attempts >= 1 and
                        _plain_int(burst_bound) and burst_bound >= 0 and
                        identity_valid)
    if not plan_shape_valid:
        errors.append("invalid-plan-attempt-or-burst-bound")
        max_attempts = max_attempts if _plain_int(max_attempts) and max_attempts >= 1 else 1
        burst_bound = burst_bound if _plain_int(burst_bound) and burst_bound >= 0 else 0

    planned = _event_pairs(plan.get("plannedDrops"), "planned-drop", plan_identity,
                           max_attempts, errors, attempt_map)
    observed_faults = _event_pairs(trace.get("observedFaultEvents"), "observed-fault",
                                   plan_identity, max_attempts, errors, attempt_map,
                                   reject_duplicates=False, classify_events=True)
    observed_planned = observed_faults["PLANNED"]
    observed_unplanned = observed_faults["UNPLANNED"]
    observed_fault_events_valid = not any(item.startswith("observed-fault-") for item in errors)
    plan_valid = plan_shape_valid and not any(item.startswith("planned-drop-") for item in errors)
    trace_identity_matches = all(trace.get(key) == value for key, value in plan_identity.items())
    if not trace_identity_matches:
        errors.append("trace-operation-identity-mismatch")

    sends = trace.get("sentAttempts")
    attempt_sequence_valid = isinstance(sends, list)
    if not attempt_sequence_valid:
        errors.append("sent-attempts-not-list")
        sends = []
    else:
        if any(not _plain_int(attempt) for attempt in sends):
            attempt_sequence_valid = False
            errors.append("sent-attempt-not-plain-integer")
        expected = list(range(1, len(sends) + 1))
        if sends != expected:
            attempt_sequence_valid = False
            errors.append("sent-attempts-not-contiguous-from-one")
        if len(sends) > max_attempts:
            attempt_sequence_valid = False
            errors.append("sent-attempts-exceed-cap")
    sent_set = set(attempt for attempt in sends if _plain_int(attempt))

    outcomes = trace.get("attemptOutcomes")
    outcomes_by_attempt = {}
    outcome_rows_valid = isinstance(outcomes, list)
    if not outcome_rows_valid:
        errors.append("attempt-outcomes-not-list")
        outcomes = []
    for index, row in enumerate(outcomes):
        if (not isinstance(row, dict) or
                set(row) != set(("logicalOperationId", "attempt", "request", "response"))):
            outcome_rows_valid = False
            errors.append("attempt-outcome-shape:%d" % index)
            continue
        if row.get("logicalOperationId") != plan_identity["logicalOperationId"]:
            outcome_rows_valid = False
            errors.append("attempt-outcome-operation-id:%d" % index)
            continue
        attempt = row.get("attempt")
        request = row.get("request")
        response = row.get("response")
        if not _plain_int(attempt) or attempt not in sent_set:
            outcome_rows_valid = False
            errors.append("attempt-outcome-unsent-or-invalid:%d" % index)
            continue
        if attempt in outcomes_by_attempt:
            outcome_rows_valid = False
            errors.append("attempt-outcome-duplicate:%d" % attempt)
            continue
        if request not in DROP_STATES or response not in DROP_STATES + ("NOT_SENT",):
            outcome_rows_valid = False
            errors.append("attempt-outcome-state:%d" % attempt)
            continue
        if request != "DELIVERED" and response != "NOT_SENT":
            outcome_rows_valid = False
            errors.append("response-recorded-without-delivered-request:%d" % attempt)
            continue
        if request == "DELIVERED" and response == "NOT_SENT":
            outcome_rows_valid = False
            errors.append("response-absent-after-delivered-request:%d" % attempt)
            continue
        outcomes_by_attempt[attempt] = {"request": request, "response": response}

    if set(outcomes_by_attempt) != sent_set:
        outcome_rows_valid = False
        errors.append("attempt-outcome-set-does-not-match-sent-ledger")

    outcome_planned = []
    outcome_unplanned = []
    request_loss_stream = []
    response_loss_stream = []
    if outcome_rows_valid:
        for attempt in sends:
            row = outcomes_by_attempt[attempt]
            request = row["request"]
            response = row["response"]
            request_loss_stream.append(request != "DELIVERED")
            if request != "DELIVERED":
                message_type = plan_identity["requestMessageType"]
                message_spec = attempt_map.get(message_type)
                if message_spec is None:
                    errors.append("trace-request-message-map-missing")
                else:
                    loss = (plan_identity["trialId"], plan_identity["logicalOperationId"],
                            message_type, message_spec["direction"], attempt)
                    (outcome_planned if request == "PLANNED_DROP" else outcome_unplanned).append(loss)
            else:
                response_loss_stream.append(response != "DELIVERED")
                if response != "DELIVERED":
                    message_type = plan_identity["responseMessageType"]
                    message_spec = attempt_map.get(message_type)
                    if message_spec is None:
                        errors.append("trace-response-message-map-missing")
                    else:
                        loss = (plan_identity["trialId"], plan_identity["logicalOperationId"],
                                message_type, message_spec["direction"], attempt)
                        (outcome_planned if response == "PLANNED_DROP" else outcome_unplanned).append(loss)

    outcome_planned_counts = Counter(outcome_planned)
    outcome_unplanned_counts = Counter(outcome_unplanned)
    planned_fault_activation_pass = (
        plan_valid and trace_identity_matches and outcome_rows_valid and
        observed_fault_events_valid and observed_planned == planned and
        observed_planned == outcome_planned_counts and
        observed_unplanned == outcome_unplanned_counts)
    if plan_valid and not planned_fault_activation_pass:
        errors.append("planned-fault-activation-multiset-mismatch")
    if observed_planned & observed_unplanned:
        errors.append("loss-event-double-classified")

    def max_run(stream):
        best = 0
        current = 0
        for lost in stream:
            current = current + 1 if lost else 0
            best = max(best, current)
        return best

    max_consecutive = {
        "REQUEST": max_run(request_loss_stream),
        "RESPONSE": max_run(response_loss_stream),
    }
    loss_bound_satisfied = (outcome_rows_valid and
                            all(value <= burst_bound for value in max_consecutive.values()))
    if outcome_rows_valid and not loss_bound_satisfied:
        errors.append("observed-loss-burst-exceeds-registered-bound")

    terminal_outcome = trace.get("terminalOutcome")
    accepted_attempt = trace.get("acceptedAttempt")
    terminal_outcome_valid = terminal_outcome in ("SUCCESS", "FAIL_CLOSED")
    if terminal_outcome == "SUCCESS":
        terminal_outcome_valid = (terminal_outcome_valid and _plain_int(accepted_attempt) and
                                  accepted_attempt in outcomes_by_attempt and
                                  accepted_attempt == (sends[-1] if sends else None) and
                                  outcomes_by_attempt.get(accepted_attempt) ==
                                  {"request": "DELIVERED", "response": "DELIVERED"})
        if terminal_outcome_valid:
            for attempt in sends[:-1]:
                if outcomes_by_attempt.get(attempt) == {"request": "DELIVERED", "response": "DELIVERED"}:
                    terminal_outcome_valid = False
                    break
    elif terminal_outcome == "FAIL_CLOSED":
        terminal_outcome_valid = terminal_outcome_valid and accepted_attempt is None
    else:
        terminal_outcome_valid = False
    if not terminal_outcome_valid:
        errors.append("terminal-outcome-does-not-match-attempt-ledger")

    attempt_accounting_valid = (plan_valid and trace_identity_matches and attempt_sequence_valid and
                                outcome_rows_valid and observed_fault_events_valid and
                                planned_fault_activation_pass and terminal_outcome_valid)
    attempt_trace_eligible = (attempt_accounting_valid and planned_fault_activation_pass and
                              loss_bound_satisfied and terminal_outcome == "SUCCESS")
    return {
        "attemptAccountingValid": attempt_accounting_valid,
        "trialId": plan_identity["trialId"],
        "logicalOperationId": plan_identity["logicalOperationId"],
        "attemptTraceEligible": attempt_trace_eligible,
        "plannedFaultActivationPass": planned_fault_activation_pass,
        "lossBoundSatisfied": loss_bound_satisfied,
        "terminalOutcomeValid": terminal_outcome_valid,
        "observedAttemptCount": len(sends),
        "observedRetryCount": max(0, len(sends) - 1),
        "observedAttemptIds": list(sends),
        "plannedFaultCount": sum(planned.values()),
        "activatedPlannedFaultCount": sum(observed_planned.values()),
        "observedFaultEventCount": sum(observed_planned.values()) + sum(observed_unplanned.values()),
        "unplannedLossCount": sum(observed_unplanned.values()),
        "maxConsecutiveLossesByDirection": max_consecutive,
        "trialDenominatorContribution": 1,
        "usesFixedSendCountGate": False,
        "attemptReferenceMapId": ATTEMPT_REFERENCE_MAP_ID,
        "errors": errors,
    }
