"""Local co-record check for known V0.5 terminal effects.

This joins a validated trace/transcript to one mutable SQLite ledger. It is
neither independent resource observation nor authenticated host evidence.
UNKNOWN/RECOVERY_REQUIRED deliberately cannot be upgraded by this auditor.
"""

import hashlib
import json

from jcs_integer_profile import canonicalize
from negotiation_trace_transcript import audit_complete_trace_transcript_bytes
from resource_ledger import ResourceLedger, STABLE_FIELDS


EFFECT_EVENTS = frozenset((
    "RESERVATION_CREATED", "RESOURCE_REJECTED", "COMMIT_APPLIED",
    "RESERVATION_EXPIRED", "RESERVATION_EXPIRED_ON_BOOT_CHANGE",
    "COMMIT_NOT_APPLIED",
))
EXPECTED = {
    "RESOURCE_COMMITTED": ("CONFIRMED", {"RESERVATION_CREATED": 1, "COMMIT_APPLIED": 1}),
    "RESOURCE_REJECTED": ("REJECTED", {"RESOURCE_REJECTED": 1}),
}


def audit_known_terminal_ledger_binding(plan_raw, trace_raw, pairs, ledger):
    """Require message bytes, hand-entered effects, and local durable rows to agree."""
    result = {"valid": False, "errors": [], "ledgerTraceCoRecordConsistent": False,
              "traceMessageBindingVerified": False,
              "resourceEffectsIndependentlyVerified": False,
              "signatureVerified": False, "hostEvidenceQualified": False,
              "fullProtocolQualified": False}
    if not isinstance(ledger, ResourceLedger):
        result["errors"].append("ledger must be a ResourceLedger instance")
        return result
    binding = audit_complete_trace_transcript_bytes(plan_raw, trace_raw, pairs)
    if not binding["valid"]:
        result["errors"].extend("trace/transcript: " + error for error in binding["errors"])
        return result
    result["traceMessageBindingVerified"] = True
    trace = json.loads(trace_raw)
    terminal = trace["terminal"]
    if terminal not in EXPECTED:
        result["errors"].append("only known committed/rejected terminals support co-record comparison")
        return result
    request = json.loads(pairs[0][0])
    neg_id, intent_id = request["negotiationId"], request["intentId"]
    if (ledger.plan_sha256 != hashlib.sha256(plan_raw).hexdigest() or
            ledger.profile_digest != request["compositionProfileDigest"] or
            ledger.responder_id != request["recipient"]["agentId"]):
        result["errors"].append("ledger plan/profile/responder identity differs from transcript")
        return result
    invariant = ledger.inspect_invariants()
    if not invariant["valid"]:
        result["errors"].extend("ledger invariant: " + error for error in invariant["errors"])
        return result
    with ledger._transaction():  # Candidate-only, atomic read of this ledger's co-records.
        row = ledger.db.execute(
            "SELECT intent_id,initiator_id,status,cpu,bw,reservation_id,fencing_token,"
            "reserved_epoch,lease_until_ns,decision_body,receipt_body,decision_context,"
            "initial_decision_digest,receipt_context FROM negotiations WHERE neg_id=?",
            (neg_id,)).fetchone()
        events = ledger.db.execute(
            "SELECT event,details FROM audit WHERE neg_id=? ORDER BY seq", (neg_id,)).fetchall()
        attempts = ledger.db.execute(
            "SELECT phase_id,message_attempt,signed_object_sha256,message_id,nonce "
            "FROM request_attempts WHERE neg_id=?", (neg_id,)).fetchall()
    if row is None:
        result["errors"].append("no durable negotiation row for transcript identity")
        return result
    (stored_intent, initiator, status, cpu, bw, reservation_id, token,
     epoch, lease_until, decision_raw, receipt_raw, decision_context_raw,
     decision_digest, receipt_context_raw) = row
    expected_status, expected_events = EXPECTED[terminal]
    if (stored_intent, initiator, status) != (
            intent_id, request["sender"]["agentId"], expected_status):
        result["errors"].append("durable negotiation identity/status differs from terminal")
    first_response = json.loads(pairs[0][1])
    try:
        decision = json.loads(decision_raw)
        decision_context = json.loads(decision_context_raw)
        receipt = json.loads(receipt_raw) if receipt_raw is not None else None
        receipt_context = (json.loads(receipt_context_raw)
                           if receipt_context_raw is not None else None)
        decoded_events = [(event, json.loads(raw)) for event, raw in events]
    except (TypeError, ValueError) as exc:
        result["errors"].append("durable co-record cannot be decoded: " + str(exc))
        return result
    if (not isinstance(decision, dict) or
            decision != first_response["body"] or
            decision_digest != decision.get("decisionDigest") or
            decision_context !=
            {key: first_response[key] for key in STABLE_FIELDS if key != "body"}):
        result["errors"].append("durable decision body/context differs from transcript")
    if terminal == "RESOURCE_COMMITTED":
        commit_response = json.loads(pairs[2][1])
        if (receipt != commit_response["body"] or
                receipt_context !=
                {key: commit_response[key] for key in STABLE_FIELDS if key != "body"}):
            result["errors"].append("durable receipt body/context differs from transcript")
        if not (cpu > 0 and bw > 0 and reservation_id and token and epoch and lease_until):
            result["errors"].append("confirmed allocation lacks resource/lease identity")
    elif (cpu != 0 or bw != 0 or reservation_id is not None or
          receipt_raw is not None or receipt_context_raw is not None):
        result["errors"].append("rejected row contains reservation or receipt effects")
    actual_attempts = {
        (phase, number): (digest, message_id, nonce)
        for phase, number, digest, message_id, nonce in attempts
    }
    expected_attempts = {}
    for request_raw, _ in pairs:
        item = json.loads(request_raw)
        expected_attempts[(item["phaseId"], item["messageAttempt"])] = (
            hashlib.sha256(canonicalize(item)).hexdigest(), item["messageId"],
            item["signature"]["nonce"])
    if any(actual_attempts.get(key) != value
           for key, value in expected_attempts.items()):
        result["errors"].append("durable selected request attempts differ from transcript bytes")
    counts = {}
    details = {}
    for event, event_details in decoded_events:
        if event in EFFECT_EVENTS:
            counts[event] = counts.get(event, 0) + 1
            details[event] = event_details
    if counts != expected_events:
        result["errors"].append("durable resource event multiset differs from terminal")
    if terminal == "RESOURCE_COMMITTED" and counts == expected_events:
        if (details["RESERVATION_CREATED"] != {
                "cpuMilli": cpu, "bandwidthKbps": bw,
                "leaseUntilServerNs": lease_until, "epoch": epoch} or
                details["COMMIT_APPLIED"] != {
                    "reservationId": reservation_id, "fencingToken": token}):
            result["errors"].append("durable effect event details differ from allocation")
    if terminal == "RESOURCE_REJECTED" and counts == expected_events:
        if details["RESOURCE_REJECTED"] != {
                "reason": decision.get("reason") if isinstance(decision, dict) else None}:
            result["errors"].append("durable rejection event differs from decision")
    result["valid"] = not result["errors"]
    result["ledgerTraceCoRecordConsistent"] = result["valid"]
    return result
