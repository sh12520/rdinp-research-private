"""Closed candidate-message checks; authentication remains external/unqualified."""

import copy
import hashlib
import json
import re

from group_model import DECISION_DOMAIN, ID, _canonical_jcs, member_set_digest
from jcs_integer_profile import CANONICALIZATION_ID


MESSAGE_DOMAIN = b"6G-RDINP:GROUP-MESSAGE:0.6-OPTION-B-CANDIDATE\x00"
RESOURCE_DOMAIN = b"6G-RDINP:GROUP-RESOURCE-VECTOR:0.6-OPTION-B-CANDIDATE\x00"
HEX = re.compile(r"[0-9a-f]{64}\Z")
ENVELOPE_FIELDS = {"protocol", "version", "messageType", "groupId", "intentId",
                   "memberSetDigest", "planSha256", "senderId", "recipientId",
                   "attemptOrdinal", "body", "canonicalization", "messageDigest"}


def digest_json(domain, value):
    return hashlib.sha256(domain + _canonical_jcs(value)).hexdigest()


def resource_vector_digest(resources):
    return digest_json(RESOURCE_DOMAIN, resources)


def group_decision_digest(decision):
    return digest_json(DECISION_DOMAIN, decision)


def message_digest(message):
    if not isinstance(message, dict) or "messageDigest" not in message:
        raise ValueError("messageDigest field required")
    preimage = {key: value for key, value in message.items() if key != "messageDigest"}
    return digest_json(MESSAGE_DOMAIN, preimage)


def seal_message(message):
    """Return a copy with a body-bound digest; this does not sign the message."""
    if (not isinstance(message, dict) or "messageDigest" in message or
            message.get("canonicalization") != CANONICALIZATION_ID):
        raise ValueError("unsealed message object required")
    result = copy.deepcopy(message)
    result["messageDigest"] = "0" * 64
    result["messageDigest"] = message_digest(result)
    return result


def _fail(message):
    raise ValueError(message)


def _is_resource_vector(value):
    return (isinstance(value, dict) and set(value) == {"cpuMilli", "bandwidthKbps"} and
            all(type(item) is int and 1 <= item <= 9007199254740991
                for item in value.values()))


