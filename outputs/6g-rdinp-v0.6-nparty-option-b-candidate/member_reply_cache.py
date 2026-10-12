"""Process-local unsigned reply-cache model for the isolated N-party candidate.

Call only after authenticating the request sender. Standalone callers must
persist the semantic vote/decision before constructing a reply. A durable
outbox may instead stage the semantic choice and reply in one transaction,
committing both before any egress. This module does not persist across process
restart, sign messages, or send on a network.
"""

import hashlib
import json
import re
from pathlib import Path

from group_model import _canonical_jcs, member_set_digest
from group_wire import message_digest, validate_group_message


DEFAULT_SCHEMA = Path(__file__).with_name("group-message.schema.json")
REQUEST_TYPES = {"GROUP_PREPARE": "GROUP_VOTE",
                 "GROUP_DECISION": "GROUP_ACK"}
REPLY_TYPES = {value: key for key, value in REQUEST_TYPES.items()}
ID = re.compile(r"[A-Za-z0-9._-]{1,128}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
SEMANTIC_DOMAIN = b"6G-RDINP:MEMBER-REPLY-SEMANTIC:0.6-CANDIDATE\x00"


def _no_duplicate_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _decode_object(raw, label):
    if not isinstance(raw, bytes):
        raise ValueError(label + " must be raw UTF-8 bytes")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"),
                           object_pairs_hook=_no_duplicate_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(label + " must be strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ValueError(label + " must be a JSON object")
    return value


def _semantic_digest(message):
    semantic = {key: value for key, value in message.items()
                if key not in {"attemptOrdinal", "messageDigest"}}
    return hashlib.sha256(SEMANTIC_DOMAIN + _canonical_jcs(semantic)).hexdigest()


def _attempt_key(message):
    if (not isinstance(message.get("messageType"), str) or
            not isinstance(message.get("groupId"), str) or
            not isinstance(message.get("senderId"), str) or
            not isinstance(message.get("recipientId"), str) or
            type(message.get("attemptOrdinal")) is not int or
            message["attemptOrdinal"] < 1):
        raise ValueError("request attempt identity is incomplete")
    if (not ID.fullmatch(message["groupId"]) or
            not ID.fullmatch(message["senderId"]) or
            not ID.fullmatch(message["recipientId"])):
        raise ValueError("request attempt identity is malformed")
    return (message["groupId"], message["messageType"], message["senderId"],
            message["recipientId"], message["attemptOrdinal"])


class MemberReplyCache:
    """Cache deterministic logical replies for PREPARE and DECISION attempts.

    An exact logical replay of one attempt returns the original response bytes.
    A new attempt may get a new correlated envelope, but its semantic request
    and reply must match the first attempt for that operation. Same-attempt
    content collision permanently latches this process-local instance closed.
    """

    def __init__(self, *, members, member_id, coordinator_id, group_id,
                 intent_id, plan_sha256, resource_epoch, requested_resources,
                 max_attempts=289, schema_path=DEFAULT_SCHEMA):
        self.members = list(members)
        self.member_digest = member_set_digest(self.members)
        if (not isinstance(member_id, str) or not ID.fullmatch(member_id) or
                member_id not in self.members or
                not isinstance(coordinator_id, str) or not ID.fullmatch(coordinator_id) or
                not isinstance(group_id, str) or not ID.fullmatch(group_id) or
                not isinstance(intent_id, str) or not ID.fullmatch(intent_id) or
                not isinstance(plan_sha256, str) or not HEX.fullmatch(plan_sha256) or
                type(resource_epoch) is not int or resource_epoch < 1 or
                type(max_attempts) is not int or not 1 <= max_attempts <= 289):
            raise ValueError("invalid fixed member reply-cache binding")
        self.member_id = member_id
        self.coordinator_id = coordinator_id
        self.group_id = group_id
        self.intent_id = intent_id
        self.plan_sha256 = plan_sha256
        self.resource_epoch = resource_epoch
        self.requested_resources = dict(requested_resources)
        self.max_attempts = max_attempts
        self.schema_path = schema_path
        self._attempts = {}
        self._operations = {}
        self.failed_closed = False

    def _validate(self, message, expected_digest=None):
        return validate_group_message(
            message, self.members, self.coordinator_id,
            group_id=self.group_id, intent_id=self.intent_id,
            plan_sha256=self.plan_sha256, resource_epoch=self.resource_epoch,
            requested_resources=self.requested_resources,
            expected_decision_digest=expected_digest,
            max_attempts=self.max_attempts, schema_path=self.schema_path)

    def _latch(self, reason):
        self.failed_closed = True
        raise ValueError(reason)

    def reply_for(self, request_bytes, response_factory):
        """Return canonical unsigned reply bytes for an authenticated request.

        `response_factory(request_object)` must be pure and return canonical
        UTF-8 JSON bytes. The semantic vote/decision must already be durable,
        or be staged with these reply bytes in one transaction that commits
        before egress. Cached bytes cover only the candidate JSON envelope,
        not a signature or transport wrapper; production must persist/rebuild
        and cache the final authenticated wire representation before egress.
        """
        if self.failed_closed:
            raise ValueError("member reply cache already failed closed")
        request = _decode_object(request_bytes, "request")
        request_type = request.get("messageType")
        if request_type not in REQUEST_TYPES:
            raise ValueError("member reply cache accepts PREPARE or DECISION only")
        key = _attempt_key(request)
        content_digest = message_digest(request)
        previous = self._attempts.get(key)
        if previous is not None:
            if content_digest != previous["contentDigest"]:
                self._latch("same messageAttempt has different content")
            if request.get("messageDigest") != content_digest:
                raise ValueError("request message digest mismatch")
            return previous["replyBytes"]

        if (request.get("messageDigest") != content_digest or
                not isinstance(request.get("messageDigest"), str) or
                not HEX.fullmatch(request["messageDigest"])):
            raise ValueError("request message digest mismatch")
        if (request.get("senderId") != self.coordinator_id or
                request.get("recipientId") != self.member_id):
            raise ValueError("request is not addressed from the authority to this member")
        expected_request_digest = (request.get("decisionDigest")
                                   if request_type == "GROUP_DECISION" else None)
        self._validate(request, expected_request_digest)

        operation_key = (request["groupId"], request_type,
                         request["senderId"], request["recipientId"])
        request_semantic = _semantic_digest(request)
        prior_operation = self._operations.get(operation_key)
        if (prior_operation is not None and
                request_semantic != prior_operation["requestSemantic"]):
            self._latch("logical request changed across fresh attempts")

        reply_bytes = response_factory(request)
        reply = _decode_object(reply_bytes, "reply")
        expected_type = REQUEST_TYPES[request_type]
        if (reply.get("messageType") != expected_type or
                reply.get("groupId") != self.group_id or
                reply.get("intentId") != self.intent_id or
                reply.get("memberSetDigest") != self.member_digest or
                reply.get("planSha256") != self.plan_sha256 or
                reply.get("senderId") != self.member_id or
                reply.get("recipientId") != self.coordinator_id or
                reply.get("attemptOrdinal") != request["attemptOrdinal"]):
            self._latch("reply does not correlate to the received request")
        if reply_bytes != _canonical_jcs(reply):
            self._latch("reply bytes are not canonical JSON")
        expected_reply_digest = (request.get("decisionDigest")
                                 if expected_type == "GROUP_ACK" else None)
        try:
            self._validate(reply, expected_reply_digest)
        except (TypeError, ValueError) as exc:
            self._latch("reply failed closed candidate validation: " + str(exc))
        reply_semantic = _semantic_digest(reply)
        if (prior_operation is not None and
                reply_semantic != prior_operation["replySemantic"]):
            self._latch("semantic reply changed across fresh attempts")
        if prior_operation is None:
            self._operations[operation_key] = {
                "requestSemantic": request_semantic,
                "replySemantic": reply_semantic,
            }
        self._attempts[key] = {"contentDigest": content_digest,
                               "replyBytes": reply_bytes}
        return reply_bytes
