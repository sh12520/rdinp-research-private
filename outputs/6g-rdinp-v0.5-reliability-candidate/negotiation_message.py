#!/usr/bin/env python3
"""Fail-closed structural and raw-byte linkage audit for one synthetic exchange.

This is *not* a signature verifier, clock measurement, or resource oracle.
"""

import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from jcs_integer_profile import canonicalize
from negotiation_phase_plan import validate_plan
from roundtrip_reliability import reject_constant, unique_object


SCHEMA_PATH = Path(__file__).with_name("negotiation-message.schema.json")
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
STABLE_RESPONSE_FIELDS = (
    "protocol", "version", "messageType", "negotiationId", "intentId",
    "requestId", "operationId", "compositionProfileDigest", "phasePlanSha256",
    "sender", "recipient", "body",
)
RESPONSE_DIGESTS = {
    "INTENT_DECISION": ("decisionDigest", b"RDINP-DECISION-V0.5-CANDIDATE\0"),
    "COMMIT_RECEIPT": ("receiptDigest", b"RDINP-RECEIPT-V0.5-CANDIDATE\0"),
}


def _decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def compute_response_digest(response):
    """JCS digest of stable semantic fields, excluding the digest itself."""
    field, domain = RESPONSE_DIGESTS[response["messageType"]]
    preimage = {name: response[name] for name in STABLE_RESPONSE_FIELDS}
    preimage["body"] = dict(response["body"])
    del preimage["body"][field]
    return hashlib.sha256(domain + canonicalize(preimage)).hexdigest()


def audit_http_request_route_bytes(plan_raw, request_raw, route_family,
                                   route_negotiation_id, route_phase_id):
    """Structural ingress gate to run before any resource transaction.

    A passing result is not authorization: the caller must separately verify
    the signature, trust root, nonce and all runtime conditions before effects.
    Route parameters must be unambiguously decoded by the HTTP router first.
    """
    errors = []
    result = {"valid": False, "errors": errors, "routeBindingVerified": False,
              "signatureVerified": False, "safeToApplyResourceEffect": False,
              "fullProtocolQualified": False}
    try:
        plan = _decode(plan_raw)
        request = _decode(request_raw)
    except (UnicodeError, ValueError) as exc:
        errors.append("JSON decoding rejected: " + str(exc))
        return result
    errors.extend("plan: " + item for item in validate_plan(plan))
    errors.extend("request: " + violation.message for violation in
                  VALIDATOR.iter_errors(request))
    if errors:
        return result
    if request["messageType"] not in ("INTENT_REQUEST", "COMMIT_REQUEST"):
        errors.append("HTTP ingress requires a request message, not a response")
        return result
    families = {
        "intents": ("INTENT_INITIAL", "INTENT_REPLAY", "INTENT_REQUEST"),
        "commits": ("COMMIT_INITIAL", "COMMIT_REPLAY", "COMMIT_REQUEST"),
    }
    allowed = families.get(route_family) if isinstance(route_family, str) else None
    if allowed is None or route_phase_id not in allowed[:2] or request["messageType"] != allowed[2]:
        errors.append("HTTP route family/phase does not match message family")
    if (not isinstance(route_negotiation_id, str) or
            route_negotiation_id != request["negotiationId"]):
        errors.append("HTTP route negotiationId does not match signed message")
    if not isinstance(route_phase_id, str) or route_phase_id != request["phaseId"]:
        errors.append("HTTP route phaseId does not match signed message")
    policy = next((item for item in plan["phases"] if item["phaseId"] == request["phaseId"]), None)
    if (policy is None or request["messageType"] != policy["requestType"] or
            request["messageAttempt"] > policy["maxAttempts"]):
        errors.append("request family or attempt exceeds bound phase plan")
    if request["phasePlanSha256"] != hashlib.sha256(plan_raw).hexdigest():
        errors.append("request does not bind exact phase plan bytes")
    if request["sender"]["agentId"] == request["recipient"]["agentId"]:
        errors.append("one agent cannot occupy both negotiation roles")
    try:
        canonicalize(request)
    except ValueError as exc:
        errors.append("request JCS canonicalization rejected: " + str(exc))
    result["valid"] = not errors
    result["routeBindingVerified"] = not errors
    return result


