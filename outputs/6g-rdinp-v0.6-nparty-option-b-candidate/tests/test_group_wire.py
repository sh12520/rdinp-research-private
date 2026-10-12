"""Closed candidate envelope and cross-message binding tests; no crypto claim."""

import copy
import unittest
from pathlib import Path

from group_model import GroupCoordinatorModel, member_set_digest
from group_wire import (AttemptConflictGuard, group_decision_digest,
                        resource_vector_digest, seal_message,
                        validate_group_message)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "group-message.schema.json"
MEMBERS = ("agent-a", "agent-b", "agent-c")
REQUEST = {"cpuMilli": 500, "bandwidthKbps": 1000}
COORDINATOR = "resource-authority"


def authority_decision():
    authority = GroupCoordinatorModel(
        "group-1", "intent-1", MEMBERS, REQUEST,
        {"cpuMilli": 1000, "bandwidthKbps": 2000}, 1, 0, 500, 600, "a" * 64)
    for agent in MEMBERS:
        authority.vote(agent, "ACCEPT", 100)
    return authority.finalize(400), authority.decision_digest


def envelope(message_type, sender, recipient, ordinal, body, decision_digest=None):
    message = {
        "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
        "canonicalization": "JCS-RFC8785-INT-V1",
        "messageType": message_type, "groupId": "group-1", "intentId": "intent-1",
        "memberSetDigest": member_set_digest(MEMBERS), "planSha256": "a" * 64,
        "senderId": sender, "recipientId": recipient,
        "attemptOrdinal": ordinal, "body": body,
    }
    if decision_digest is not None:
        message["decisionDigest"] = decision_digest
    return seal_message(message)


def validate(message, expected_decision_digest=None, max_attempts=9):
    return validate_group_message(
        message, MEMBERS, COORDINATOR, group_id="group-1", intent_id="intent-1",
        plan_sha256="a" * 64, resource_epoch=1, requested_resources=REQUEST,
        expected_decision_digest=expected_decision_digest,
        max_attempts=max_attempts, schema_path=SCHEMA)


