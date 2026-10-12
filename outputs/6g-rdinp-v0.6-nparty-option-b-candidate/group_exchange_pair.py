"""Synthetic-only pairing of one coordinator request and one member response.

The caller supplies bytes; this does not establish their origin, transmission,
authentication, persistence, timing, or completeness of either event stream.
"""

import hashlib
import json
from pathlib import Path

from group_plan import audit_plan
from group_wire import validate_group_message


ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "group-message.schema.json"
WAVES = {"GROUP_PREPARE": ("GROUP_VOTE", "prepareByMember"),
         "GROUP_DECISION": ("GROUP_ACK", "decisionByMember")}


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key: " + key)
        value[key] = item
    return value


def _decode(raw, label):
    if not isinstance(raw, bytes):
        raise ValueError(label + " must be exact bytes")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                           parse_constant=lambda item: (_ for _ in ()).throw(
                               ValueError("invalid JSON constant: " + item)))
    except (UnicodeError, ValueError) as exc:
        raise ValueError(label + " strict JSON decode failed: " + str(exc)) from exc
    if not isinstance(value, dict):
        raise ValueError(label + " must be a JSON object")
    return value


def audit_exchange_pair(plan_raw, request_raw, response_raw, *,
                        coordinator_id, group_id, intent_id, member_id,
                        resource_epoch, requested_resources):
    """Require a valid response to match the exact planned member/wave/attempt.

    Request and response may be supplied from independent logs, but the logs'
    completeness and authenticity remain external obligations.
    """
    result = {"valid": False, "errors": [], "pairCorrelated": False,
              "sourceTransmissionVerified": False,
              "sourceReceptionVerified": False,
              "externalAuthenticationVerified": False,
              "memberDurabilityVerified": False,
              "fullProtocolQualified": False,
              "qualificationStatus": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    try:
        plan = _decode(plan_raw, "plan")
        plan_check = audit_plan(plan)
        if not plan_check["valid"]:
            raise ValueError("group plan invalid: " + "; ".join(plan_check["errors"]))
        if member_id not in plan["members"]:
            raise ValueError("route member is not in the frozen member set")
        request = _decode(request_raw, "request")
        response = _decode(response_raw, "response")
        wave = request.get("messageType")
        if wave not in WAVES:
            raise ValueError("request is not a planned coordinator wave")
        expected_response_type, plan_section = WAVES[wave]
        if response.get("messageType") != expected_response_type:
            raise ValueError("response type does not match request wave")
        if request.get("recipientId") != member_id or request.get("senderId") != coordinator_id:
            raise ValueError("request route does not match coordinator/member")
        if response.get("senderId") != member_id or response.get("recipientId") != coordinator_id:
            raise ValueError("response route does not reverse request route")
        if request.get("attemptOrdinal") != response.get("attemptOrdinal"):
            raise ValueError("response attempt does not match sent request attempt")
        max_attempts = plan[plan_section][member_id]["maxAttempts"]
        bound = {"group_id": group_id, "intent_id": intent_id,
                 "plan_sha256": hashlib.sha256(plan_raw).hexdigest(),
                 "resource_epoch": resource_epoch,
                 "requested_resources": requested_resources,
                 "max_attempts": max_attempts, "schema_path": SCHEMA}
        validate_group_message(request, plan["members"], coordinator_id, **bound)
        expected_digest = request["decisionDigest"] if wave == "GROUP_DECISION" else None
        validate_group_message(response, plan["members"], coordinator_id,
                               expected_decision_digest=expected_digest, **bound)
        result.update(valid=True, pairCorrelated=True,
                      requestType=wave, responseType=expected_response_type,
                      memberId=member_id, attemptOrdinal=request["attemptOrdinal"],
                      planSha256=bound["plan_sha256"],
                      requestBytesSha256=hashlib.sha256(request_raw).hexdigest(),
                      responseBytesSha256=hashlib.sha256(response_raw).hexdigest())
    except (KeyError, TypeError, ValueError) as exc:
        result["errors"].append(str(exc))
    return result
