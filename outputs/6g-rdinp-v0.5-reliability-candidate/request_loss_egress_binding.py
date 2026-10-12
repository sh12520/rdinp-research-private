"""Bind caller-supplied request loss observations to exact candidate egress bytes.

This only joins two synthetic evidence shapes. It cannot authenticate capture
completeness, actual transmission, loss observations, or future hard bounds.
"""

import hashlib
import json

from loss_stream_scope import audit_phase_direction_loss_scope
from negotiation_message import audit_request_attempt_wire_history_bytes
from negotiation_trace_transcript import audit_trace_transcript_attempt_histories_bytes
from roundtrip_reliability import reject_constant, unique_object


def _decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def audit_request_egress_loss_bytes(plan_raw, request_raws, dropped_observations):
    """Join a single phase's ordered request bytes to one loss bit per send."""
    history = audit_request_attempt_wire_history_bytes(plan_raw, request_raws)
    if not history["valid"]:
        raise ValueError("request egress history rejected: " + "; ".join(history["errors"]))
    if (not isinstance(dropped_observations, (list, tuple)) or
            len(dropped_observations) != history["observedRawMessages"] or
            any(type(item) is not bool for item in dropped_observations)):
        raise ValueError("one strict boolean loss observation is required per actual request send")

    messages = [_decode(raw) for raw in request_raws]
    first = messages[0]
    phase_id = first["phaseId"]
    plan = _decode(plan_raw)
    policy = next(item for item in plan["phases"] if item["phaseId"] == phase_id)
    events = [
        {"negotiationId": message["negotiationId"],
         "operationId": message["operationId"],
         "phaseId": message["phaseId"],
         "phasePlanSha256": message["phasePlanSha256"],
         "direction": "REQUEST", "attemptOrdinal": message["messageAttempt"],
         "dropped": dropped}
        for message, dropped in zip(messages, dropped_observations)
    ]
    scoped = audit_phase_direction_loss_scope(
        events, first["negotiationId"], first["operationId"], phase_id,
        "REQUEST", policy["requestLossBurstBound"], plan_raw)
    return dict(scoped, requestEgressBindingVerified=True,
                requestWireSha256=[hashlib.sha256(raw).hexdigest()
                                   for raw in request_raws],
                lossObservationProvenanceVerified=False,
                signatureVerified=False, fullProtocolQualified=False)


def audit_trace_request_loss_histories_bytes(plan_raw, trace_raw, pairs,
                                             histories, dropped_histories):
    """Join four-stage transcript, egress histories and request loss bits.

    The caller still must establish that all supplied observations are genuine
    and complete. Response-direction loss is not checked by this function.
    """
    bound = audit_trace_transcript_attempt_histories_bytes(
        plan_raw, trace_raw, pairs, histories)
    if not bound["valid"]:
        raise ValueError("trace/egress binding rejected: " + "; ".join(bound["errors"]))
    if (not isinstance(dropped_histories, (list, tuple)) or
            len(dropped_histories) != len(histories)):
        raise ValueError("one request loss history is required for each trace phase")

    phase_results = []
    errors = []
    for index, ((_, response_raw), request_raws, drops) in enumerate(
            zip(pairs, histories, dropped_histories)):
        try:
            scoped = audit_request_egress_loss_bytes(plan_raw, request_raws, drops)
        except ValueError as exc:
            errors.append("phase[%d]: %s" % (index, exc))
            continue
        phase_results.append(scoped)
        if response_raw is None:
            continue
        response_to_attempt = _decode(response_raw)["responseToAttempt"]
        delivered_attempts = {
            _decode(raw)["messageAttempt"]
            for raw, dropped in zip(request_raws, drops) if not dropped
        }
        if response_to_attempt not in delivered_attempts:
            errors.append("phase[%d] response refers to a request reported lost" % index)

    valid = not errors
    return {
        "valid": valid, "errors": errors,
        "traceMessageBindingVerified": True,
        "requestEgressLossBindingVerified": valid,
        "responseToDeliveredRequestConsistent": valid,
        "requestLossBoundsHeldInGivenTrace": (
            valid and all(item["phaseDirectionBoundHeldInGivenTrace"]
                          for item in phase_results)),
        "phaseResults": phase_results,
        "captureProvenanceVerified": False,
        "lossObservationProvenanceVerified": False,
        "signatureVerified": False,
        "responseDirectionLossVerified": False,
        "futureLossBoundQualified": False,
        "fullProtocolQualified": False,
    }
