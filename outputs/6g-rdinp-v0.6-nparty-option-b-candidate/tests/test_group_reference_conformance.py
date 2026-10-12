"""Cross-check the in-memory and SQLite group reference models locally."""

import itertools
import tempfile
import unittest
from pathlib import Path

from group_journal import GroupJournal
from group_model import GroupCoordinatorModel


MEMBERS = ("agent-a", "agent-b", "agent-c")
PHYSICAL = {"cpuMilli": 1000, "bandwidthKbps": 2000}
REQUESTED = {"cpuMilli": 100, "bandwidthKbps": 200}
PLAN_SHA256 = "a" * 64


class GroupReferenceConformanceTests(unittest.TestCase):
    def _model(self, group_id, epoch=1, cutoff=500, lease=1000):
        return GroupCoordinatorModel(
            group_id, "intent-" + group_id, MEMBERS, REQUESTED, PHYSICAL,
            epoch, 0, cutoff, lease, PLAN_SHA256)

    def test_all_vote_vectors_and_arrival_orders_match_decision_digest_and_effect(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "conformance.sqlite3")
            with GroupJournal(path, PHYSICAL) as journal:
                observed = 0
                for values in itertools.product(("ACCEPT", "REJECT"), repeat=3):
                    votes = dict(zip(MEMBERS, values))
                    for order in itertools.permutations(MEMBERS):
                        with self.subTest(votes=values, order=order):
                            group_id = "group-{:02d}".format(observed)
                            intent_id = "intent-{:02d}".format(observed)
                            model = GroupCoordinatorModel(
                                group_id, intent_id, MEMBERS, REQUESTED, PHYSICAL,
                                1, 0, 500, 1000, PLAN_SHA256)
                            journal.create_group(
                                group_id, intent_id, MEMBERS, REQUESTED, PLAN_SHA256,
                                1, 0, 500, 1000)
                            before = journal.snapshot(400)["used"]
                            for receive_index, member in enumerate(order):
                                received_ms = 100 + receive_index
                                vote = votes[member]
                                model.vote(member, vote, received_ms)
                                journal.record_vote(group_id, member, vote, received_ms)

                            model_decision = model.finalize(400)
                            journal_decision = journal.finalize(group_id, 400)
                            self.assertEqual(model_decision, journal_decision)
                            self.assertEqual(model.decision_digest,
                                             journal.decision_digest_for(group_id))

                            after = journal.snapshot(400)["used"]
                            committed = model.commit_effects
                            self.assertIn(committed, (0, 1))
                            for resource in REQUESTED:
                                self.assertEqual(
                                    REQUESTED[resource] * committed,
                                    after[resource] - before[resource])
                            self.assertEqual(
                                committed,
                                int(journal_decision["outcome"] == "COMMIT"))
                            self.assertEqual([], journal.integrity_errors(400))
                            observed += 1
                self.assertEqual(48, observed)

    def test_conflicting_vote_abort_and_receipt_causality_match(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "conflict.sqlite3")
            with GroupJournal(path, PHYSICAL) as journal:
                group_id = "conflict-group"
                model = self._model(group_id)
                journal.create_group(group_id, "intent-" + group_id, MEMBERS,
                                     REQUESTED, PLAN_SHA256, 1, 0, 500, 1000)
                for member, received_ms in (("agent-a", 10),
                                            ("agent-b", 15),
                                            ("agent-c", 17)):
                    model.vote(member, "ACCEPT", received_ms)
                    journal.record_vote(group_id, member, "ACCEPT", received_ms)
                with self.assertRaisesRegex(ValueError, "conflicting signed vote"):
                    model.vote("agent-a", "REJECT", 20)
                self.assertEqual("CONFLICT_RECORDED",
                                 journal.record_vote(group_id, "agent-a", "REJECT", 20))
                with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
                    model.finalize(19)
                with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
                    journal.finalize(group_id, 19)
                model_decision = model.finalize(20)
                journal_decision = journal.finalize(group_id, 20)
                self.assertEqual(model_decision, journal_decision)
                self.assertEqual(model.decision_digest,
                                 journal.decision_digest_for(group_id))
                self.assertEqual(0, model.commit_effects)
                self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0},
                                 journal.snapshot(20)["used"])

    def test_epoch_change_and_lease_expiry_abort_match(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "terminal-branches.sqlite3")
            with GroupJournal(path, PHYSICAL) as journal:
                epoch_group = "epoch-group"
                epoch_model = self._model(epoch_group)
                journal.create_group(epoch_group, "intent-" + epoch_group, MEMBERS,
                                     REQUESTED, PLAN_SHA256, 1, 0, 500, 1000)
                for member in MEMBERS:
                    epoch_model.vote(member, "ACCEPT", 100)
                    journal.record_vote(epoch_group, member, "ACCEPT", 100)
                reduced_admission = {"cpuMilli": 500, "bandwidthKbps": 1000}
                epoch_model.update_admission(2, reduced_admission)
                self.assertEqual(2, journal.update_admission(reduced_admission))
                model_decision = epoch_model.finalize(200)
                journal_decision = journal.finalize(epoch_group, 200)
                self.assertEqual(model_decision, journal_decision)
                self.assertEqual("RESOURCE_EPOCH_CHANGED", model_decision["reason"])
                self.assertEqual(epoch_model.decision_digest,
                                 journal.decision_digest_for(epoch_group))

                lease_group = "lease-group"
                lease_model = self._model(lease_group, epoch=2,
                                          cutoff=300, lease=400)
                journal.create_group(lease_group, "intent-" + lease_group, MEMBERS,
                                     REQUESTED, PLAN_SHA256, 2, 0, 300, 400)
                for member in MEMBERS:
                    lease_model.vote(member, "ACCEPT", 100)
                    journal.record_vote(lease_group, member, "ACCEPT", 100)
                model_decision = lease_model.finalize(400)
                journal_decision = journal.finalize(lease_group, 400)
                self.assertEqual(model_decision, journal_decision)
                self.assertEqual("RESERVATION_EXPIRED", model_decision["reason"])
                self.assertEqual(lease_model.decision_digest,
                                 journal.decision_digest_for(lease_group))
                self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0},
                                 journal.snapshot(400)["used"])


if __name__ == "__main__":
    unittest.main()
