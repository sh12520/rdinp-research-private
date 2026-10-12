"""Local member-view checks; authenticated input is an explicit assumption."""

import copy
import hashlib
import unittest

from group_model import DECISION_DOMAIN, GroupCoordinatorModel, _canonical_jcs
from member_model import GroupMemberModel


MEMBERS = ("agent-a", "agent-b", "agent-c")
REQUEST = {"cpuMilli": 500, "bandwidthKbps": 1000}


def signed_input(outcome="COMMIT"):
    authority = GroupCoordinatorModel(
        "group-1", "intent-1", MEMBERS, REQUEST,
        {"cpuMilli": 1000, "bandwidthKbps": 2000}, 1, 0, 500, 600, "a" * 64)
    for member in MEMBERS:
        authority.vote(member, "ACCEPT" if outcome == "COMMIT" else "REJECT", 100)
    return authority.finalize(400), authority.decision_digest


def member(member_id="agent-a"):
    return GroupMemberModel(member_id, "group-1", "intent-1", MEMBERS,
                            REQUEST, 1, "a" * 64, 1100)


def rehash(decision):
    return hashlib.sha256(DECISION_DOMAIN + _canonical_jcs(decision)).hexdigest()


class MemberViewTests(unittest.TestCase):
    def test_same_commit_decision_is_timely_for_every_member(self):
        decision, digest = signed_input()
        for member_id in MEMBERS:
            with self.subTest(member_id=member_id):
                view = member(member_id)
                self.assertEqual("TIMELY_COMMIT", view.accept_verified_decision(decision, digest, 1025))
                self.assertEqual("TIMELY_COMMIT", view.accept_verified_decision(decision, digest, 1200))
                self.assertEqual(500, view.authoritative_decision["requestedResources"]["cpuMilli"])

    def test_authoritative_abort_is_not_a_local_timeout(self):
        decision, digest = signed_input("ABORT")
        self.assertEqual("TIMELY_ABORT", member().accept_verified_decision(decision, digest, 1025))
        view = member()
        self.assertEqual("RECOVERY_REQUIRED", view.expire_local_deadline(1100))
        self.assertIsNone(view.authoritative_decision)

    def test_late_commit_is_evidence_but_not_retroactive_timely_success(self):
        decision, digest = signed_input()
        view = member()
        self.assertEqual("RECOVERY_REQUIRED", view.expire_local_deadline(1100))
        self.assertEqual("RECOVERY_REQUIRED", view.accept_verified_decision(decision, digest, 1200))
        self.assertEqual("COMMIT", view.authoritative_decision["outcome"])
        self.assertEqual(digest, view.decision_digest)

    def test_conflicting_authority_decisions_fail_closed_even_after_timely_commit(self):
        decision, digest = signed_input()
        view = member()
        view.accept_verified_decision(decision, digest, 1025)
        conflict = copy.deepcopy(decision)
        conflict["outcome"] = "ABORT"
        conflict["reason"] = "MEMBER_REJECTED"
        with self.assertRaisesRegex(ValueError, "conflicting authority decisions"):
            view.accept_verified_decision(conflict, rehash(conflict), 1030)
        self.assertEqual("INTEGRITY_FAILURE", view.local_state)
        self.assertEqual(500, view.authoritative_decision["requestedResources"]["cpuMilli"])

    def test_body_rehash_cannot_change_frozen_binding_or_type(self):
        decision, digest = signed_input()
        for field, value in (("groupId", "other-group"),
                             ("memberSetDigest", "0" * 64),
                             ("planSha256", "b" * 64),
                             ("resourceEpoch", 2)):
            with self.subTest(field=field):
                changed = copy.deepcopy(decision)
                changed[field] = value
                with self.assertRaisesRegex(ValueError, "bind|epoch"):
                    member().accept_verified_decision(changed, rehash(changed), 1025)
        changed = copy.deepcopy(decision)
        changed["requestedResources"]["cpuMilli"] = True
        with self.assertRaisesRegex(ValueError, "typed"):
            member().accept_verified_decision(changed, rehash(changed), 1025)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            member().accept_verified_decision(decision, "0" * 64, 1025)
        changed = copy.deepcopy(decision)
        changed["unknown"] = 1
        with self.assertRaisesRegex(ValueError, "closed"):
            member().accept_verified_decision(changed, rehash(changed), 1025)

    def test_unregistered_member_or_invalid_reason_cannot_accept_decision(self):
        with self.assertRaisesRegex(ValueError, "member must belong"):
            member("outsider")
        decision, _ = signed_input()
        decision["reason"] = "INCOMPLETE_VOTES"
        with self.assertRaisesRegex(ValueError, "outcome"):
            member().accept_verified_decision(decision, rehash(decision), 1025)
        decision["outcome"] = "ABORT"
        decision["reason"] = "RESOURCE_EPOCH_CHANGED"
        decision["resourceEpoch"] = 1
        with self.assertRaisesRegex(ValueError, "reason or resource epoch"):
            member().accept_verified_decision(decision, rehash(decision), 1025)


if __name__ == "__main__":
    unittest.main()
