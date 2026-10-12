#!/usr/bin/env python3
"""Bind synthetic terminal/recovery traces to concrete message-pair bytes.

This auditor does not verify signatures, packet delivery, timestamps or actual
resource effects. It closes only the local trace-to-message identity gap,
including a terminal trace whose final COMMIT request has no response bytes.
"""

import json

from negotiation_message import (audit_complete_transcript_bytes,
                                 audit_http_request_route_bytes,
                                 audit_pair_bytes,
                                 audit_request_attempt_wire_history_bytes)
from negotiation_terminal_trace import audit_bytes as audit_trace_bytes
from roundtrip_reliability import reject_constant, unique_object


def _decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def _audit_conflicting_intent_pairs(plan_raw, pairs):
    """Bind two completed, contradictory INTENT exchanges as recovery evidence."""
    result = {"valid": False, "errors": [], "terminal": None,
              "signatureVerified": False, "deadlineVerified": False,
              "resourceEffectsVerified": False, "fullProtocolQualified": False}
    if not isinstance(pairs, (list, tuple)) or len(pairs) != 2:
        result["errors"].append("intent-conflict recovery requires exactly two exchange pairs")
        return result
    messages = []
    for index, pair in enumerate(pairs):
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2 or
                not all(isinstance(raw, bytes) for raw in pair)):
            result["errors"].append("pairs[%d] is not a complete request/response pair" % index)
            return result
        audited = audit_pair_bytes(plan_raw, pair[0], pair[1])
        if not audited["valid"]:
            result["errors"].extend("pairs[%d]: %s" % (index, error)
                                    for error in audited["errors"])
            return result
        messages.append((_decode(pair[0]), _decode(pair[1])))
    requests = [message[0] for message in messages]
    responses = [message[1] for message in messages]
    if [request["phaseId"] for request in requests] != ["INTENT_INITIAL", "INTENT_REPLAY"]:
        result["errors"].append("intent-conflict recovery phase order mismatch")
    first, replay = requests
    for field in ("protocol", "version", "negotiationId", "intentId",
                  "compositionProfileDigest", "phasePlanSha256", "sender", "recipient",
                  "requestId", "operationId", "body"):
        if first[field] != replay[field]:
            result["errors"].append("INTENT replay changed logical request identity or body")
            break
    message_ids = [message["messageId"] for pair in messages for message in pair]
    nonces = [message["signature"]["nonce"] for pair in messages for message in pair]
    if len(set(message_ids)) != len(message_ids) or len(set(nonces)) != len(nonces):
        result["errors"].append("cross-phase messageId or signature nonce reused")
    if responses[0]["body"] == responses[1]["body"]:
        result["errors"].append("intent-conflict recovery requires distinct authoritative decisions")
    if not result["errors"]:
        result["valid"] = True
        result["terminal"] = "RECOVERY_REQUIRED"
    return result