def audit_signed_http_request_bytes(plan_raw, request_raw, route_family,
                                    route_negotiation_id, route_phase_id,
                                    expected_principal, expected_recipient,
                                    expected_kid, public_key_pem):
    """Compose route/shape and restricted ES256/JWS checks for a local vector.

    The caller supplies the key and asserted identity; this cannot qualify a
    production trust store, durable nonce history, endpoint or resource effect.
    """
    result = audit_http_request_route_bytes(
        plan_raw, request_raw, route_family, route_negotiation_id, route_phase_id)
    result["callerIdentityMatched"] = False
    result["noncePersistenceVerified"] = False
    result["trustRootQualified"] = False
    if not result["valid"]:
        return result
    request = _decode(request_raw)
    if (not isinstance(expected_principal, str) or
            not isinstance(expected_recipient, str) or
            request["sender"]["agentId"] != expected_principal or
            request["recipient"]["agentId"] != expected_recipient):
        result["errors"].append("request identity differs from caller-supplied binding")
    else:
        result["callerIdentityMatched"] = True
    if not isinstance(expected_kid, str) or not isinstance(public_key_pem, str):
        result["errors"].append("caller-supplied key binding is invalid")
    if not result["errors"]:
        from security.verify_jws_es256 import verify_es256_jws
        if verify_es256_jws(request_raw, public_key_pem, expected_kid):
            result["signatureVerified"] = True
        else:
            result["errors"].append("restricted ES256/JWS signature verification failed")
    result["valid"] = not result["errors"]
    return result


