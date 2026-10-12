"""Classify caller-supplied V0.5 message bytes into candidate loss streams.

Input order is asserted per direction by the caller, not established by this
module. ``delivered`` is likewise an assertion, not packet-capture evidence.
"""

from collections import Counter

from loss_scope_contract import _parse, audit_loss_scope_contract
from negotiation_message import (VALIDATOR, audit_http_request_route_bytes,
                                 audit_pair_bytes)


REQUEST_TYPES = ("INTENT_REQUEST", "COMMIT_REQUEST")


def _max_loss_run(delivery):
    longest = current = 0
    for delivered in delivery:
        current = 0 if delivered else current + 1
        longest = max(longest, current)
    return longest


def audit_scoped_message_events(plan_raw, contract_raw, events):
    """Check message structure, target identity and response-to-request links.

    Events are ``{"messageRaw": bytes, "delivered": bool}`` in caller-asserted
    egress order within each direction. No completeness, order, loss, origin,
    signature, or physical-network qualification follows from a passing audit.
    """
    result = {
        "valid": False, "errors": [], "callerSuppliedClassificationValid": False,
        "captureProvenanceVerified": False, "egressOrderVerified": False,
        "deliveryVerified": False, "signatureVerified": False,
        "eligibleEgressVerified": False, "responseGenerationCoverageVerified": False,
        "networkDuplicationQualified": False, "hardBoundQualified": False,
        "fullProtocolQualified": False,
        "qualificationStatus": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
    }
    contract_audit = audit_loss_scope_contract(plan_raw, contract_raw)
    if not contract_audit["compatible"]:
        result["errors"] = ["contract: " + error for error in contract_audit["errors"]]
        return result
    if not isinstance(events, (list, tuple)) or not events:
        result["errors"].append("nonempty caller-supplied event sequence required")
        return result

    contract = _parse(contract_raw, "loss-scope contract")
    scopes = {scope["phaseId"]: scope for scope in contract["phaseScopes"]}
    phase_delivery = {phase: {"REQUEST": [], "RESPONSE": []} for phase in scopes}
    global_delivery = {"REQUEST": [], "RESPONSE": []}
    requests = {}
    responses = []
    delivered_request_counts = Counter()
    linked_response_counts = Counter()
    previous_attempt = {phase: 0 for phase in scopes}
    excluded = 0

    for index, event in enumerate(events):
        label = "events[%d]" % index
        if not isinstance(event, dict) or set(event) != {"messageRaw", "delivered"}:
            result["errors"].append(label + " requires exactly messageRaw and delivered")
            continue
        raw, delivered = event["messageRaw"], event["delivered"]
        if not isinstance(raw, bytes) or not isinstance(delivered, bool):
            result["errors"].append(label + " requires raw bytes and boolean delivery")
            continue
        try:
            message = _parse(raw, label + " message")
        except ValueError as exc:
            result["errors"].append(str(exc))
            continue
        violations = list(VALIDATOR.iter_errors(message))
        if violations:
            result["errors"].append(label + " schema: " + violations[0].message)
            continue
        direction = "REQUEST" if message["messageType"] in REQUEST_TYPES else "RESPONSE"
        global_delivery[direction].append(delivered)
        phase = message["phaseId"]
        if message["negotiationId"] != contract["negotiationId"]:
            excluded += 1
            continue
        scope = scopes.get(phase)
        if scope is None:
            result["errors"].append(label + " claims target negotiation with unknown phase")
            continue
        sender = contract["initiatorId"] if direction == "REQUEST" else contract["responderId"]
        recipient = contract["responderId"] if direction == "REQUEST" else contract["initiatorId"]
        expected_type = scope["requestType"] if direction == "REQUEST" else scope["responseType"]
        if (message["operationId"] != scope["operationId"] or
                message["messageType"] != expected_type or
                message["sender"]["agentId"] != sender or
                message["recipient"]["agentId"] != recipient or
                message["phasePlanSha256"] != contract["sourcePhasePlanSha256"]):
            result["errors"].append(label + " target identity/phase/plan mismatch")
            continue
        phase_delivery[phase][direction].append(delivered)
        if direction == "REQUEST":
            family = "intents" if phase.startswith("INTENT_") else "commits"
            ingress = audit_http_request_route_bytes(
                plan_raw, raw, family, contract["negotiationId"], phase)
            if not ingress["valid"]:
                result["errors"].append(label + " request: " + "; ".join(ingress["errors"]))
                continue
            attempt = message["messageAttempt"]
            if attempt not in (previous_attempt[phase], previous_attempt[phase] + 1):
                result["errors"].append(label + " has target attempt gap/regression")
                continue
            previous_attempt[phase] = attempt
            key = (phase, message["messageAttempt"])
            previous = requests.get(key)
            if previous is not None and previous["raw"] != raw:
                result["errors"].append(label + " changes bytes of one target attempt")
                continue
            requests[key] = {"raw": raw, "delivered": delivered or
                             (previous is not None and previous["delivered"])}
            if delivered:
                delivered_request_counts[key] += 1
        else:
            responses.append((label, phase, message["responseToAttempt"], raw))

    for label, phase, attempt, raw in responses:
        request = requests.get((phase, attempt))
        if request is None or not request["delivered"]:
            result["errors"].append(label + " has no supplied delivered target request")
            continue
        pair = audit_pair_bytes(plan_raw, request["raw"], raw)
        if not pair["valid"]:
            result["errors"].append(label + " response link: " + "; ".join(pair["errors"]))
        else:
            linked_response_counts[(phase, attempt)] += 1

    for key, count in linked_response_counts.items():
        if count > delivered_request_counts[key]:
            result["errors"].append(
                "%s attempt %d has more supplied responses than delivered requests" % key)

    result["observedEvents"] = len(events)
    result["excludedOtherTrafficEvents"] = excluded
    result["globalMaximumLossRun"] = {
        direction: _max_loss_run(values) if values else None
        for direction, values in global_delivery.items()
    }
    result["phaseStreams"] = {}
    for phase, directions in phase_delivery.items():
        scope = scopes[phase]
        for direction, values in directions.items():
            if len(values) > scope["maxAttempts"]:
                result["errors"].append(
                    phase + " " + direction + " supplied datagrams exceed maxAttempts")
        summary = {}
        for direction, values in directions.items():
            limit = scope["requestLossBurstBound"] if direction == "REQUEST" else scope["responseLossBurstBound"]
            longest = _max_loss_run(values) if values else None
            summary[direction] = {
                "observedEvents": len(values), "maximumLossRun": longest,
                "candidateBoundHeldOnSuppliedEvents": None if longest is None else longest <= limit,
            }
        result["phaseStreams"][phase] = summary
    result["valid"] = not result["errors"]
    result["callerSuppliedClassificationValid"] = result["valid"]
    return result
