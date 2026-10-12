"""Local diagnostic for aggregate-vs-eligible message loss scope.

Events are caller-supplied request or generated-response observations. The
function does not establish capture completeness, provenance or real bounds.
"""

import hashlib
import json
import re

from negotiation_phase_plan import validate_plan
from roundtrip_reliability import reject_constant, unique_object


PHASES = ("INTENT_INITIAL", "INTENT_REPLAY", "COMMIT_INITIAL", "COMMIT_REPLAY")
DIRECTIONS = ("REQUEST", "RESPONSE")


def _max_loss_run(events):
    current = maximum = 0
    for event in events:
        current = current + 1 if event["dropped"] else 0
        maximum = max(maximum, current)
    return maximum


def audit_correlated_loss_scope(events, operation_id, bound):
    """Compare a physical aggregate with the correlated operation subsequence."""
    if (not isinstance(events, (list, tuple)) or not events or
            not isinstance(operation_id, str) or not operation_id or
            type(bound) is not int or not 0 <= bound <= 16):
        raise ValueError("invalid message loss-scope diagnostic input")
    for event in events:
        if (not isinstance(event, dict) or set(event) != {"operationId", "dropped"} or
                not isinstance(event["operationId"], str) or
                not event["operationId"] or type(event["dropped"]) is not bool):
            raise ValueError("message event must have exact operationId and dropped fields")
    eligible = [event for event in events if event["operationId"] == operation_id]
    if not eligible:
        raise ValueError("no eligible messages for target operation")
    global_run = _max_loss_run(events)
    eligible_run = _max_loss_run(eligible)
    return {
        "candidateOnly": True,
        "captureProvenanceVerified": False,
        "hostQualified": False,
        "operationId": operation_id,
        "registeredBurstBound": bound,
        "globalMaxConsecutiveLoss": global_run,
        "eligibleMaxConsecutiveLoss": eligible_run,
        "globalBoundHeld": global_run <= bound,
        "eligibleBoundHeld": eligible_run <= bound,
        "eligibleMessageCount": len(eligible),
        "eligibleDeliveredCount": sum(not event["dropped"] for event in eligible),
    }


def audit_phase_direction_loss_scope(events, negotiation_id, operation_id, phase_id,
                                     direction, bound, plan_raw):
    """Audit caller-supplied actual-send entries at exact phase/direction scope.

    Repeated attempt ordinals remain separate sends. This cannot authenticate
    the capture, prove response-to-request correlation, or establish a future
    hard loss bound from a finite trace.
    """
    if (not isinstance(events, (list, tuple)) or not events or
            not isinstance(negotiation_id, str) or not negotiation_id or
            not isinstance(operation_id, str) or not operation_id or
            phase_id not in PHASES or direction not in DIRECTIONS or
            type(bound) is not int or not 0 <= bound <= 16 or
            not isinstance(plan_raw, bytes)):
        raise ValueError("invalid phase-direction loss-scope diagnostic input")
    try:
        plan = json.loads(plan_raw.decode("utf-8"),
                          object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
        plan_errors = validate_plan(plan)
    except (UnicodeError, ValueError, TypeError, KeyError, OverflowError) as error:
        raise ValueError("invalid candidate phase plan") from error
    if plan_errors:
        raise ValueError("invalid candidate phase plan: " + "; ".join(plan_errors))
    plan_sha256 = hashlib.sha256(plan_raw).hexdigest()
    phase = next(item for item in plan["phases"] if item["phaseId"] == phase_id)
    registered_bound = phase["requestLossBurstBound" if direction == "REQUEST"
                             else "responseLossBurstBound"]
    if bound != registered_bound:
        raise ValueError("bound differs from the registered phase-direction plan")
    max_attempts = phase["maxAttempts"]
    required = {"negotiationId", "operationId", "phaseId",
                "phasePlanSha256", "direction", "attemptOrdinal", "dropped"}
    for event in events:
        if (not isinstance(event, dict) or set(event) != required or
                not isinstance(event["negotiationId"], str) or
                not event["negotiationId"] or
                not isinstance(event["operationId"], str) or
                not event["operationId"] or event["phaseId"] not in PHASES or
                not isinstance(event["phasePlanSha256"], str) or
                re.fullmatch(r"[0-9a-f]{64}", event["phasePlanSha256"]) is None or
                event["direction"] not in DIRECTIONS or
                type(event["attemptOrdinal"]) is not int or
                not 1 <= event["attemptOrdinal"] <= 289 or
                type(event["dropped"]) is not bool):
            raise ValueError("event requires exact negotiation, operation, plan, phase, direction, attempt and loss")
    if any(event["phasePlanSha256"] != plan_sha256 for event in events
           if event["negotiationId"] == negotiation_id):
        raise ValueError("target negotiation contains a different phase plan digest")
    direction_stream = [event for event in events if event["direction"] == direction]
    operation_stream = [event for event in direction_stream
                        if event["negotiationId"] == negotiation_id and
                        event["operationId"] == operation_id]
    eligible = [event for event in operation_stream if event["phaseId"] == phase_id]
    if not eligible:
        raise ValueError("no eligible sends for target phase and direction")
    if any(event["attemptOrdinal"] > max_attempts for event in eligible):
        raise ValueError("eligible send exceeds registered phase attempt budget")
    if len(eligible) > max_attempts:
        raise ValueError("eligible actual sends exceed registered phase attempt budget")
    max_run = _max_loss_run(eligible)
    unique_attempts = {event["attemptOrdinal"] for event in eligible}
    return {
        "candidateOnly": True,
        "planTrustVerified": False,
        "planSha256": plan_sha256,
        "captureProvenanceVerified": False,
        "requestResponseCorrelationVerified": False,
        "futureLossBoundQualified": False,
        "hostQualified": False,
        "negotiationId": negotiation_id,
        "operationId": operation_id,
        "phaseId": phase_id,
        "direction": direction,
        "registeredBurstBound": bound,
        "registeredMaxAttempts": max_attempts,
        "aggregateDirectionMaxConsecutiveLoss": _max_loss_run(direction_stream),
        "operationDirectionMaxConsecutiveLoss": _max_loss_run(operation_stream),
        "phaseDirectionMaxConsecutiveLoss": max_run,
        "phaseDirectionBoundHeldInGivenTrace": max_run <= bound,
        "actualSendCount": len(eligible),
        "distinctAttemptCount": len(unique_attempts),
        "additionalSameAttemptSends": len(eligible) - len(unique_attempts),
        "deliveredSendCount": sum(not event["dropped"] for event in eligible),
    }