def audit_pair_bytes(plan_raw, request_raw, response_raw):
    """Check one request/response exchange without claiming transport success."""
    errors = []
    result = {"valid": False, "errors": errors, "signatureVerified": False,
              "responseDigestVerified": False,
              "deadlineVerified": False, "resourceEffectsVerified": False,
              "fullProtocolQualified": False}
    try:
        plan = _decode(plan_raw)
        request = _decode(request_raw)
        response = _decode(response_raw)
    except (UnicodeError, ValueError) as exc:
        errors.append("JSON decoding rejected: " + str(exc))
        return result
    plan_errors = validate_plan(plan)
    if plan_errors:
        errors.extend("plan: " + item for item in plan_errors)
        return result
    for label, item in (("request", request), ("response", response)):
        violations = list(VALIDATOR.iter_errors(item))
        errors.extend(label + ": " + violation.message for violation in violations)
    if errors:
        return result
    if (request["messageType"] not in ("INTENT_REQUEST", "COMMIT_REQUEST") or
            response["messageType"] not in ("INTENT_DECISION", "COMMIT_RECEIPT")):
        errors.append("exchange requires a request followed by a response")
        return result
    try:
        result["responseDigestVerified"] = (
            response["body"][RESPONSE_DIGESTS[response["messageType"]][0]] ==
            compute_response_digest(response))
    except (KeyError, TypeError, ValueError) as exc:
        errors.append("response stable digest cannot be computed: " + str(exc))
    if not result["responseDigestVerified"] and not errors:
        errors.append("response stable decision/receipt digest mismatch")
    phase_id = request["phaseId"]
    policy = next((phase for phase in plan["phases"] if phase["phaseId"] == phase_id), None)
    if policy is None:
        errors.append("request phase is not registered in the bound plan")
        return result
    if request["messageType"] != policy["requestType"] or response["messageType"] != policy["responseType"]:
        errors.append("message family does not match the registered phase")
    if response["phaseId"] != phase_id:
        errors.append("response phase does not match request phase")
    if request["messageAttempt"] > policy["maxAttempts"]:
        errors.append("attempt exceeds bound plan's phase budget")
    if response["responseToAttempt"] != request["messageAttempt"]:
        errors.append("response does not name this request attempt")
    try:
        canonical_request = canonicalize(request)
    except ValueError as exc:
        errors.append("request JCS canonicalization rejected: " + str(exc))
        canonical_request = None
    if (canonical_request is not None and response["requestPayloadSha256"] !=
            hashlib.sha256(canonical_request).hexdigest()):
        errors.append("response requestPayloadSha256 does not bind canonical signed request")
    if request["phasePlanSha256"] != hashlib.sha256(plan_raw).hexdigest():
        errors.append("request does not bind exact phase plan bytes")
    for field in ("protocol", "version", "negotiationId", "intentId", "requestId",
                  "operationId", "compositionProfileDigest", "phasePlanSha256"):
        if request[field] != response[field]:
            errors.append(field + " differs between request and response")
    if request["sender"] != response["recipient"] or request["recipient"] != response["sender"]:
        errors.append("sender/recipient identities are not reversed")
    if request["sender"]["agentId"] == request["recipient"]["agentId"]:
        errors.append("one agent cannot occupy both negotiation roles")
    if request["messageId"] == response["messageId"]:
        errors.append("request and response reused one messageId")
    if request["signature"]["nonce"] == response["signature"]["nonce"]:
        errors.append("request and response reused one signature nonce")
    result["valid"] = not errors
    result["requestSha256"] = hashlib.sha256(canonical_request).hexdigest() if canonical_request else None
    result["phasePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
    return result


def audit_http_binding_bytes(plan_raw, request_raw, response_raw,
                             route_family, route_negotiation_id, route_phase_id):
    """Check decoded HTTP route parameters against an already checked pair.

    The caller must obtain unambiguous decoded parameters from a trusted router.
    This function neither parses URLs nor verifies signatures or transport timing.
    """
    ingress = audit_http_request_route_bytes(
        plan_raw, request_raw, route_family, route_negotiation_id, route_phase_id)
    result = audit_pair_bytes(plan_raw, request_raw, response_raw)
    result["errors"].extend(ingress["errors"])
    result["valid"] = not result["errors"]
    result["httpRouteBindingVerified"] = result["valid"]
    return result


def audit_arrival_response_mapping_bytes(plan_raw, arrivals):
    """Check a caller-supplied single-phase mapping of valid arrivals to replies.

    Each entry is (request_raw, [response_raw]). Repeated arrival entries are
    distinct events even when the request bytes are identical. Neither the
    completeness nor provenance of these events is established here.
    """
    errors = []
    result = {"valid": False, "errors": errors, "observedArrivals": 0,
              "observedResponses": 0, "callerSuppliedMappingValid": False,
              "captureProvenanceVerified": False, "responseEgressVerified": False,
              "signatureVerified": False, "deadlineVerified": False,
              "fullProtocolQualified": False}
    if not isinstance(arrivals, (list, tuple)) or not arrivals:
        errors.append("nonempty caller-supplied arrival sequence required")
        return result
    phase_id = None
    for index, entry in enumerate(arrivals):
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            errors.append("arrivals[%d] must contain request bytes and response list" % index)
            continue
        request_raw, responses = entry
        if not isinstance(request_raw, bytes) or not isinstance(responses, (list, tuple)):
            errors.append("arrivals[%d] must contain raw request bytes and response list" % index)
            continue
        result["observedArrivals"] += 1
        result["observedResponses"] += len(responses)
        if len(responses) != 1:
            errors.append("arrivals[%d] requires exactly one response" % index)
            continue
        if not isinstance(responses[0], bytes):
            errors.append("arrivals[%d] response is not raw bytes" % index)
            continue
        pair = audit_pair_bytes(plan_raw, request_raw, responses[0])
        if not pair["valid"]:
            errors.extend("arrivals[%d]: %s" % (index, item) for item in pair["errors"])
            continue
        request_phase = _decode(request_raw)["phaseId"]
        if phase_id is None:
            phase_id = request_phase
        elif request_phase != phase_id:
            errors.append("arrivals[%d] changes the audited phase" % index)
    try:
        plan = _decode(plan_raw)
        plan_errors = validate_plan(plan)
        errors.extend("plan: " + item for item in plan_errors)
        if not plan_errors and phase_id is not None:
            policy = next(item for item in plan["phases"] if item["phaseId"] == phase_id)
            if result["observedArrivals"] > policy["maxAttempts"]:
                errors.append("arrived request count exceeds bound phase datagram budget")
    except (TypeError, UnicodeError, ValueError, StopIteration) as exc:
        errors.append("phase plan rejected: " + str(exc))
    result["valid"] = not errors
    result["callerSuppliedMappingValid"] = result["valid"]
    return result


def audit_request_attempt_wire_history_bytes(plan_raw, request_raws):
    """Audit a caller-supplied, complete initiator-egress trace for one phase.

    The caller must independently establish capture completeness, ordering and
    provenance. This function checks only the supplied bytes and parsed values;
    it neither verifies signatures nor proves that any packet was transmitted.
    """
    errors = []
    result = {"valid": False, "errors": errors, "observedRawMessages": 0,
              "distinctAttempts": 0, "attemptWireSha256": {},
              "captureProvenanceVerified": False, "signatureVerified": False,
              "fullProtocolQualified": False}
    try:
        plan = _decode(plan_raw)
    except (TypeError, UnicodeError, ValueError) as exc:
        errors.append("phase plan decoding rejected: " + str(exc))
        return result
    errors.extend("plan: " + item for item in validate_plan(plan))
    if errors:
        return result
    if not isinstance(request_raws, (list, tuple)) or not request_raws:
        errors.append("nonempty complete initiator request byte sequence required")
        return result

    plan_sha = hashlib.sha256(plan_raw).hexdigest()
    policies = {phase["phaseId"]: phase for phase in plan["phases"]}
    first_phase = None
    stable_request = None
    attempts = {}
    message_ids = set()
    nonces = set()
    signatures = set()
    previous_attempt = 0
    for index, raw in enumerate(request_raws):
        if not isinstance(raw, bytes):
            errors.append("requests[%d] is not raw bytes" % index)
            continue
        result["observedRawMessages"] += 1
        try:
            request = _decode(raw)
        except (UnicodeError, ValueError) as exc:
            errors.append("requests[%d] decoding rejected: %s" % (index, exc))
            continue
        violations = list(VALIDATOR.iter_errors(request))
        if violations:
            errors.extend("requests[%d]: %s" % (index, item.message)
                          for item in violations)
            continue
        if request["messageType"] not in ("INTENT_REQUEST", "COMMIT_REQUEST"):
            errors.append("requests[%d] is not a request message" % index)
            continue
        phase_id = request["phaseId"]
        policy = policies.get(phase_id)
        if policy is None or request["messageType"] != policy["requestType"]:
            errors.append("requests[%d] does not match a bound request phase" % index)
            continue
        if request["phasePlanSha256"] != plan_sha:
            errors.append("requests[%d] does not bind exact phase plan bytes" % index)
        if request["sender"]["agentId"] == request["recipient"]["agentId"]:
            errors.append("requests[%d] has one agent in both roles" % index)
        if first_phase is None:
            first_phase = phase_id
        elif phase_id != first_phase:
            errors.append("requests[%d] changes the audited phase" % index)
        try:
            stable = canonicalize({name: request[name] for name in STABLE_RESPONSE_FIELDS})
        except ValueError as exc:
            errors.append("requests[%d] stable JCS rejected: %s" % (index, exc))
            continue
        if stable_request is None:
            stable_request = stable
        elif stable != stable_request:
            errors.append("requests[%d] changes stable logical request" % index)

        attempt = request["messageAttempt"]
        if attempt > policy["maxAttempts"]:
            errors.append("requests[%d] exceeds bound phase attempt budget" % index)
        if attempt < previous_attempt:
            errors.append("requests[%d] regresses attempt order" % index)
        previous_attempt = attempt
        if attempt in attempts:
            if raw != attempts[attempt]:
                errors.append("requests[%d] changes raw bytes of one attempt" % index)
            continue
        if attempt != len(attempts) + 1:
            errors.append("requests[%d] leaves a gap in the complete egress trace" % index)
        for label, value, seen in (
                ("messageId", request["messageId"], message_ids),
                ("nonce", request["signature"]["nonce"], nonces),
                ("signature", request["signature"]["value"], signatures)):
            if value in seen:
                errors.append("requests[%d] reuses %s on a new attempt" % (index, label))
            seen.add(value)
        attempts[attempt] = raw
        result["attemptWireSha256"][str(attempt)] = hashlib.sha256(raw).hexdigest()
    result["distinctAttempts"] = len(attempts)
    if (first_phase is not None and result["observedRawMessages"] >
            policies[first_phase]["maxAttempts"]):
        errors.append("request datagrams exceed bound phase attempt budget")
    result["valid"] = not errors
    return result


def audit_complete_transcript_bytes(plan_raw, pairs):
    """Check cross-phase identities and replay semantics of a complete synthetic run.

    `pairs` is a list of (request_raw, response_raw) tuples. Timing, real
    resource effects and cryptographic validity remain deliberately unknown.
    """
    errors = []
    result = {"valid": False, "errors": errors, "terminal": None,
              "signatureVerified": False, "deadlineVerified": False,
              "resourceEffectsVerified": False, "fullProtocolQualified": False}
    if not isinstance(pairs, (list, tuple)) or len(pairs) not in (2, 4):
        errors.append("complete transcript must have two rejected or four committed exchanges")
        return result
    messages = []
    for index, item in enumerate(pairs):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            errors.append("pairs[%d] is not a request/response pair" % index)
            return result
        pair_result = audit_pair_bytes(plan_raw, item[0], item[1])
        if not pair_result["valid"]:
            errors.extend("pairs[%d]: %s" % (index, error) for error in pair_result["errors"])
            return result
        messages.append((_decode(item[0]), _decode(item[1])))
    phase_order = ["INTENT_INITIAL", "INTENT_REPLAY", "COMMIT_INITIAL", "COMMIT_REPLAY"]
    if [request["phaseId"] for request, _ in messages] != phase_order[:len(messages)]:
        errors.append("complete transcript phase order mismatch")
    negotiation_id = messages[0][0]["negotiationId"]
    intent_id = messages[0][0]["intentId"]
    profile_digest = messages[0][0]["compositionProfileDigest"]
    initiator = messages[0][0]["sender"]
    responder = messages[0][0]["recipient"]
    message_ids = []
    nonces = []
    for request, response in messages:
        if (request["negotiationId"] != negotiation_id or request["intentId"] != intent_id or
                request["compositionProfileDigest"] != profile_digest or
                request["sender"] != initiator or request["recipient"] != responder):
            errors.append("cross-phase negotiation, profile or participant identity changed")
        message_ids.extend((request["messageId"], response["messageId"]))
        nonces.extend((request["signature"]["nonce"], response["signature"]["nonce"]))
    if len(set(message_ids)) != len(message_ids) or len(set(nonces)) != len(nonces):
        errors.append("cross-phase messageId or signature nonce reused")
    for first, second, name in ((messages[0][0], messages[1][0], "INTENT"),):
        if (first["requestId"] != second["requestId"] or
                first["operationId"] != second["operationId"] or
                first["body"] != second["body"]):
            errors.append(name + " replay changed logical request identity or body")
    first_decision = messages[0][1]["body"]
    replay_decision = messages[1][1]["body"]
    if first_decision != replay_decision:
        errors.append("INTENT replay changed authoritative decision body")
    if first_decision["status"] == "RESOURCE_REJECTED":
        if len(messages) != 2:
            errors.append("rejected intent must not enter COMMIT")
        if not errors:
            result["terminal"] = "RESOURCE_REJECTED"
    elif first_decision["status"] == "RESOURCE_OFFER":
        if len(messages) != 4:
            errors.append("accepted offer requires two COMMIT exchanges")
        else:
            first_commit, first_receipt = messages[2]
            replay_commit, replay_receipt = messages[3]
            if (first_commit["requestId"] != replay_commit["requestId"] or
                    first_commit["operationId"] != replay_commit["operationId"] or
                    first_commit["body"] != replay_commit["body"]):
                errors.append("COMMIT replay changed logical request identity or body")
            if (first_commit["operationId"] == messages[0][0]["operationId"] or
                    first_commit["requestId"] == messages[0][0]["requestId"]):
                errors.append("COMMIT must have an operation/request identity distinct from INTENT")
            bound_fields = ("reservationId", "resourceEpoch", "fencingToken", "decisionDigest")
            if any(first_commit["body"][field] != first_decision[field] for field in bound_fields):
                errors.append("COMMIT is not bound to replay-confirmed OFFER")
            if first_receipt["body"] != replay_receipt["body"]:
                errors.append("COMMIT replay changed authoritative receipt body")
            receipt_fields = ("reservationId", "fencingToken", "decisionDigest")
            if any(first_receipt["body"][field] != first_commit["body"][field]
                   for field in receipt_fields):
                errors.append("COMMIT receipt does not match requested reservation")
            if first_receipt["body"]["status"] == "COMMIT_NOT_APPLIED":
                if first_receipt["body"]["resourceEpoch"] != first_commit["body"]["resourceEpoch"]:
                    errors.append("non-application receipt names a different resource epoch")
                errors.append("post-lease non-application receipt is recovery evidence, not a timely four-phase terminal")
            else:
                if first_receipt["body"]["acceptedResourceEpoch"] != first_commit["body"]["resourceEpoch"]:
                    errors.append("COMMIT receipt accepted a different resource epoch")
                if not errors:
                    result["terminal"] = "RESOURCE_COMMITTED"
    result["valid"] = not errors
    return result


def audit_complete_transcript_attempt_histories_bytes(plan_raw, pairs, histories):
    """Join terminal message pairs to supplied initiator-egress request bytes.

    This joins two synthetic evidence views; it cannot attest that the caller's
    histories came from a complete or authentic endpoint capture.
    """
    errors = []
    result = {"valid": False, "errors": errors, "terminal": None,
              "attemptHistoryBindingVerified": False,
              "captureProvenanceVerified": False, "signatureVerified": False,
              "fullProtocolQualified": False}
    transcript = audit_complete_transcript_bytes(plan_raw, pairs)
    errors.extend("transcript: " + item for item in transcript["errors"])
    if errors:
        return result
    if not isinstance(histories, (list, tuple)) or len(histories) != len(pairs):
        errors.append("one request attempt history is required for each transcript phase")
        return result
    for index, ((request_raw, _), history) in enumerate(zip(pairs, histories)):
        checked = audit_request_attempt_wire_history_bytes(plan_raw, history)
        errors.extend("histories[%d]: %s" % (index, item)
                      for item in checked["errors"])
        if not checked["valid"]:
            continue
        if request_raw not in history:
            errors.append("histories[%d] omits the exact terminal-pair request bytes" % index)
    if not errors:
        result["valid"] = True
        result["terminal"] = transcript["terminal"]
        result["attemptHistoryBindingVerified"] = True
    return result
