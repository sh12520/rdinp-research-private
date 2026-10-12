"""Local wire-shape composition test, not an authenticated network run."""

import json
import tempfile
import unittest
from pathlib import Path

from group_journal import GroupJournal
from group_model import _canonical_jcs, member_set_digest
from group_service import GroupAuthorityService
from group_wire import group_decision_digest, seal_message
from jcs_integer_profile import CANONICALIZATION_ID
from member_reply_journal import MemberReplyJournal


MEMBERS = ("agent-a", "agent-b", "agent-c")
COORDINATOR = "resource-authority"
GROUP = "composed-group"
INTENT = "composed-intent"
PLAN = "a" * 64
RESOURCES = {"cpuMilli": 300, "bandwidthKbps": 600}


def envelope(kind, recipient, ordinal, body, decision_digest=None):
    message = {
        "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
        "canonicalization": CANONICALIZATION_ID,
        "messageType": kind, "groupId": GROUP, "intentId": INTENT,
        "memberSetDigest": member_set_digest(MEMBERS), "planSha256": PLAN,
        "senderId": COORDINATOR, "recipientId": recipient,
        "attemptOrdinal": ordinal, "body": body,
    }
    if decision_digest is not None:
        message["decisionDigest"] = decision_digest
    return _canonical_jcs(seal_message(message))


