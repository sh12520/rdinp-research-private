"""Synthetic request/response loss-stream join for one candidate phase.

Both egress records and all loss observations are caller supplied. A passing
result is only an internal consistency check, never a real link qualification.
"""

from collections import Counter
import hashlib
import json

from loss_stream_scope import audit_phase_direction_loss_scope
from negotiation_message import audit_arrival_response_mapping_bytes
from negotiation_trace_transcript import audit_trace_transcript_attempt_histories_bytes
from request_loss_egress_binding import audit_request_egress_loss_bytes
from roundtrip_reliability import reject_constant, unique_object


def _decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def audit_bidirectional_exchange_loss_bytes(plan_raw, request_raws, request_drops,
                                            arrivals, response_drops):
    """Match actual-send-shaped requests to arrivals and generated responses.

    Network duplication is excluded from this candidate profile: every request
    reported delivered must appear exactly once in the arrival multiset.
    Arrival/response order is the caller-supplied response send order and need
    not match request send order, so ordinary reordering is not rejected.
    """
    request_scope = audit_request_egress_loss_bytes(
        plan_raw, request_raws, request_drops)
    if not isinstance(arrivals, (list, tuple)):
        raise ValueError("arrival mapping must be a sequence")
    if (not isinstance(response_drops, (list, tuple)) or
            len(response_drops) != len(arrivals) or
            any(type(item) is not bool for item in response_drops)):
        raise ValueError("one strict boolean loss observation is required per generated response")

    delivered = Counter(raw for raw, dropped in zip(request_raws, request_drops)
                        if not dropped)
    if arrivals:
        mapped = audit_arrival_response_mapping_bytes(plan_raw, arrivals)
        if not mapped["valid"]:
            raise ValueError("arrival/response mapping rejected: " +
                             "; ".join(mapped["errors"]))
        observed = Counter(entry[0] for entry in arrivals)
    else:
        observed = Counter()
    if observed != delivered:
        raise ValueError("arrivals differ from the exact delivered request multiset")

    first = _decode(request_raws[0])
    phase_id = first["phaseId"]
    policy = next(item for item in _decode(plan_raw)["phases"]
                  if item["phaseId"] == phase_id)
    if arrivals:
        events = []
        response_hashes = []
        for index, (request_raw, replies) in enumerate(arrivals):
            response_raw = replies[0]
            response = _decode(response_raw)
            events.append({
                "negotiationId": response["negotiationId"],
                "operationId": response["operationId"],
                "phaseId": response["phaseId"],
                "phasePlanSha256": response["phasePlanSha256"],
                "direction": "RESPONSE",
                "attemptOrdinal": response["responseToAttempt"],
                "dropped": response_drops[index],
            })
            response_hashes.append(hashlib.sha256(response_raw).hexdigest())
        response_scope = audit_phase_direction_loss_scope(
            events, first["negotiationId"], first["operationId"], phase_id,
            "RESPONSE", policy["responseLossBurstBound"], plan_raw)
        response_bound_held = response_scope["phaseDirectionBoundHeldInGivenTrace"]
    else:
        response_hashes = []
        response_scope = None
        response_bound_held = True  # Vacuous finite-stream result, not delivery.

    observed_datagrams = len(request_raws) + len(arrivals)
    return {
        "valid": True,
        "requestScope": request_scope,
        "responseScope": response_scope,
        "requestBoundHeldInGivenTrace": request_scope["phaseDirectionBoundHeldInGivenTrace"],
        "responseBoundHeldInGivenTrace": response_bound_held,
        "deliveredRequestCount": sum(delivered.values()),
        "generatedResponseCount": len(arrivals),
        "observedLogicalDatagrams": observed_datagrams,
        "withinRegistered2ABudget": observed_datagrams <= 2 * policy["maxAttempts"],
        "responseWireSha256": response_hashes,
        "requestArrivalResponseBindingVerified": True,
        "captureProvenanceVerified": False,
        "lossObservationProvenanceVerified": False,
        "signatureVerified": False,
        "deadlineVerified": False,
        "futureLossBoundQualified": False,
        "fullProtocolQualified": False,
    }


def audit_trace_bidirectional_loss_histories_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories):
    """Join every phase's supplied request/response loss observations to trace."""
    bound = audit_trace_transcript_attempt_histories_bytes(
        plan_raw, trace_raw, pairs, request_histories)
    if not bound["valid"]:
        raise ValueError("trace/egress binding rejected: " + "; ".join(bound["errors"]))
    if any(not isinstance(items, (list, tuple)) or len(items) != len(pairs)
           for items in (request_drop_histories, arrival_histories,
                         response_drop_histories)):
        raise ValueError("one request, arrival and response-loss list is required per phase")

    phase_results = []
    errors = []
    for index, ((_, selected_response_raw), request_raws, request_drops,
                arrivals, response_drops) in enumerate(zip(
                    pairs, request_histories, request_drop_histories,
                    arrival_histories, response_drop_histories)):
        try:
            scoped = audit_bidirectional_exchange_loss_bytes(
                plan_raw, request_raws, request_drops, arrivals, response_drops)
        except ValueError as exc:
            errors.append("phase[%d]: %s" % (index, exc))
            continue
        phase_results.append(scoped)
        if selected_response_raw is not None:
            delivered_responses = [entry[1][0] for entry, dropped in
                                   zip(arrivals, response_drops) if not dropped]
            if selected_response_raw not in delivered_responses:
                errors.append("phase[%d] selected response is not a delivered response send" % index)

    valid = not errors
    return {
        "valid": valid, "errors": errors,
        "traceMessageBindingVerified": True,
        "bidirectionalLossBindingVerified": valid,
        "requestLossBoundsHeldInGivenTrace": (
            valid and all(item["requestBoundHeldInGivenTrace"]
                          for item in phase_results)),
        "responseLossBoundsHeldInGivenTrace": (
            valid and all(item["responseBoundHeldInGivenTrace"]
                          for item in phase_results)),
        "phaseResults": phase_results,
        "captureProvenanceVerified": False,
        "lossObservationProvenanceVerified": False,
        "signatureVerified": False,
        "deadlineIndependentlyVerified": False,
        "futureLossBoundQualified": False,
        "resourceEffectsIndependentlyVerified": False,
        "fullProtocolQualified": False,
    }