def _audit_unconfirmed_commit_request(plan_raw, pairs):
    """Bind confirmed OFFERs and an outstanding initial or replay COMMIT request."""
    result = {"valid": False, "errors": [], "terminal": None,
              "signatureVerified": False, "deadlineVerified": False,
              "resourceEffectsVerified": False, "fullProtocolQualified": False}
    if not isinstance(pairs, (list, tuple)) or len(pairs) not in (3, 4):
        result["errors"].append("unconfirmed-COMMIT recovery requires an ordered phase prefix and one outstanding request")
        return result
    messages = []
    for index, pair in enumerate(pairs[:-1]):
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2 or
                not all(isinstance(raw, bytes) for raw in pair)):
            result["errors"].append("pairs[%d] is not a complete request/response pair" % index)
            return result
        audited = audit_pair_bytes(plan_raw, pair[0], pair[1])
        if not audited["valid"]:
            result["errors"].extend("pairs[%d]: %s" % (index, error)
                                    for error in audited["errors"])
            return result
        messages.append((_decode(pair[0]), _decode(pair[1])))
    pending = pairs[-1]
    if (not isinstance(pending, (list, tuple)) or len(pending) != 2 or
            not isinstance(pending[0], bytes) or pending[1] is not None):
        result["errors"].append("final recovery evidence must be an outstanding request without a response")
        return result
    try:
        request = _decode(pending[0])
    except (AttributeError, UnicodeError, ValueError) as exc:
        result["errors"].append("outstanding COMMIT request decoding rejected: " + str(exc))
        return result
    if not isinstance(request, dict):
        result["errors"].append("outstanding COMMIT request must be an object")
        return result
    ingress = audit_http_request_route_bytes(
        plan_raw, pending[0], "commits", request.get("negotiationId"),
        request.get("phaseId"))
    if not ingress["valid"]:
        result["errors"].extend("outstanding COMMIT request: " + error
                                for error in ingress["errors"])
        return result
    intent_requests = [message[0] for message in messages]
    intent_responses = [message[1] for message in messages]
    completed_intent_requests = intent_requests[:2]
    completed_intent_responses = intent_responses[:2]
    if len(messages) < 2 or [item["phaseId"] for item in completed_intent_requests] != ["INTENT_INITIAL", "INTENT_REPLAY"]:
        result["errors"].append("unconfirmed-COMMIT recovery intent phase order mismatch")
        return result
    first, replay = completed_intent_requests
    for field in ("protocol", "version", "negotiationId", "intentId",
                  "compositionProfileDigest", "phasePlanSha256", "sender", "recipient",
                  "requestId", "operationId", "body"):
        if first[field] != replay[field]:
            result["errors"].append("INTENT replay changed logical request identity or body")
            break
    if (completed_intent_responses[0]["body"]["status"] != "RESOURCE_OFFER" or
            completed_intent_responses[0]["body"] != completed_intent_responses[1]["body"]):
        result["errors"].append("unconfirmed COMMIT requires one replay-confirmed OFFER")
    offer = completed_intent_responses[0]["body"]
    if len(messages) == 3:
        initial_commit_request = messages[2][0]
        initial_commit_response = messages[2][1]
        if initial_commit_request["phaseId"] != "COMMIT_INITIAL":
            result["errors"].append("completed commit phase must be COMMIT_INITIAL")
        for field in ("protocol", "version", "negotiationId", "intentId",
                      "compositionProfileDigest", "phasePlanSha256", "sender", "recipient"):
            if first[field] != initial_commit_request[field]:
                result["errors"].append("COMMIT request changed cross-phase negotiation identity")
                break
        if (initial_commit_request["requestId"] == first["requestId"] or
                initial_commit_request["operationId"] == first["operationId"]):
            result["errors"].append("COMMIT must use an operation/request identity distinct from INTENT")
        commit_bound_fields = ("reservationId", "resourceEpoch", "fencingToken", "decisionDigest")
        if any(initial_commit_request["body"][field] != offer[field]
               for field in commit_bound_fields):
            result["errors"].append("completed COMMIT request is not bound to replay-confirmed OFFER")
        receipt = initial_commit_response["body"]
        if receipt["status"] != "RESOURCE_COMMITTED":
            result["errors"].append("post-lease COMMIT_NOT_APPLIED is recovery evidence, not an on-time phase pair")
        elif any(receipt[field] != initial_commit_request["body"][request_field]
                 for field, request_field in (("reservationId", "reservationId"),
                                              ("fencingToken", "fencingToken"),
                                              ("decisionDigest", "decisionDigest"))):
            result["errors"].append("completed COMMIT receipt differs from request binding")
        elif receipt.get("acceptedResourceEpoch") != initial_commit_request["body"]["resourceEpoch"]:
            result["errors"].append("COMMIT receipt accepted a different resource epoch")
        for field in ("protocol", "version", "negotiationId", "intentId",
                      "compositionProfileDigest", "phasePlanSha256", "sender", "recipient",
                      "requestId", "operationId", "body"):
            if initial_commit_request[field] != request[field]:
                result["errors"].append("COMMIT replay changed logical request identity or body")
                break
        expected_pending_phase = "COMMIT_REPLAY"
    else:
        for field in ("protocol", "version", "negotiationId", "intentId",
                      "compositionProfileDigest", "phasePlanSha256", "sender", "recipient"):
            if first[field] != request[field]:
                result["errors"].append("COMMIT request changed cross-phase negotiation identity")
                break
        if (request["requestId"] == first["requestId"] or
                request["operationId"] == first["operationId"]):
            result["errors"].append("outstanding request must be the distinct initial COMMIT operation")
        expected_pending_phase = "COMMIT_INITIAL"
    if request["phaseId"] != expected_pending_phase:
        result["errors"].append("outstanding COMMIT request phase does not match the trace prefix")
    bound_fields = ("reservationId", "resourceEpoch", "fencingToken", "decisionDigest")
    if any(request["body"][field] != offer[field] for field in bound_fields):
        result["errors"].append("outstanding COMMIT request is not bound to replay-confirmed OFFER")
    evidence_messages = [message for pair in messages for message in pair] + [request]
    message_ids = [message["messageId"] for message in evidence_messages]
    nonces = [message["signature"]["nonce"] for message in evidence_messages]
    if len(set(message_ids)) != len(message_ids) or len(set(nonces)) != len(nonces):
        result["errors"].append("cross-phase messageId or signature nonce reused")
    if not result["errors"]:
        result["valid"] = True
        result["terminal"] = "RECOVERY_REQUIRED"
    return result


