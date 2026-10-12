"""Local N-party model checks; no signatures, network or host timing evidence."""

import copy
import itertools
import json
import unittest
from pathlib import Path

from group_model import MAX_SAFE, GroupCoordinatorModel, member_set_digest
from group_plan import audit_plan

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "example-b2-three-member-plan.json").read_text(encoding="utf-8"))
MEMBERS = ("agent-a", "agent-b", "agent-c")


def model(capacity=None, lease=600, created=0, cutoff=500):
    return GroupCoordinatorModel("group-1", "intent-1", MEMBERS,
                                 {"cpuMilli": 500, "bandwidthKbps": 1000},
                                 capacity or {"cpuMilli": 1000, "bandwidthKbps": 2000},
                                 1, created, cutoff, lease, "a" * 64)


class GroupCandidateTests(unittest.TestCase):
    def test_three_member_b2_plan_has_explicit_bounds(self):
        result = audit_plan(PLAN)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["qualified"])
        self.assertEqual(3, result["memberCount"])
        self.assertEqual(475, result["prepareGuardMs"])
        self.assertEqual(1025, result["terminalGuardMs"])
        self.assertEqual(108, result["maxWireDatagrams"])

    def test_all_three_vote_vectors_and_arrival_orders_have_one_group_decision(self):
        observed = 0
        for values in itertools.product(("ACCEPT", "REJECT"), repeat=3):
            for order in itertools.permutations(MEMBERS):
                with self.subTest(values=values, order=order):
                    instance = model()
                    votes = dict(zip(MEMBERS, values))
                    for member in order:
                        self.assertEqual(votes[member], instance.vote(member, votes[member], 100))
                    decision = instance.finalize(400)
                    expected = "COMMIT" if all(value == "ACCEPT" for value in values) else "ABORT"
                    self.assertEqual(expected, decision["outcome"])
                    self.assertEqual(1 if expected == "COMMIT" else 0, instance.commit_effects)
                    digest = instance.decision_digest
                    self.assertEqual(decision, instance.finalize(450))
                    for member in MEMBERS:
                        instance.acknowledge(member, digest)
                    self.assertTrue(instance.all_acked())
                    self.assertEqual(digest, instance.decision_digest)
                    observed += 1
        self.assertEqual(48, observed)

    def test_cutoff_without_all_votes_aborts_without_resource_effect(self):
        instance = model()
        instance.vote("agent-a", "ACCEPT", 100)
        self.assertIsNone(instance.finalize(400))
        decision = instance.finalize(500)
        self.assertEqual(("ABORT", "INCOMPLETE_VOTES"),
                         (decision["outcome"], decision["reason"]))
        self.assertEqual(0, instance.commit_effects)
        with self.assertRaises(ValueError):
            instance.vote("agent-b", "ACCEPT", 200)

    def test_vote_at_or_after_exclusive_cutoff_is_late(self):
        for received_ms in (500, 501):
            with self.subTest(received_ms=received_ms):
                instance = model()
                instance.vote("agent-a", "ACCEPT", 499)
                instance.vote("agent-b", "ACCEPT", 499)
                instance.vote("agent-c", "ACCEPT", received_ms)
                decision = instance.finalize(max(500, received_ms))
                self.assertEqual(("ABORT", "INCOMPLETE_VOTES"),
                                 (decision["outcome"], decision["reason"]))
                self.assertEqual(0, instance.commit_effects)

    def test_timely_votes_may_finalize_after_cutoff_and_replay_keeps_first_time(self):
        instance = model()
        for member in MEMBERS:
            instance.vote(member, "ACCEPT", 499)
        # A retransmitted identical vote must not overwrite its first receive time.
        self.assertEqual("ACCEPT", instance.vote("agent-a", "ACCEPT", 501))
        decision = instance.finalize(550)
        self.assertEqual(("COMMIT", "ALL_ACCEPTED_AND_FEASIBLE"),
                         (decision["outcome"], decision["reason"]))
        self.assertEqual(1, instance.commit_effects)

    def test_group_timestamps_share_a_closed_monotonic_domain(self):
        instance = model(created=10)
        with self.assertRaisesRegex(ValueError, "precedes group creation"):
            instance.vote("agent-a", "ACCEPT", 9)
        with self.assertRaisesRegex(ValueError, "precedes group creation"):
            instance.finalize(9)
        for member, received_ms in zip(MEMBERS, (20, 30, 40)):
            instance.vote(member, "ACCEPT", received_ms)
        with self.assertRaisesRegex(ValueError, "precedes a recorded vote"):
            instance.finalize(39)
        self.assertEqual("COMMIT", instance.finalize(40)["outcome"])
        with self.assertRaisesRegex(ValueError, "time contract"):
            model(created=True)
        with self.assertRaisesRegex(ValueError, "time contract"):
            model(created=10, cutoff=10)
        with self.assertRaisesRegex(ValueError, "time contract"):
            model(created=10, cutoff=20, lease=20)

    def test_epoch_change_or_lease_expiry_aborts_before_commit(self):
        changed = model()
        for member in MEMBERS:
            changed.vote(member, "ACCEPT", 100)
        changed.update_admission(2, {"cpuMilli": 400, "bandwidthKbps": 2000})
        self.assertEqual("RESOURCE_EPOCH_CHANGED", changed.finalize(400)["reason"])
        self.assertEqual(0, changed.commit_effects)
        expired = model(lease=600)
        for member in MEMBERS:
            expired.vote(member, "ACCEPT", 100)
        self.assertEqual("RESERVATION_EXPIRED", expired.finalize(600)["reason"])
        self.assertEqual(0, expired.commit_effects)

    def test_admission_epoch_cannot_escape_jcs_safe_integer_domain(self):
        instance = GroupCoordinatorModel(
            "group-1", "intent-1", MEMBERS,
            {"cpuMilli": 500, "bandwidthKbps": 1000},
            {"cpuMilli": 1000, "bandwidthKbps": 2000},
            MAX_SAFE - 1, 0, 500, 600, "a" * 64)
        instance.update_admission(MAX_SAFE,
                                  {"cpuMilli": 400, "bandwidthKbps": 2000})
        original_admission = copy.deepcopy(instance.admission)
        with self.assertRaisesRegex(ValueError, "safe integer range"):
            instance.update_admission(MAX_SAFE + 1,
                                      {"cpuMilli": 300, "bandwidthKbps": 2000})
        self.assertEqual(MAX_SAFE, instance.current_epoch)
        self.assertEqual(original_admission, instance.admission)

    def test_commit_is_never_rolled_back_when_one_decision_ack_is_missing(self):
        instance = model()
        for member in MEMBERS:
            instance.vote(member, "ACCEPT", 100)
        decision = instance.finalize(400)
        digest = instance.decision_digest
        instance.acknowledge("agent-a", digest)
        instance.acknowledge("agent-b", digest)
        self.assertFalse(instance.all_acked())
        self.assertEqual("COMMIT", instance.finalize(1100)["outcome"])
        self.assertEqual(1, instance.commit_effects)
        with self.assertRaisesRegex(ValueError, "ACK does not bind"):
            instance.acknowledge("agent-c", "0" * 64)
        self.assertFalse(instance.all_acked())
        self.assertEqual(decision, instance.finalize(1200))

    def test_vote_conflict_before_decision_fails_closed(self):
        instance = model()
        instance.vote("agent-a", "ACCEPT", 100)
        with self.assertRaisesRegex(ValueError, "conflicting signed vote"):
            instance.vote("agent-a", "REJECT", 200)
        with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
            instance.finalize(199)
        with self.assertRaisesRegex(ValueError, "conflicting signed vote"):
            instance.vote("agent-a", "REJECT", 250)
        with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
            instance.finalize(249)
        self.assertEqual("VOTE_CONFLICT", instance.finalize(250)["reason"])
        self.assertEqual(0, instance.commit_effects)

    def test_member_set_is_frozen_and_order_independent(self):
        self.assertEqual(member_set_digest(MEMBERS),
                         member_set_digest(tuple(reversed(MEMBERS))))
        with self.assertRaises(ValueError):
            member_set_digest(("agent-a", "agent-a", "agent-c"))
        with self.assertRaises(ValueError):
            model().vote("agent-outsider", "ACCEPT", 100)

    def test_plan_rejects_missing_member_wrong_attempt_and_insufficient_deadline(self):
        changed = copy.deepcopy(PLAN)
        del changed["decisionByMember"]["agent-c"]
        self.assertFalse(audit_plan(changed)["valid"])
        changed = copy.deepcopy(PLAN)
        changed["prepareByMember"]["agent-a"]["maxAttempts"] = 8
        self.assertFalse(audit_plan(changed)["valid"])
        changed = copy.deepcopy(PLAN)
        changed["terminalDeadlineMs"] = 1025
        self.assertFalse(audit_plan(changed)["valid"])
        changed = copy.deepcopy(PLAN)
        changed["maxWireDatagrams"] = 107
        self.assertFalse(audit_plan(changed)["valid"])
        changed = copy.deepcopy(PLAN)
        changed["prepareCutoffMs"] = 475
        self.assertFalse(audit_plan(changed)["valid"])
        changed = copy.deepcopy(PLAN)
        changed["planId"] = "not a valid plan ID"
        self.assertFalse(audit_plan(changed)["valid"])

    @unittest.skipIf(Draft202012Validator is None, "jsonschema is not installed")
    def test_plan_schema_is_closed(self):
        schema = json.loads((ROOT / "group-plan.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        self.assertEqual([], list(validator.iter_errors(PLAN)))
        changed = copy.deepcopy(PLAN)
        changed["unauthorizedExtra"] = 1
        self.assertTrue(list(validator.iter_errors(changed)))


if __name__ == "__main__":
    unittest.main()
