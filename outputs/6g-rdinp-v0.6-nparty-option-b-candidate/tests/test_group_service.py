"""Ingress adapter tests proving schema validation and journal writes compose."""

import tempfile
import unittest
from pathlib import Path

from group_journal import GroupJournal
from group_model import member_set_digest
from group_service import GroupAuthorityService
from group_wire import resource_vector_digest, seal_message


MEMBERS = ("agent-a", "agent-b", "agent-c")
REQUESTED = {"cpuMilli": 300, "bandwidthKbps": 600}
PHYSICAL = {"cpuMilli": 1000, "bandwidthKbps": 2000}
COORDINATOR = "resource-authority"


def message(kind, sender, recipient, ordinal, body):
    return seal_message({
        "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
        "canonicalization": "JCS-RFC8785-INT-V1",
        "messageType": kind, "groupId": "service-group", "intentId": "service-intent",
        "memberSetDigest": member_set_digest(MEMBERS), "planSha256": "a" * 64,
        "senderId": sender, "recipientId": recipient,
        "attemptOrdinal": ordinal, "body": body,
    })


class GroupServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "service.sqlite3")
        self.journal = GroupJournal(self.db_path, PHYSICAL)
        self.journal.create_group("service-group", "service-intent", MEMBERS,
                                  REQUESTED, "a" * 64, 1, 0, 500, 1000)
        self.service = GroupAuthorityService(self.journal, COORDINATOR,
                                             "service-group", 9)

    def tearDown(self):
        self.journal.close()
        self.temp.cleanup()

    def vote(self, agent, ordinal=1, value="ACCEPT"):
        return message("GROUP_VOTE", agent, COORDINATOR, ordinal,
                       {"vote": value, "resourceEpoch": 1,
                        "requestedResourcesDigest": resource_vector_digest(REQUESTED)})

    def test_identical_attempt_replay_is_persisted_once(self):
        vote = self.vote("agent-a")
        self.assertEqual("RECORDED", self.service.receive_vote(vote, "agent-a", 10))
        self.assertEqual("IDENTICAL_REPLAY", self.service.receive_vote(vote, "agent-a", 11))
        self.assertEqual(1, self.journal.db.execute(
            "SELECT COUNT(*) FROM message_attempts WHERE group_id='service-group'").fetchone()[0])
        self.assertEqual(1, sum(event["event"] == "VOTE_RECORDED" for event in self.journal.events()))

    def test_same_attempt_content_change_is_journaled_and_group_aborts(self):
        self.assertEqual("RECORDED", self.service.receive_vote(self.vote("agent-a"), "agent-a", 10))
        self.assertEqual("ATTEMPT_CONTENT_CONFLICT",
                         self.service.receive_vote(self.vote("agent-a", value="REJECT"),
                                                   "agent-a", 11))
        self.assertEqual(11, self.journal._group("service-group")[15])
        with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
            self.journal.finalize("service-group", 10)
        for agent in MEMBERS[1:]:
            self.service.receive_vote(self.vote(agent), agent, 12)
        decision = self.journal.finalize("service-group", 20)
        self.assertEqual(("ABORT", "VOTE_CONFLICT"),
                         (decision["outcome"], decision["reason"]))
        self.assertEqual(1, sum(event["event"] == "MESSAGE_ATTEMPT_CONTENT_CONFLICT"
                                for event in self.journal.events()))

    def test_distinct_attempts_keep_one_vote_and_reject_changed_vote(self):
        self.assertEqual("RECORDED", self.service.receive_vote(self.vote("agent-a"), "agent-a", 10))
        self.assertEqual("IDENTICAL_VOTE_NEW_ATTEMPT",
                         self.service.receive_vote(self.vote("agent-a", ordinal=2), "agent-a", 20))
        self.assertEqual("CONFLICT_RECORDED",
                         self.service.receive_vote(self.vote("agent-a", ordinal=3, value="REJECT"),
                                                   "agent-a", 30))
        self.assertEqual("VOTE_CONFLICT", self.journal.finalize("service-group", 40)["reason"])

    def test_authenticated_sender_mismatch_cannot_write_vote(self):
        with self.assertRaisesRegex(ValueError, "authenticated principal"):
            self.service.receive_vote(self.vote("agent-a"), "agent-b", 10)
        self.assertEqual(0, self.journal.db.execute("SELECT COUNT(*) FROM votes").fetchone()[0])
        self.assertEqual(0, self.journal.db.execute("SELECT COUNT(*) FROM message_attempts").fetchone()[0])

    def test_journal_rechecks_digest_even_if_called_below_the_schema_adapter(self):
        tampered = self.vote("agent-a")
        tampered["body"]["vote"] = "REJECT"
        with self.assertRaisesRegex(ValueError, "content digest"):
            self.journal.record_vote_message(tampered, 10)
        self.assertEqual(0, self.journal.db.execute("SELECT COUNT(*) FROM votes").fetchone()[0])
        self.assertEqual(0, self.journal.db.execute("SELECT COUNT(*) FROM message_attempts").fetchone()[0])

    def test_ack_ingress_binds_durable_decision_and_counts_members_once(self):
        for agent in MEMBERS:
            self.service.receive_vote(self.vote(agent), agent, 10)
        self.assertEqual("COMMIT", self.journal.finalize("service-group", 20)["outcome"])
        digest = self.journal.decision_digest_for("service-group")
        first = message("GROUP_ACK", "agent-a", COORDINATOR, 1,
                        {"decisionDigest": digest})
        self.assertFalse(self.service.receive_ack(first, "agent-a"))
        self.assertFalse(self.service.receive_ack(first, "agent-a"))
        self.assertFalse(self.service.receive_ack(
            message("GROUP_ACK", "agent-a", COORDINATOR, 2,
                    {"decisionDigest": digest}), "agent-a"))
        self.assertFalse(self.service.receive_ack(
            message("GROUP_ACK", "agent-b", COORDINATOR, 1,
                    {"decisionDigest": digest}), "agent-b"))
        self.assertTrue(self.service.receive_ack(
            message("GROUP_ACK", "agent-c", COORDINATOR, 1,
                    {"decisionDigest": digest}), "agent-c"))


if __name__ == "__main__":
    unittest.main()