def audit_complete_trace_transcript_bytes(plan_raw, trace_raw, pairs):
    """Check terminal/recovery traces against complete and pending message bytes."""
    result = {"valid": False, "errors": [], "traceMessageBindingVerified": False,
              "signatureVerified": False, "deadlineIndependentlyVerified": False,
              "resourceEffectsIndependentlyVerified": False,
              "fullProtocolQualified": False}
    trace_result = audit_trace_bytes(plan_raw, trace_raw)
    result["errors"].extend("trace: " + error for error in trace_result["errors"])
    if result["errors"]:
        return result
    trace = _decode(trace_raw)
    if trace["terminal"] == "RECOVERY_REQUIRED" and len(trace["phases"]) == 2:
        transcript_result = _audit_conflicting_intent_pairs(plan_raw, pairs)
    elif (trace["terminal"] == "RECOVERY_REQUIRED" and
          len(trace["phases"]) in (3, 4) and
          trace["phases"][-1]["completedAtMs"] is None):
        transcript_result = _audit_unconfirmed_commit_request(plan_raw, pairs)
    else:
        transcript_result = audit_complete_transcript_bytes(plan_raw, pairs)
    result["errors"].extend("transcript: " + error for error in transcript_result["errors"])
    if result["errors"]:
        return result
    if trace["terminal"] != transcript_result["terminal"]:
        result["errors"].append("trace terminal differs from complete transcript")
    if len(trace["phases"]) != len(pairs):
        result["errors"].append("trace phase count differs from complete transcript")
        return result
    for index, ((request_raw, response_raw), phase) in enumerate(zip(pairs, trace["phases"])):
        request = _decode(request_raw)
        if response_raw is None:
            if (phase["phaseId"] != request["phaseId"] or
                    phase["requestAttemptsSent"] < request["messageAttempt"] or
                    phase["completedAtMs"] is not None or
                    phase["responseToAttempt"] is not None or
                    phase["responseDigest"] is not None or
                    phase["resultKind"] is not None or
                    phase["boundDecisionDigest"] != request["body"]["decisionDigest"]):
                result["errors"].append("phases[%d] is not bound to its outstanding COMMIT request" % index)
            continue
        response = _decode(response_raw)
        digest_field = ("decisionDigest" if response["messageType"] == "INTENT_DECISION"
                        else "receiptDigest")
        expected_kind = ("OFFER" if response["body"]["status"] == "RESOURCE_OFFER"
                         else "REJECT" if response["body"]["status"] == "RESOURCE_REJECTED"
                         else "COMMIT_RECEIPT")
        if (phase["phaseId"] != request["phaseId"] or
                phase["responseToAttempt"] != request["messageAttempt"] or
                phase["responseDigest"] != response["body"][digest_field] or
                phase["resultKind"] != expected_kind):
            result["errors"].append("phases[%d] is not bound to its message pair" % index)
        if index >= 2 and phase["boundDecisionDigest"] != request["body"]["decisionDigest"]:
            result["errors"].append("phases[%d] commit binding differs from request" % index)
    result["valid"] = not result["errors"]
    result["traceMessageBindingVerified"] = result["valid"]
    return result


def audit_trace_transcript_attempt_histories_bytes(plan_raw, trace_raw, pairs,
                                                   histories):
    """Join a terminal/recovery trace, its messages, and per-phase egress bytes.

    No supplied history is authenticated as an actual complete endpoint capture.
    """
    errors = []
    result = {"valid": False, "errors": errors, "terminal": None,
              "traceMessageBindingVerified": False,
              "attemptHistoryBindingVerified": False,
              "captureProvenanceVerified": False, "signatureVerified": False,
              "deadlineIndependentlyVerified": False,
              "resourceEffectsIndependentlyVerified": False,
              "fullProtocolQualified": False}
    bound = audit_complete_trace_transcript_bytes(plan_raw, trace_raw, pairs)
    errors.extend("trace/transcript: " + item for item in bound["errors"])
    if errors:
        return result
    result["traceMessageBindingVerified"] = True
    if not isinstance(histories, (list, tuple)) or len(histories) != len(pairs):
        errors.append("one request attempt history is required for each trace phase")
        return result

    trace = _decode(trace_raw)
    seen_message_ids = set()
    seen_nonces = set()
    for index, ((request_raw, response_raw), history, phase) in enumerate(
            zip(pairs, histories, trace["phases"])):
        checked = audit_request_attempt_wire_history_bytes(plan_raw, history)
        errors.extend("histories[%d]: %s" % (index, item)
                      for item in checked["errors"])
        if not checked["valid"]:
            continue
        if request_raw not in history:
            errors.append("histories[%d] omits the exact trace request bytes" % index)
        if response_raw is None and history[-1] != request_raw:
            errors.append("histories[%d] outstanding COMMIT is not final egress bytes" % index)
        if checked["observedRawMessages"] != phase["requestAttemptsSent"]:
            errors.append("histories[%d] request datagram count differs from trace" % index)
        unique_requests = {}
        for raw in history:
            request = _decode(raw)
            unique_requests[request["messageAttempt"]] = request
        messages = list(unique_requests.values())
        if response_raw is not None:
            messages.append(_decode(response_raw))
        for message in messages:
            message_id = message["messageId"]
            nonce = message["signature"]["nonce"]
            if message_id in seen_message_ids or nonce in seen_nonces:
                errors.append("histories[%d] reuses a cross-phase messageId or nonce" % index)
            seen_message_ids.add(message_id)
            seen_nonces.add(nonce)
    if not errors:
        result["valid"] = True
        result["terminal"] = trace["terminal"]
        result["attemptHistoryBindingVerified"] = True
    return result