class MemberAuthorityRoundtripTests(unittest.TestCase):
    def test_resource_infeasibility_is_durable_abort_observed_and_acked(self):
        with tempfile.TemporaryDirectory() as folder:
            with GroupJournal(str(Path(folder) / "authority.sqlite3"),
                              {"cpuMilli": 1000, "bandwidthKbps": 2000},
                              admission={"cpuMilli": 100,
                                         "bandwidthKbps": 100}) as authority:
                authority.create_group(GROUP, INTENT, MEMBERS, RESOURCES,
                                       PLAN, 1, 0, 500, 1000)
                service = GroupAuthorityService(authority, COORDINATOR, GROUP, 9)
                for member in MEMBERS:
                    with MemberReplyJournal(
                            str(Path(folder) / (member + ".sqlite3")),
                            members=MEMBERS, member_id=member,
                            coordinator_id=COORDINATOR, group_id=GROUP,
                            intent_id=INTENT, plan_sha256=PLAN,
                            resource_epoch=1, requested_resources=RESOURCES,
                            terminal_deadline_ms=1100,
                            max_attempts=9) as outbox:
                        prepare = envelope(
                            "GROUP_PREPARE", member, 1,
                            {"resourceEpoch": 1,
                             "requestedResources": RESOURCES})
                        vote = outbox.receive(
                            prepare, authenticated_principal=COORDINATOR,
                            signature_verified=True, observed_ms=10,
                            choose_vote=lambda _: "ACCEPT")
                        self.assertEqual("RECORDED", service.receive_vote(
                            json.loads(vote), member, 10))
                decision = authority.finalize(GROUP, 20)
                self.assertEqual(("ABORT", "RESOURCE_INFEASIBLE"),
                                 (decision["outcome"], decision["reason"]))
                digest = authority.decision_digest_for(GROUP)
                for index, member in enumerate(MEMBERS):
                    with MemberReplyJournal(
                            str(Path(folder) / (member + ".sqlite3")),
                            members=MEMBERS, member_id=member,
                            coordinator_id=COORDINATOR, group_id=GROUP,
                            intent_id=INTENT, plan_sha256=PLAN,
                            resource_epoch=1, requested_resources=RESOURCES,
                            terminal_deadline_ms=1100,
                            max_attempts=9) as outbox:
                        message = envelope("GROUP_DECISION", member, 1,
                                           decision, digest)
                        ack = outbox.receive(
                            message, authenticated_principal=COORDINATOR,
                            signature_verified=True, observed_ms=25)
                        self.assertEqual(digest, outbox.inspect()["decisionDigest"])
                        self.assertEqual("TIMELY_ABORT", outbox.inspect()["localState"])
                        self.assertEqual(index == len(MEMBERS) - 1,
                                         service.receive_ack(json.loads(ack), member))
                self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0},
                                 authority.snapshot(20)["used"])
                self.assertEqual([], authority.integrity_errors(20))

    def test_three_members_vote_decide_ack_with_reopen_and_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            authority_path = str(Path(folder) / "authority.sqlite3")
            member_paths = {member: str(Path(folder) / (member + ".sqlite3"))
                            for member in MEMBERS}

            def member_journal(member):
                return MemberReplyJournal(
                    member_paths[member], members=MEMBERS, member_id=member,
                    coordinator_id=COORDINATOR, group_id=GROUP,
                    intent_id=INTENT, plan_sha256=PLAN, resource_epoch=1,
                    requested_resources=RESOURCES,
                    terminal_deadline_ms=1100, max_attempts=9)

            def member_receive(member, wire, choose_vote=None, observed_ms=10):
                with member_journal(member) as outbox:
                    return outbox.receive(
                        wire, authenticated_principal=COORDINATOR,
                        signature_verified=True, observed_ms=observed_ms,
                        choose_vote=choose_vote)

            with GroupJournal(authority_path,
                              {"cpuMilli": 1000, "bandwidthKbps": 2000}) as authority:
                authority.create_group(GROUP, INTENT, MEMBERS, RESOURCES,
                                       PLAN, 1, 0, 500, 1000)
                service = GroupAuthorityService(authority, COORDINATOR, GROUP, 9)
                first_vote_wire = None
                for index, member in enumerate(MEMBERS):
                    prepare_wire = envelope(
                        "GROUP_PREPARE", member, 1,
                        {"resourceEpoch": 1, "requestedResources": RESOURCES})
                    vote_wire = member_receive(member, prepare_wire,
                                               lambda _: "ACCEPT")
                    if member == MEMBERS[0]:
                        first_vote_wire = vote_wire
                    self.assertEqual("RECORDED", service.receive_vote(
                        json.loads(vote_wire), member, 10 + index))

                # The outbox reopens: identical attempt replays bytes; a fresh
                # attempt is correlated but does not choose a different vote.
                repeated = envelope(
                    "GROUP_PREPARE", MEMBERS[0], 1,
                    {"resourceEpoch": 1, "requestedResources": RESOURCES})
                self.assertEqual(first_vote_wire,
                                 member_receive(MEMBERS[0], repeated))
                new_attempt = envelope(
                    "GROUP_PREPARE", MEMBERS[0], 2,
                    {"resourceEpoch": 1, "requestedResources": RESOURCES})
                fresh_vote = json.loads(member_receive(MEMBERS[0], new_attempt))
                self.assertEqual(2, fresh_vote["attemptOrdinal"])
                self.assertEqual("ACCEPT", fresh_vote["body"]["vote"])
                self.assertEqual("IDENTICAL_VOTE_NEW_ATTEMPT",
                                 service.receive_vote(fresh_vote, MEMBERS[0], 13))

                decision = authority.finalize(GROUP, 20)
                self.assertEqual("COMMIT", decision["outcome"])
                decision_digest = authority.decision_digest_for(GROUP)
                self.assertEqual(group_decision_digest(decision), decision_digest)
                first_ack_wire = None
                for index, member in enumerate(MEMBERS):
                    decision_wire = envelope("GROUP_DECISION", member, 1,
                                             decision, decision_digest)
                    ack_wire = member_receive(member, decision_wire)
                    if member == MEMBERS[1]:
                        first_ack_wire = ack_wire
                    self.assertEqual(index == len(MEMBERS) - 1,
                                     service.receive_ack(json.loads(ack_wire), member))

                repeated_decision = envelope("GROUP_DECISION", MEMBERS[1], 1,
                                             decision, decision_digest)
                self.assertEqual(first_ack_wire,
                                 member_receive(MEMBERS[1], repeated_decision))
                self.assertTrue(service.receive_ack(json.loads(first_ack_wire),
                                                    MEMBERS[1]))
                self.assertEqual(RESOURCES, authority.snapshot(20)["used"])
                self.assertEqual([], authority.integrity_errors(20))
                for member in MEMBERS:
                    with member_journal(member) as outbox:
                        state = outbox.inspect()
                        self.assertEqual("ACCEPT", state["vote"])
                        self.assertEqual(decision_digest, state["decisionDigest"])
                        self.assertEqual("TIMELY_COMMIT", state["localState"])
                        self.assertFalse(state["failedClosed"])


if __name__ == "__main__":
    unittest.main()