class GroupWireTests(unittest.TestCase):
    def test_prepare_vote_decision_ack_bind_one_group_and_decision(self):
        decision, decision_digest = authority_decision()
        messages = (
            envelope("GROUP_PREPARE", COORDINATOR, "agent-a", 1,
                     {"resourceEpoch": 1, "requestedResources": REQUEST}),
            envelope("GROUP_VOTE", "agent-a", COORDINATOR, 1,
                     {"vote": "ACCEPT", "resourceEpoch": 1,
                      "requestedResourcesDigest": resource_vector_digest(REQUEST)}),
            envelope("GROUP_DECISION", COORDINATOR, "agent-a", 1, decision,
                     decision_digest),
            envelope("GROUP_ACK", "agent-a", COORDINATOR, 1,
                     {"decisionDigest": decision_digest}),
        )
        for item in messages:
            with self.subTest(message_type=item["messageType"]):
                result = validate(item, decision_digest if item["messageType"] == "GROUP_ACK" else None)
                self.assertTrue(result["valid"])
                self.assertEqual(item["messageDigest"], result["messageDigest"])
        self.assertEqual(decision_digest, group_decision_digest(decision))

    def test_decision_body_and_envelope_are_both_bound(self):
        decision, decision_digest = authority_decision()
        message = envelope("GROUP_DECISION", COORDINATOR, "agent-a", 1,
                           decision, decision_digest)
        changed = copy.deepcopy(message)
        changed["body"]["intentId"] = "other-intent"
        changed = seal_message({key: value for key, value in changed.items() if key != "messageDigest"})
        with self.assertRaisesRegex(ValueError, "DECISION body binding"):
            validate(changed)
        changed = copy.deepcopy(message)
        changed["decisionDigest"] = "0" * 64
        changed = seal_message({key: value for key, value in changed.items() if key != "messageDigest"})
        with self.assertRaisesRegex(ValueError, "decision digest mismatch"):
            validate(changed)
        with self.assertRaisesRegex(ValueError, "expected immutable"):
            validate(message, "0" * 64)
        contradictory_abort = copy.deepcopy(decision)
        contradictory_abort["outcome"] = "ABORT"
        contradictory_abort["reason"] = "RESOURCE_EPOCH_CHANGED"
        contradictory_abort["resourceEpoch"] = 1
        invalid = envelope("GROUP_DECISION", COORDINATOR, "agent-a", 1,
                           contradictory_abort,
                           group_decision_digest(contradictory_abort))
        with self.assertRaisesRegex(ValueError, "DECISION body"):
            validate(invalid)

    def test_closed_schema_and_attempt_bound_reject_mutations(self):
        prepare = envelope("GROUP_PREPARE", COORDINATOR, "agent-a", 1,
                           {"resourceEpoch": 1, "requestedResources": REQUEST})
        extra = copy.deepcopy(prepare)
        extra["unauthorized"] = 1
        with self.assertRaisesRegex(ValueError, "schema invalid"):
            validate(extra)
        with self.assertRaisesRegex(ValueError, "attempt ordinal"):
            validate(envelope("GROUP_PREPARE", COORDINATOR, "agent-a", 2,
                              {"resourceEpoch": 1, "requestedResources": REQUEST}),
                     max_attempts=1)
        bool_resource = envelope("GROUP_PREPARE", COORDINATOR, "agent-a", 1,
                                  {"resourceEpoch": 1,
                                   "requestedResources": {"cpuMilli": True,
                                                          "bandwidthKbps": 1000}})
        with self.assertRaisesRegex(ValueError, "schema invalid"):
            validate(bool_resource)

    def test_unknown_canonicalization_profile_is_rejected(self):
        prepare = envelope("GROUP_PREPARE", COORDINATOR, "agent-a", 1,
                           {"resourceEpoch": 1, "requestedResources": REQUEST})
        prepare["canonicalization"] = "UNSUPPORTED-CANON"
        with self.assertRaisesRegex(ValueError, "schema invalid"):
            validate(prepare)

    def test_same_message_attempt_replay_is_idempotent_and_conflict_fails_closed(self):
        body_a = {"vote": "ACCEPT", "resourceEpoch": 1,
                  "requestedResourcesDigest": resource_vector_digest(REQUEST)}
        body_r = {"vote": "REJECT", "resourceEpoch": 1,
                  "requestedResourcesDigest": resource_vector_digest(REQUEST)}
        first = validate(envelope("GROUP_VOTE", "agent-a", COORDINATOR, 1, body_a))
        replay = validate(envelope("GROUP_VOTE", "agent-a", COORDINATOR, 1, body_a))
        conflict = validate(envelope("GROUP_VOTE", "agent-a", COORDINATOR, 1, body_r))
        guard = AttemptConflictGuard()
        self.assertEqual("FIRST_SEEN", guard.observe(first))
        self.assertEqual("IDENTICAL_REPLAY", guard.observe(replay))
        with self.assertRaisesRegex(ValueError, "same messageAttempt"):
            guard.observe(conflict)
        self.assertTrue(guard.failed_closed)
        with self.assertRaisesRegex(ValueError, "already failed closed"):
            guard.observe(replay)

    def test_accept_vote_cannot_claim_a_new_resource_epoch(self):
        changed_epoch = envelope("GROUP_VOTE", "agent-a", COORDINATOR, 1,
                                 {"vote": "ACCEPT", "resourceEpoch": 2,
                                  "requestedResourcesDigest": resource_vector_digest(REQUEST)})
        with self.assertRaisesRegex(ValueError, "VOTE body"):
            validate(changed_epoch)
        rejected = envelope("GROUP_VOTE", "agent-a", COORDINATOR, 1,
                            {"vote": "REJECT", "resourceEpoch": 2,
                             "requestedResourcesDigest": resource_vector_digest(REQUEST)})
        self.assertTrue(validate(rejected)["valid"])

    def test_ack_must_match_authoritative_decision_digest(self):
        _, digest = authority_decision()
        ack = envelope("GROUP_ACK", "agent-a", COORDINATOR, 1,
                       {"decisionDigest": digest})
        self.assertTrue(validate(ack, digest)["valid"])
        with self.assertRaisesRegex(ValueError, "ACK does not bind"):
            validate(ack, "0" * 64)
        with self.assertRaisesRegex(ValueError, "ACK does not bind"):
            validate(ack)


if __name__ == "__main__":
    unittest.main()
