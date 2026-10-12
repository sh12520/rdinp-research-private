"""Candidate-only accounting for caller-supplied coordinator request bytes.

This is not a capture parser. It cannot prove that the supplied list is the
complete set of actual transmissions, or that a peer received/responded.
"""

import hashlib
import json
from pathlib import Path

from group_plan import audit_plan
from group_wire import validate_group_message


ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "group-message.schema.json"
WAVES = {"GROUP_PREPARE": "prepareByMember",
         "GROUP_DECISION": "decisionByMember"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def _decode(raw):
    if not isinstance(raw, bytes):
        raise ValueError("each egress event must be exact bytes")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(
                              ValueError("invalid JSON constant: " + value)))
    except (UnicodeError, ValueError) as exc:
        raise ValueError("egress message strict JSON decode failed: " + str(exc)) from exc


def audit_group_request_egress(plan_raw, request_bytes, *, coordinator_id,
                               group_id, intent_id, resource_epoch,
                               requested_resources):
    """Count every supplied request datagram, including identical retransmits.

    Per wave/member, first-seen ordinals must be 1,2,...,A without gaps;
    repeated ordinals must use exactly the same bytes. Every physical send
    consumes one slot of that stream's A-attempt budget.
    """
    result = {"valid": False, "errors": [], "requestDatagramsObserved": 0,
              "requestDatagramBudget": None, "wireDatagramBudget": None,
              "completeEgressProvenanceVerified": False,
              "responseEgressVerified": False, "networkDeliveryVerified": False,
              "fullProtocolQualified": False}
    try:
        plan = _decode(plan_raw)
        checked = audit_plan(plan)
        if not checked["valid"]:
            raise ValueError("group timing plan invalid: " + "; ".join(checked["errors"]))
        if not isinstance(request_bytes, (list, tuple)):
            raise ValueError("request_bytes must be an ordered list of exact bytes")
        result["requestDatagramsObserved"] = len(request_bytes)
        plan_sha = hashlib.sha256(plan_raw).hexdigest()
        members = plan["members"]
        budgets = {(wave, member): plan[section][member]["maxAttempts"]
                   for wave, section in WAVES.items() for member in members}
        request_budget = sum(budgets.values())
        result["requestDatagramBudget"] = request_budget
        result["wireDatagramBudget"] = plan["maxWireDatagrams"]
        sent = {key: 0 for key in budgets}
        first_bytes = {key: {} for key in budgets}
        decision_digest = None
        for index, raw in enumerate(request_bytes):
            message = _decode(raw)
            if not isinstance(message, dict):
                raise ValueError("egress[%d] must be a message object" % index)
            wave = message.get("messageType")
            member = message.get("recipientId")
            key = (wave, member)
            if key not in budgets:
                raise ValueError("egress[%d] is not a planned coordinator request" % index)
            validated = validate_group_message(
                message, members, coordinator_id, group_id=group_id,
                intent_id=intent_id, plan_sha256=plan_sha,
                resource_epoch=resource_epoch,
                requested_resources=requested_resources,
                max_attempts=budgets[key], schema_path=SCHEMA)
            ordinal = message["attemptOrdinal"]
            prior = first_bytes[key].get(ordinal)
            if prior is not None and prior != raw:
                raise ValueError("egress[%d] changed exact bytes of an existing attempt" % index)
            if prior is None:
                if ordinal != len(first_bytes[key]) + 1:
                    raise ValueError("egress[%d] has a non-contiguous first attempt" % index)
                first_bytes[key][ordinal] = raw
            if wave == "GROUP_DECISION":
                current = validated["decisionDigest"]
                if decision_digest is not None and current != decision_digest:
                    raise ValueError("egress[%d] changed the immutable group decision" % index)
                decision_digest = current
            sent[key] += 1
            if sent[key] > budgets[key]:
                raise ValueError("egress[%d] exceeds per-member wave datagram budget" % index)
        result["perStreamSent"] = [
            {"wave": wave, "memberId": member, "sent": sent[(wave, member)],
             "budget": budgets[(wave, member)]}
            for wave, member in sorted(budgets)]
        result["valid"] = True
    except (KeyError, TypeError, ValueError) as exc:
        result["errors"].append(str(exc))
    return result
