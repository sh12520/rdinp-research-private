"""Local coordinator ingress adapter joining closed message checks to journal.

The caller supplies an already authenticated principal. This module does not
perform cryptographic verification, create an HTTP/UDP listener or sign output.
"""

from pathlib import Path

from group_wire import validate_group_message


DEFAULT_SCHEMA = Path(__file__).with_name("group-message.schema.json")


class GroupAuthorityService:
    def __init__(self, journal, coordinator_id, group_id, max_attempts,
                 schema_path=DEFAULT_SCHEMA):
        self.journal = journal
        self.coordinator_id = coordinator_id
        self.group_id = group_id
        self.max_attempts = max_attempts
        self.schema_path = schema_path

    def _validate(self, message, authenticated_principal, expected_decision_digest=None):
        if not isinstance(message, dict) or message.get("senderId") != authenticated_principal:
            raise ValueError("authenticated principal does not match envelope sender")
        binding = self.journal.group_binding(self.group_id)
        if message.get("groupId") != self.group_id:
            raise ValueError("message targets a different group")
        return validate_group_message(
            message, binding["members"], self.coordinator_id,
            group_id=binding["groupId"], intent_id=binding["intentId"],
            plan_sha256=binding["planSha256"], resource_epoch=binding["resourceEpoch"],
            requested_resources=binding["requestedResources"],
            expected_decision_digest=expected_decision_digest,
            max_attempts=self.max_attempts, schema_path=self.schema_path)

    def receive_vote(self, message, authenticated_principal, received_ms):
        result = self._validate(message, authenticated_principal)
        if result["messageType"] != "GROUP_VOTE":
            raise ValueError("coordinator vote endpoint accepts GROUP_VOTE only")
        return self.journal.record_vote_message(message, received_ms)

    def receive_ack(self, message, authenticated_principal):
        expected_digest = self.journal.decision_digest_for(self.group_id)
        if expected_digest is None:
            raise ValueError("ACK received before a durable group decision")
        result = self._validate(message, authenticated_principal, expected_digest)
        if result["messageType"] != "GROUP_ACK":
            raise ValueError("coordinator ACK endpoint accepts GROUP_ACK only")
        return self.journal.acknowledge_message(message)
