#!/usr/bin/env python3
"""Synthetic candidate evaluator for endpoint-aware timing block v3.

This evaluator binds the block's terminal-event reference to a hash-chained
initiator ledger and computes separate protocol-completion and timing-claim
endpoint gates. It does not verify a manifest, peer ledger, PCAP/relay, sampling
placement, preregistration approval, or any host timing guarantee.
"""
from __future__ import print_function

import hashlib
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

import reduce_rdinp_v3b0_operation_timing_ledger as operation_reducer
import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-block-evidence-v3.schema.json"
DECIMAL_NS_RE = re.compile(r"^(0|[1-9][0-9]{0,19})$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _ns(value, field):
    if not isinstance(value, str) or not DECIMAL_NS_RE.match(value):
        raise ValueError("%s must be canonical unsigned integer nanoseconds" % field)
    return int(value)


def _ref_index(record):
    return dict((item["role"], item) for item in record.get("sourceReferences", []))


def _event_id(row):
    return "%s:%s" % (row["recordIndex"], row["recordSha256"])


def _terminal_evidence_failure(errors, violations=None, metrics=None):
    return {
        "evaluable": False,
        "status": "INVALID_OR_UNBOUND_EVIDENCE",
        "errors": list(errors),
        "violations": list(violations or []),
        "metrics": metrics or {},
        "protocolDeadlineGate": "NOT_EVALUABLE",
        "timingClaimGate": "NOT_EVALUABLE",
        "terminalOutcomeDeadlineGate": "NOT_EVALUABLE",
        "protocolAndClaimEndpointsAligned": False,
        "protocolQualificationEligible": False,
        "registeredClaimBoundToPreregistration": False,
        "manifestBindingVerified": False,
        "rawInitiatorLedgerVerified": False,
        "rawEventContentCrossChecked": False,
        "crossEndpointJoinVerified": False,
        "hostEvidenceQualified": False,
        "formalHostRunAllowed": False,
        "scope": "ENDPOINT_AWARE_BLOCK_V3_SYNTHETIC_VALIDATION_ONLY; no host/network qualification",
    }


def _gate(endpoint, endpoint_bound, rto_ns, dispatch_bound_ns, observed_dispatch_ns,
          endpoint_latency_ns, endpoint_mono_ns, cutoff_ns, minimum_retry_transitions,
          observed_retry_transitions, terminal_state):
    if endpoint == "UNRESOLVED_D11":
        return "BLOCKED_D11_ENDPOINT_UNRESOLVED"
    if endpoint_bound is None:
        return "BLOCKED_NO_ENDPOINT_BOUND"
    if (8 * dispatch_bound_ns) + endpoint_bound >= rto_ns:
        return "FAIL_REGISTERED_A9_ENVELOPE"
    if observed_retry_transitions < minimum_retry_transitions:
        return "FAIL_INSUFFICIENT_RETRY_TRANSITIONS"
    if observed_dispatch_ns is not None and (observed_dispatch_ns < 0 or
                                             observed_dispatch_ns > dispatch_bound_ns):
        return "FAIL_OBSERVED_RETRY_DISPATCH_BOUND"
    if terminal_state != "COMPLETED" or endpoint_latency_ns is None or cutoff_ns is None:
        return "FAIL_NO_COMPLETED_MATCHED_RESPONSE"
    if endpoint_mono_ns >= cutoff_ns:
        return "FAIL_STRICT_ATTEMPT_OR_OPERATION_CUTOFF"
    if endpoint_latency_ns > endpoint_bound:
        return "FAIL_OBSERVED_ENDPOINT_LATENCY_BOUND"
    return "PASS_ARITHMETIC_AND_SYNTHETIC_OBSERVATION"


def evaluate_endpoint_aware_block_v3(record, raw_initiator_ledger, profile_raw, claim,
                                     expected_profile_sha256,
                                     expected_preregistration_sha256,
                                     expected_inventory_sha256,
                                     expected_ledger_sha256):
    """Validate a v3 derived block against one exact initiator event ledger.

    The expected digests are caller-provided pins; this candidate does not
    establish who approved them. Peer source references are structurally
    checked but no peer bytes are supplied or cross-joined here.
    """
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    schema_errors = list(Draft202012Validator(schema).iter_errors(record))
    if schema_errors:
        return _terminal_evidence_failure(["schema: %s" % error.message for error in schema_errors])

    expected_digests = {
        "profile": expected_profile_sha256,
        "preregistration": expected_preregistration_sha256,
        "inventory": expected_inventory_sha256,
        "initiator ledger": expected_ledger_sha256,
    }
    invalid_pins = [name for name, value in expected_digests.items()
                    if not isinstance(value, str) or not HASH_RE.match(value)]
    if invalid_pins:
        return _terminal_evidence_failure(["invalid external SHA-256 pin: %s" % name for name in invalid_pins])
    actual_profile_sha = _sha256(profile_raw)
    actual_ledger_sha = _sha256(raw_initiator_ledger)
    if actual_profile_sha != expected_profile_sha256:
        return _terminal_evidence_failure(["profile bytes differ from externally supplied SHA-256 pin"])
    if actual_ledger_sha != expected_ledger_sha256:
        return _terminal_evidence_failure(["initiator ledger bytes differ from externally supplied SHA-256 pin"])
    if record["timingProfileSha256"] != expected_profile_sha256:
        return _terminal_evidence_failure(["block profile digest differs from external profile pin"])
    if record["preregistrationSha256"] != expected_preregistration_sha256:
        return _terminal_evidence_failure(["block preregistration digest differs from external pin"])
    if record["operationInventorySha256"] != expected_inventory_sha256:
        return _terminal_evidence_failure(["block operation inventory digest differs from external pin"])

    try:
        profile = json.loads(profile_raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        return _terminal_evidence_failure(["invalid profile JSON: %s" % error])
    if profile.get("qualificationEligible") is not False or profile.get("formalHostRunAllowed") is not False:
        return _terminal_evidence_failure(["candidate evaluator refuses a promoted profile"])
    if record["protocolCompletionEndpoint"] != profile.get("protocolCompletionEndpoint"):
        return _terminal_evidence_failure(["block protocol endpoint differs from bound profile"])
    if record["timingClaimEndpoint"] != profile.get("timingClaimEndpoint"):
        return _terminal_evidence_failure(["block timing-claim endpoint differs from bound profile"])

    if record["claimId"] != claim.get("claimId"):
        return _terminal_evidence_failure(["block claimId differs from supplied claim"])
    for field in ("operationClassId", "runtimeStratumId", "initiator", "claimMetric"):
        if record[field] != claim.get(field):
            return _terminal_evidence_failure(["block/claim mismatch: %s" % field])

    try:
        rto_ns = _ns(profile["rtoNs"], "profile.rtoNs")
        max_attempts = profile["maxAttempts"]
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or max_attempts != 9:
            raise ValueError("candidate evaluator requires the registered A=9 profile")
        dispatch_bound = _ns(profile["maxRetryDispatchLagNs"], "profile.maxRetryDispatchLagNs")
        semantic_bound = _ns(profile["maxSemanticResponseLatencyNs"],
                             "profile.maxSemanticResponseLatencyNs")
        latch_text = profile.get("maxSemanticToTerminalLatchLatencyNs")
        latch_bound = None if latch_text is None else _ns(
            latch_text, "profile.maxSemanticToTerminalLatchLatencyNs")
        claim_rto = _ns(claim["rtoNs"], "claim.rtoNs")
        claim_dispatch = _ns(claim["maxRetryDispatchLagNs"], "claim.maxRetryDispatchLagNs")
        claim_rmax = _ns(claim["maxSuccessfulResponseLatencyNs"],
                         "claim.maxSuccessfulResponseLatencyNs")
        if claim_rto != rto_ns or claim_dispatch != dispatch_bound:
            raise ValueError("registered claim RTO/D differs from endpoint profile")
    except (KeyError, TypeError, ValueError) as error:
        return _terminal_evidence_failure(["invalid or inconsistent timing parameters: %s" % error])

    def endpoint_bound(endpoint):
        if endpoint == "SEMANTIC_DECISION":
            return semantic_bound
        if endpoint == "TERMINAL_LATCH" and latch_bound is not None:
            return semantic_bound + latch_bound
        return None

    claim_endpoint_bound = endpoint_bound(profile["timingClaimEndpoint"])
    if claim_endpoint_bound is not None and claim_rmax != claim_endpoint_bound:
        return _terminal_evidence_failure(["claim Rmax differs from its selected endpoint profile bound"])

    ledger_check = ledger_verifier.verify_event_ledger_bytes(raw_initiator_ledger)
    if not ledger_check["valid"]:
        return _terminal_evidence_failure(["initiator event ledger invalid: %s" % "; ".join(ledger_check["errors"])])
    try:
        all_rows = [json.loads(line.decode("utf-8")) for line in raw_initiator_ledger[:-1].split(b"\n")]
    except (UnicodeDecodeError, ValueError) as error:
        return _terminal_evidence_failure(["initiator event ledger decode failed: %s" % error])
    operation_id = record["logicalOperationId"]
    operation_rows = [row for row in all_rows if row.get("logicalOperationId") == operation_id]
    if not operation_rows:
        return _terminal_evidence_failure(["logical operation has no initiator ledger rows"])

    initiator_role = record["initiator"] + "_EVENT_LOG"
    refs = _ref_index(record)
    initiator_ref = refs.get(initiator_role)
    if initiator_ref is None:
        return _terminal_evidence_failure(["block lacks its initiator event-ledger source reference"])
    actual_operation_ids = [_event_id(row) for row in operation_rows]
    if initiator_ref["sha256"] != actual_ledger_sha:
        return _terminal_evidence_failure(["initiator source reference digest differs from supplied ledger bytes"])
    if initiator_ref["recordIds"] != actual_operation_ids:
        return _terminal_evidence_failure(["initiator source recordIds do not exactly cover operation ledger rows"])

    identity_fields = ("studyRunId", "attemptOrdinal", "independentBlockId", "runtimeStratumId",
                       "operationClassId", "initiator", "logicalOperationId")
    expected_identity = {field: record[field] for field in identity_fields}
    for row in operation_rows:
        if any(row.get(field) != expected_identity[field] for field in identity_fields):
            return _terminal_evidence_failure(["raw operation event identity differs from block identity"])
    if any(row.get("endpointRole") != record["initiator"] for row in operation_rows):
        return _terminal_evidence_failure(["raw initiator event endpointRole differs from block initiator"])
    if any(row.get("localClockDomainId") != record["initiatorClockDomainId"] for row in operation_rows):
        return _terminal_evidence_failure(["raw local clock domain differs from block clock domain"])

    reducer_profile = {
        "rtoNs": profile["rtoNs"],
        "maxAttempts": max_attempts,
        "maxRetryDispatchLagNs": profile["maxRetryDispatchLagNs"],
        "maxSuccessfulResponseLatencyNs": profile["maxSemanticResponseLatencyNs"],
    }
    reduction = operation_reducer.reduce_operation_ledger(
        raw_initiator_ledger, operation_id, reducer_profile
    )
    if not reduction["evaluable"]:
        return _terminal_evidence_failure(["operation reducer rejected ledger: %s" % "; ".join(reduction["errors"])])
    reduced = reduction["reducedOperation"]
    try:
        operation_start_ns = _ns(record["operationStartMonoNs"], "operationStartMonoNs")
        deadline_ns = _ns(record["operationDeadlineMonoNs"], "operationDeadlineMonoNs")
    except (KeyError, TypeError, ValueError) as error:
        return _terminal_evidence_failure(["invalid operation timing fields: %s" % error])
    expected_deadline = operation_start_ns + max_attempts * rto_ns
    if (str(operation_start_ns) != reduced["operationStartMonoNs"] or
            deadline_ns != expected_deadline or
            str(deadline_ns) != reduced["operationDeadlineMonoNs"]):
        return _terminal_evidence_failure(
            ["block operation start/deadline differs from raw-ledger reduction and start + A*RTO"])
    terminal_rows = [row for row in operation_rows if row["eventType"] == "OPERATION_TERMINAL"]
    if len(terminal_rows) != 1:
        return _terminal_evidence_failure(["logical operation must have exactly one raw OPERATION_TERMINAL row"])
    terminal = terminal_rows[0]
    terminal_ref = record["terminalEvent"]
    terminal_identity = {
        "eventType": terminal["eventType"],
        "eventRecordId": _event_id(terminal),
        "eventSequence": terminal["recordIndex"],
        "terminalEventMonoNs": terminal["eventMonoNs"],
        "terminalState": terminal["terminalState"],
        "terminalSemantic": terminal["terminalSemantic"],
    }
    if terminal_ref != terminal_identity:
        return _terminal_evidence_failure(["terminalEvent reference does not exactly match the raw OPERATION_TERMINAL row"])
    terminal_ns = _ns(terminal["eventMonoNs"], "terminalEvent.eventMonoNs")
    if terminal_ns < deadline_ns:
        terminal_outcome_gate = "PASS_SYNTHETIC_TERMINAL_BEFORE_DEADLINE"
    elif terminal_ns == deadline_ns:
        terminal_outcome_gate = "FAIL_TERMINAL_AT_DEADLINE"
    else:
        terminal_outcome_gate = "FAIL_TERMINAL_AFTER_DEADLINE"

    reduced_sends = reduced["sendAttempts"]
    if len(record["sendAttempts"]) != len(reduced_sends):
        return _terminal_evidence_failure(["block sendAttempts count differs from raw successful sends"])
    peer_ref = refs.get("SERVER_EVENT_LOG" if record["initiator"] == "CLIENT" else "CLIENT_EVENT_LOG")
    peer_ids = set(peer_ref["recordIds"]) if peer_ref is not None else set()
    for index, (block_send, raw_send) in enumerate(zip(record["sendAttempts"], reduced_sends)):
        expected_send = {
            "messageAttempt": raw_send["messageAttempt"],
            "sendtoReturnMonoNs": raw_send["sendtoReturnMonoNs"],
            "initiatorEventRecordId": raw_send["eventRecordId"],
            "initiatorEventSequence": int(raw_send["eventRecordId"].split(":", 1)[0]),
            "requestPayloadSha256": raw_send["requestPayloadSha256"],
        }
        if any(block_send.get(key) != value for key, value in expected_send.items()):
            return _terminal_evidence_failure(["block sendAttempt %s differs from raw successful-send row" % (index + 1)])
        if block_send["peerRequestEventRecordId"] not in peer_ids:
            return _terminal_evidence_failure(["sendAttempt peer request ID is absent from peer source reference"])

    accepted = reduced["acceptedResponse"]
    if terminal["terminalState"] == "COMPLETED":
        if accepted is None or record["acceptedResponse"] is None:
            return _terminal_evidence_failure(["completed raw operation lacks its accepted-response block reference"])
        block_accepted = record["acceptedResponse"]
        expected_accepted = {
            "responseToAttempt": accepted["responseToAttempt"],
            "receiveMonoNs": accepted["receiveMonoNs"],
            "semanticDecisionMonoNs": accepted["semanticDecisionMonoNs"],
            "initiatorEventRecordId": accepted["initiatorEventRecordId"],
            "initiatorEventSequence": int(accepted["initiatorEventRecordId"].split(":", 1)[0]),
            "requestPayloadSha256": accepted["requestPayloadSha256"],
            "responsePayloadSha256": accepted["responsePayloadSha256"],
            "identityMatched": True,
            "semanticValidated": True,
        }
        if any(block_accepted.get(key) != value for key, value in expected_accepted.items()):
            return _terminal_evidence_failure(["acceptedResponse block fields differ from raw receive/semantic row"])
        if block_accepted["peerResponseEventRecordId"] not in peer_ids:
            return _terminal_evidence_failure(["accepted response peer-send ID is absent from peer source reference"])
        if record["terminalEvent"]["terminalEventMonoNs"] < accepted["semanticDecisionMonoNs"]:
            return _terminal_evidence_failure(["terminal latch precedes accepted semantic decision"])
    elif record["acceptedResponse"] is not None:
        return _terminal_evidence_failure(["failed raw operation must not carry an acceptedResponse"])

    if terminal["terminalSemantic"] not in claim.get("allowedTerminalSemantics", []):
        terminal_semantic_violation = True
    else:
        terminal_semantic_violation = False
    if not claim.get("independentBlockIds") or record["independentBlockId"] not in claim["independentBlockIds"]:
        return _terminal_evidence_failure(["independentBlockId is not in the supplied claim plan"])
    minimum_retry = claim.get("minimumRetryTransitions")
    if (not isinstance(minimum_retry, int) or isinstance(minimum_retry, bool) or
            minimum_retry < 0 or minimum_retry > max_attempts - 1):
        return _terminal_evidence_failure(["claim minimumRetryTransitions is outside [0,A-1]"])

    retry_lags = [int(item["retryDispatchLagNs"]) for item in reduced["retryTransitions"]]
    observed_d = max(retry_lags) if retry_lags else None
    observed_transitions = len(retry_lags)
    violations = []
    if observed_d is not None and (observed_d < 0 or observed_d > dispatch_bound):
        violations.append("observed retry dispatch lag exceeded profile bound")
    if observed_transitions < minimum_retry:
        violations.append("observed retry transitions below preregistered minimum")
    if terminal_semantic_violation:
        violations.append("terminal semantic is not allowed by supplied claim")

    protocol_endpoint = profile["protocolCompletionEndpoint"]
    timing_endpoint = profile["timingClaimEndpoint"]
    if terminal["terminalState"] == "COMPLETED":
        send_by_attempt = {item["messageAttempt"]: int(item["sendtoReturnMonoNs"])
                           for item in reduced_sends}
        response_attempt = accepted["responseToAttempt"]
        matched_send_ns = send_by_attempt.get(response_attempt)
        semantic_ns = int(accepted["semanticDecisionMonoNs"])
        latch_ns = int(terminal["eventMonoNs"])
        if matched_send_ns is None:
            return _terminal_evidence_failure(["accepted response references no successful send attempt"])
        cutoff_ns = min(matched_send_ns + rto_ns, deadline_ns)
        semantic_latency = semantic_ns - matched_send_ns
        latch_latency = latch_ns - matched_send_ns
        q_observed = latch_ns - semantic_ns
    else:
        cutoff_ns = None
        semantic_latency = None
        latch_latency = None
        q_observed = None

    protocol_cap = endpoint_bound(protocol_endpoint)
    timing_cap = endpoint_bound(timing_endpoint)
    protocol_latency = (semantic_latency if protocol_endpoint == "SEMANTIC_DECISION" else
                        latch_latency if protocol_endpoint == "TERMINAL_LATCH" else None)
    claim_latency = (semantic_latency if timing_endpoint == "SEMANTIC_DECISION" else
                     latch_latency if timing_endpoint == "TERMINAL_LATCH" else None)
    protocol_mono = (semantic_ns if terminal["terminalState"] == "COMPLETED" and
                     protocol_endpoint == "SEMANTIC_DECISION" else
                     latch_ns if terminal["terminalState"] == "COMPLETED" and
                     protocol_endpoint == "TERMINAL_LATCH" else None)
    claim_mono = (semantic_ns if terminal["terminalState"] == "COMPLETED" and
                  timing_endpoint == "SEMANTIC_DECISION" else
                  latch_ns if terminal["terminalState"] == "COMPLETED" and
                  timing_endpoint == "TERMINAL_LATCH" else None)

    protocol_gate = _gate(protocol_endpoint, protocol_cap, rto_ns, dispatch_bound,
                          observed_d, protocol_latency, protocol_mono, cutoff_ns, minimum_retry,
                          observed_transitions, terminal["terminalState"])
    timing_gate = _gate(timing_endpoint, timing_cap, rto_ns, dispatch_bound,
                        observed_d, claim_latency, claim_mono, cutoff_ns, minimum_retry,
                        observed_transitions, terminal["terminalState"])
    if terminal_semantic_violation:
        if protocol_gate.startswith("PASS"):
            protocol_gate = "FAIL_TERMINAL_SEMANTIC_NOT_ALLOWED"
        if timing_gate.startswith("PASS"):
            timing_gate = "FAIL_TERMINAL_SEMANTIC_NOT_ALLOWED"

    endpoint_aligned = protocol_endpoint == timing_endpoint and protocol_endpoint != "UNRESOLVED_D11"
    status = "DIAGNOSTIC_ONLY_ENDPOINTS_DIFFER" if not endpoint_aligned else "DIAGNOSTIC_ONLY"
    if protocol_gate == "BLOCKED_D11_ENDPOINT_UNRESOLVED":
        status = "DIAGNOSTIC_ONLY_PROTOCOL_ENDPOINT_BLOCKED"
    return {
        "evaluable": True,
        "status": status,
        "errors": [],
        "violations": violations,
        "protocolDeadlineGate": protocol_gate,
        "timingClaimGate": timing_gate,
        "terminalOutcomeDeadlineGate": terminal_outcome_gate,
        "protocolAndClaimEndpointsAligned": endpoint_aligned,
        "metrics": {
            "observedRetryDispatchLagNs": str(observed_d) if observed_d is not None else None,
            "observedRetryTransitions": observed_transitions,
            "minimumRetryTransitions": minimum_retry,
            "semanticResponseLatencyNs": str(semantic_latency) if semantic_latency is not None else None,
            "terminalLatchResponseLatencyNs": str(latch_latency) if latch_latency is not None else None,
            "semanticToTerminalLatchLatencyNs": str(q_observed) if q_observed is not None else None,
            "selectedProtocolCompletionLatencyNs": str(protocol_latency) if protocol_latency is not None else None,
            "selectedTimingClaimLatencyNs": str(claim_latency) if claim_latency is not None else None,
            "strictAttemptOrDeadlineCutoffMonoNs": str(cutoff_ns) if cutoff_ns is not None else None,
            "terminalOutcomeLatencyNs": str(terminal_ns - operation_start_ns),
            "terminalOutcomeDeadlineMarginNs": str(deadline_ns - terminal_ns),
            "terminalOutcomeState": terminal["terminalState"],
            "terminalOutcomeSemantic": terminal["terminalSemantic"],
            "protocolA9ArithmeticMarginNs": str(rto_ns - 8 * dispatch_bound - protocol_cap)
            if protocol_cap is not None else None,
            "timingClaimA9ArithmeticMarginNs": str(rto_ns - 8 * dispatch_bound - timing_cap)
            if timing_cap is not None else None,
        },
        "protocolQualificationEligible": False,
        "registeredClaimBoundToPreregistration": False,
        "manifestBindingVerified": False,
        "rawInitiatorLedgerVerified": True,
        "rawEventContentCrossChecked": True,
        "crossEndpointJoinVerified": False,
        "hostEvidenceQualified": False,
        "formalHostRunAllowed": False,
        "scope": "ONE_BLOCK_ENDPOINT_AWARE_LOCAL_RECOMPUTATION_ONLY; profile/claim pins are inputs, no manifest, peer, PCAP, preregistration approval, runtime sampling audit, or host qualification",
    }