def validate_group_message(message, members, coordinator_id, *, group_id,
                           intent_id, plan_sha256, resource_epoch,
                           requested_resources, expected_decision_digest=None,
                           max_attempts=289, schema_path=None):
    """Validate shape and cross-field bindings after external authentication.

    If jsonschema is installed, also validate the closed Draft 2020-12 schema.
    The function never verifies a signature or proves group journal durability.
    """
    frozen_member_digest = member_set_digest(members)
    if not isinstance(coordinator_id, str) or not ID.fullmatch(coordinator_id):
        _fail("invalid coordinator ID")
    if (not isinstance(group_id, str) or not ID.fullmatch(group_id) or
            not isinstance(intent_id, str) or not ID.fullmatch(intent_id) or
            not isinstance(plan_sha256, str) or not HEX.fullmatch(plan_sha256) or
            type(resource_epoch) is not int or resource_epoch < 1 or
            type(max_attempts) is not int or not 1 <= max_attempts <= 289):
        _fail("invalid expected binding or attempt limit")
    if not _is_resource_vector(requested_resources):
        _fail("invalid expected resource vector")
    if not isinstance(message, dict):
        _fail("message object required")
    if (not isinstance(message.get("senderId"), str) or not ID.fullmatch(message["senderId"]) or
            not isinstance(message.get("recipientId"), str) or not ID.fullmatch(message["recipientId"])):
        _fail("invalid sender or recipient ID")

    if schema_path is not None:
        try:
            from jsonschema import Draft202012Validator
        except ImportError as exc:
            raise RuntimeError("jsonschema is required when schema_path is supplied") from exc
        with open(schema_path, "r", encoding="utf-8") as source:
            schema = json.load(source)
        Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema).iter_errors(message))
        if errors:
            _fail("schema invalid: " + errors[0].message)
    else:
        # Even without a schema engine, reject unknown envelope keys.
        allowed = ENVELOPE_FIELDS | {"decisionDigest"}
        if set(message) - allowed:
            _fail("unknown envelope field")

    if (message.get("protocol") != "6G-RDINP" or
            message.get("version") != "0.6-option-b-candidate" or
            message.get("groupId") != group_id or message.get("intentId") != intent_id or
            message.get("memberSetDigest") != frozen_member_digest or
            message.get("planSha256") != plan_sha256):
        _fail("message does not bind expected group/intent/plan")
    if message.get("canonicalization") != CANONICALIZATION_ID:
        _fail("unsupported canonicalization identifier")
    if type(message.get("attemptOrdinal")) is not int or not 1 <= message["attemptOrdinal"] <= max_attempts:
        _fail("attempt ordinal outside frozen phase budget")
    if (not isinstance(message.get("messageDigest"), str) or
            not HEX.fullmatch(message["messageDigest"]) or
            message_digest(message) != message["messageDigest"]):
        _fail("message digest mismatch")
    body = message.get("body")
    if not isinstance(body, dict):
        _fail("message body object required")
    message_type = message.get("messageType")
    sender = message.get("senderId")
    recipient = message.get("recipientId")
    member_ids = set(members)
    if message_type == "GROUP_PREPARE":
        if sender != coordinator_id or recipient not in member_ids or "decisionDigest" in message:
            _fail("invalid PREPARE route")
        if (set(body) != {"resourceEpoch", "requestedResources"} or
                type(body.get("resourceEpoch")) is not int or
                body["resourceEpoch"] != resource_epoch or
                not _is_resource_vector(body.get("requestedResources")) or
                body.get("requestedResources") != requested_resources):
            _fail("PREPARE body binding mismatch")
    elif message_type == "GROUP_VOTE":
        if sender not in member_ids or recipient != coordinator_id or "decisionDigest" in message:
            _fail("invalid VOTE route")
        if (set(body) != {"vote", "resourceEpoch", "requestedResourcesDigest"} or
                not isinstance(body.get("vote"), str) or
                body.get("vote") not in ("ACCEPT", "REJECT") or
                type(body.get("resourceEpoch")) is not int or
                body["resourceEpoch"] < resource_epoch or
                (body["vote"] == "ACCEPT" and body["resourceEpoch"] != resource_epoch) or
                not isinstance(body.get("requestedResourcesDigest"), str) or
                body.get("requestedResourcesDigest") != resource_vector_digest(requested_resources)):
            _fail("VOTE body binding mismatch")
    elif message_type == "GROUP_DECISION":
        if sender != coordinator_id or recipient not in member_ids:
            _fail("invalid DECISION route")
        decision_digest = message.get("decisionDigest")
        if not isinstance(decision_digest, str) or not HEX.fullmatch(decision_digest):
            _fail("decision digest required")
        if (set(body) != {"groupId", "intentId", "memberSetDigest", "planSha256",
                          "resourceEpoch", "requestedResources", "outcome", "reason"} or
                body.get("groupId") != group_id or body.get("intentId") != intent_id or
                body.get("memberSetDigest") != frozen_member_digest or
                body.get("planSha256") != plan_sha256 or
                not _is_resource_vector(body.get("requestedResources")) or
                body.get("requestedResources") != requested_resources or
                type(body.get("resourceEpoch")) is not int or body["resourceEpoch"] < resource_epoch or
                not isinstance(body.get("outcome"), str) or
                body.get("outcome") not in ("COMMIT", "ABORT") or
                (body.get("outcome") == "COMMIT" and body["resourceEpoch"] != resource_epoch) or
                not isinstance(body.get("reason"), str) or body.get("reason") not in {
                    "ALL_ACCEPTED_AND_FEASIBLE", "VOTE_CONFLICT", "MEMBER_REJECTED",
                    "INCOMPLETE_VOTES", "RESOURCE_EPOCH_CHANGED", "RESERVATION_EXPIRED",
                    "RESOURCE_INFEASIBLE"} or
                (body.get("outcome") == "COMMIT" and body.get("reason") != "ALL_ACCEPTED_AND_FEASIBLE") or
                (body.get("outcome") == "ABORT" and body.get("reason") == "ALL_ACCEPTED_AND_FEASIBLE") or
                (body.get("reason") == "RESOURCE_EPOCH_CHANGED" and
                 body["resourceEpoch"] <= resource_epoch)):
            _fail("DECISION body binding mismatch")
        if group_decision_digest(body) != decision_digest:
            _fail("decision digest mismatch")
        if expected_decision_digest is not None and decision_digest != expected_decision_digest:
            _fail("decision does not match the expected immutable decision")
    elif message_type == "GROUP_ACK":
        if sender not in member_ids or recipient != coordinator_id or "decisionDigest" in message:
            _fail("invalid ACK route")
        if (set(body) != {"decisionDigest"} or
                not isinstance(expected_decision_digest, str) or
                body.get("decisionDigest") != expected_decision_digest):
            _fail("ACK does not bind the observed group decision")
    else:
        _fail("unknown group message type")
    return {"valid": True, "messageType": message_type,
            "logicalAttemptKey": [group_id, message_type, sender, recipient,
                                  message["attemptOrdinal"]],
            "decisionDigest": message.get("decisionDigest"),
            "messageDigest": message["messageDigest"]}


class AttemptConflictGuard:
    """Detect same logical attempt reused with different sealed contents."""

    def __init__(self):
        self._digests = {}
        self.failed_closed = False

    def observe(self, validated_message):
        if self.failed_closed:
            raise ValueError("attempt guard already failed closed")
        key = tuple(validated_message["logicalAttemptKey"])
        digest = validated_message["messageDigest"]
        old = self._digests.get(key)
        if old is None:
            self._digests[key] = digest
            return "FIRST_SEEN"
        if old != digest:
            self.failed_closed = True
            raise ValueError("same messageAttempt has different content")
        return "IDENTICAL_REPLAY"
