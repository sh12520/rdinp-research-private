"""SQLite reference-journal tests; they are not target-host qualification."""

from concurrent.futures import ThreadPoolExecutor
import itertools
import os
import subprocess
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from group_journal import GroupJournal


PHYSICAL = {"cpuMilli": 1000, "bandwidthKbps": 2000}
MEMBERS = ("agent-a", "agent-b", "agent-c")


class GroupJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "group.sqlite3")
        self.journal = GroupJournal(self.db_path, PHYSICAL)

    def tearDown(self):
        self.journal.close()
        self.temp.cleanup()

    def prepare(self, group_id, cpu=400, bandwidth=700, epoch=1, cutoff=500, lease=1000):
        self.journal.create_group(
            group_id, "intent-" + group_id, MEMBERS,
            {"cpuMilli": cpu, "bandwidthKbps": bandwidth}, "a" * 64,
            epoch, 0, cutoff, lease)
        for member in MEMBERS:
            self.journal.record_vote(group_id, member, "ACCEPT", 10)

    def test_same_epoch_simultaneous_finalizations_never_overbook(self):
        self.prepare("g1", cpu=600, bandwidth=1200)
        self.prepare("g2", cpu=600, bandwidth=1200)
        peers = [GroupJournal(self.db_path, PHYSICAL), GroupJournal(self.db_path, PHYSICAL)]
        barrier = threading.Barrier(2)

        def finalize(peer, group_id):
            barrier.wait(timeout=5)
            return peer.finalize(group_id, 10)["outcome"]

        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(finalize, peers[0], "g1"),
                           pool.submit(finalize, peers[1], "g2")]
                outcomes = [future.result(timeout=10) for future in futures]
        finally:
            for peer in peers:
                peer.close()
        self.assertCountEqual(["COMMIT", "ABORT"], outcomes)
        snapshot = self.journal.snapshot(10)
        self.assertLessEqual(snapshot["used"]["cpuMilli"], PHYSICAL["cpuMilli"])
        self.assertLessEqual(snapshot["used"]["bandwidthKbps"], PHYSICAL["bandwidthKbps"])
        self.assertEqual([], self.journal.integrity_errors(10))
        self.assertEqual(1, sum(event["event"] == "GROUP_DECISION_DURABLE" and
                                event["details"]["outcome"] == "COMMIT"
                                for event in self.journal.events()))

    def test_reclaimed_lease_cannot_support_backdated_allocation_or_snapshot(self):
        self.prepare("first", cpu=600, bandwidth=1200, cutoff=50, lease=100)
        self.prepare("second", cpu=600, bandwidth=1200, cutoff=50, lease=200)
        self.assertEqual("COMMIT", self.journal.finalize("first", 10)["outcome"])
        self.assertEqual(["first"], self.journal.expire_due(100))
        self.journal.close()
        self.journal = GroupJournal(self.db_path, PHYSICAL)
        with self.assertRaisesRegex(ValueError, "before reclaimed lease"):
            self.journal.finalize("second", 20)
        with self.assertRaisesRegex(ValueError, "before reclaimed lease"):
            self.journal.snapshot(20)
        with self.assertRaisesRegex(ValueError, "before reclaimed lease"):
            self.journal.expire_due(20)
        self.assertIsNone(self.journal.decision_digest_for("second"))
        self.assertEqual("COMMIT", self.journal.finalize("second", 100)["outcome"])
        self.assertEqual({"cpuMilli": 600, "bandwidthKbps": 1200},
                         self.journal.snapshot(100)["used"])

    def test_every_serialization_order_obeys_shared_capacity(self):
        for order in itertools.permutations(("g1", "g2", "g3")):
            with self.subTest(order=order):
                folder = tempfile.TemporaryDirectory()
                path = str(Path(folder.name) / "pool.sqlite3")
                try:
                    with GroupJournal(path, PHYSICAL) as journal:
                        for group_id in ("g1", "g2", "g3"):
                            journal.create_group(group_id, "intent-" + group_id, MEMBERS,
                                                 {"cpuMilli": 400, "bandwidthKbps": 700},
                                                 "a" * 64, 1, 0, 500, 1000)
                            for agent in MEMBERS:
                                journal.record_vote(group_id, agent, "ACCEPT", 10)
                        decisions = {group_id: journal.finalize(group_id, 10)
                                     for group_id in order}
                        self.assertEqual(2, sum(d["outcome"] == "COMMIT" for d in decisions.values()))
                        self.assertEqual("RESOURCE_INFEASIBLE",
                                         next(d["reason"] for d in decisions.values()
                                              if d["outcome"] == "ABORT"))
                        self.assertEqual([], journal.integrity_errors(10))
                finally:
                    folder.cleanup()

    def test_durable_decision_and_ack_replay_survive_reopen(self):
        self.prepare("durable")
        decision = self.journal.finalize("durable", 10)
        group_digest = self.journal._group("durable")[14]
        self.assertFalse(self.journal.acknowledge("durable", MEMBERS[0], group_digest))
        before_events = len(self.journal.events())
        self.journal.close()
        self.journal = GroupJournal(self.db_path, PHYSICAL)
        self.assertEqual(decision, self.journal.finalize("durable", 5000))
        self.assertFalse(self.journal.acknowledge("durable", MEMBERS[0], group_digest))
        self.assertFalse(self.journal.acknowledge("durable", MEMBERS[1], group_digest))
        self.assertTrue(self.journal.acknowledge("durable", MEMBERS[2], group_digest))
        self.assertEqual(before_events + 2, len(self.journal.events()))
        self.assertEqual([], self.journal.integrity_errors(10))

    def test_abrupt_process_exit_after_commit_recovers_decision_and_occupancy(self):
        code = """
import os, sys
from group_journal import GroupJournal
j = GroupJournal(sys.argv[1], {"cpuMilli": 1000, "bandwidthKbps": 2000})
j.create_group("crash-replay", "intent-crash", ["agent-a", "agent-b", "agent-c"],
               {"cpuMilli": 400, "bandwidthKbps": 700}, "b" * 64, 1, 0, 500, 1000)
for member in ("agent-a", "agent-b", "agent-c"):
    j.record_vote("crash-replay", member, "ACCEPT", 10)
decision = j.finalize("crash-replay", 10)
assert decision["outcome"] == "COMMIT"
digest = j._group("crash-replay")[14]
assert j.acknowledge("crash-replay", "agent-a", digest) is False
os._exit(73)
"""
        env = os.environ.copy()
        candidate_dir = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = candidate_dir + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        child = subprocess.run(
            [sys.executable, "-c", code, self.db_path], env=env,
            capture_output=True, text=True, timeout=15)
        self.assertEqual(73, child.returncode, child.stdout + child.stderr)

        self.journal.close()
        self.journal = GroupJournal(self.db_path, PHYSICAL)
        decision = self.journal.finalize("crash-replay", 11)
        self.assertEqual(("COMMIT", "ALL_ACCEPTED_AND_FEASIBLE"),
                         (decision["outcome"], decision["reason"]))
        digest = self.journal._group("crash-replay")[14]
        durable_acks = [event["details"]["memberId"] for event in self.journal.events()
                        if event["event"] == "GROUP_ACK_DURABLE"]
        self.assertEqual([MEMBERS[0]], durable_acks)
        self.assertFalse(self.journal.acknowledge("crash-replay", MEMBERS[0], digest))
        self.assertEqual({"cpuMilli": 400, "bandwidthKbps": 700},
                         self.journal.snapshot(11)["used"])
        self.assertFalse(self.journal.acknowledge("crash-replay", MEMBERS[1], digest))
        self.assertTrue(self.journal.acknowledge("crash-replay", MEMBERS[2], digest))
        self.assertEqual([], self.journal.integrity_errors(11))

    def test_vote_conflict_is_durable_and_prevents_commit(self):
        self.journal.create_group("conflict", "intent-conflict", MEMBERS,
                                  {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64, 1, 0, 500, 1000)
        self.journal.record_vote("conflict", MEMBERS[0], "ACCEPT", 10)
        self.assertEqual("IDENTICAL_REPLAY",
                         self.journal.record_vote("conflict", MEMBERS[0], "ACCEPT", 20))
        self.assertEqual("CONFLICT_RECORDED",
                         self.journal.record_vote("conflict", MEMBERS[0], "REJECT", 20))
        for member in MEMBERS[1:]:
            self.journal.record_vote("conflict", member, "ACCEPT", 20)
        decision = self.journal.finalize("conflict", 20)
        self.assertEqual(("ABORT", "VOTE_CONFLICT"),
                         (decision["outcome"], decision["reason"]))
        self.assertEqual(0, self.journal.snapshot(10)["used"]["cpuMilli"])

    def test_conflict_receipt_time_is_durable_and_prevents_early_finalization(self):
        self.journal.create_group("conflict-time", "intent-conflict-time", MEMBERS,
                                  {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64,
                                  1, 0, 500, 1000)
        self.journal.record_vote("conflict-time", MEMBERS[0], "ACCEPT", 10)
        self.assertEqual("CONFLICT_RECORDED",
                         self.journal.record_vote("conflict-time", MEMBERS[0], "REJECT", 20))
        self.assertEqual(20, self.journal._group("conflict-time")[15])
        self.assertEqual("CONFLICT_RECORDED",
                         self.journal.record_vote("conflict-time", MEMBERS[0], "REJECT", 30))
        self.assertEqual(30, self.journal._group("conflict-time")[15])
        with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
            self.journal.finalize("conflict-time", 29)
        decision = self.journal.finalize("conflict-time", 30)
        self.assertEqual(("ABORT", "VOTE_CONFLICT"),
                         (decision["outcome"], decision["reason"]))

    def test_prior_candidate_journal_migrates_conflict_receipt_column(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "prior.sqlite3")
            with GroupJournal(path, PHYSICAL) as prior:
                prior.create_group("migration", "intent-migration", MEMBERS,
                                   {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64,
                                   1, 0, 500, 1000)
                prior.record_vote("migration", MEMBERS[0], "ACCEPT", 10)
            db = sqlite3.connect(path)
            try:
                db.execute("ALTER TABLE groups DROP COLUMN vote_conflict_received_ms")
            finally:
                db.close()
            with GroupJournal(path, PHYSICAL) as migrated:
                self.assertEqual("CONFLICT_RECORDED",
                                 migrated.record_vote("migration", MEMBERS[0], "REJECT", 20))
                with self.assertRaisesRegex(ValueError, "precedes a recorded vote conflict"):
                    migrated.finalize("migration", 19)
                decision = migrated.finalize("migration", 20)
                self.assertEqual(("ABORT", "VOTE_CONFLICT"),
                                 (decision["outcome"], decision["reason"]))

    def test_stale_group_aborts_after_admission_change_and_keeps_existing_commit(self):
        self.prepare("existing", cpu=700, bandwidth=1500)
        self.assertEqual("COMMIT", self.journal.finalize("existing", 10)["outcome"])
        self.prepare("stale", cpu=100, bandwidth=100)
        self.assertEqual(2, self.journal.update_admission({"cpuMilli": 500, "bandwidthKbps": 1000}))
        decision = self.journal.finalize("stale", 20)
        self.assertEqual(("ABORT", "RESOURCE_EPOCH_CHANGED"),
                         (decision["outcome"], decision["reason"]))
        snapshot = self.journal.snapshot(20)
        self.assertEqual({"cpuMilli": 700, "bandwidthKbps": 1500}, snapshot["used"])
        self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0}, snapshot["available"])
        self.assertEqual([], self.journal.integrity_errors(20))

    def test_expiry_releases_capacity_without_rewriting_original_commit(self):
        self.prepare("leased", cpu=700, bandwidth=1500, cutoff=50, lease=100)
        decision = self.journal.finalize("leased", 10)
        digest = self.journal._group("leased")[14]
        self.assertEqual({"cpuMilli": 700, "bandwidthKbps": 1500},
                         self.journal.snapshot(99)["used"])
        self.assertEqual(["leased"], self.journal.expire_due(100))
        self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0},
                         self.journal.snapshot(100)["used"])
        self.assertEqual(decision, self.journal.finalize("leased", 101))
        self.assertEqual(digest, self.journal._group("leased")[14])
        self.assertEqual([], self.journal.integrity_errors(101))

    def test_group_id_cannot_be_reused_for_different_intent(self):
        self.journal.create_group("fixed", "intent-fixed", MEMBERS,
                                  {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64, 1, 0, 500, 1000)
        with self.assertRaisesRegex(ValueError, "different immutable"):
            self.journal.create_group("fixed", "other-intent", MEMBERS,
                                      {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64, 1, 0, 500, 1000)

    def test_deadline_abort_and_missing_votes_do_not_reserve_resources(self):
        self.journal.create_group("missing", "intent-missing", MEMBERS,
                                  {"cpuMilli": 900, "bandwidthKbps": 1800}, "a" * 64, 1, 0, 500, 1000)
        self.journal.record_vote("missing", MEMBERS[0], "ACCEPT", 10)
        self.assertIsNone(self.journal.finalize("missing", 10))
        self.assertIsNone(self.journal.finalize("missing", 499))
        decision = self.journal.finalize("missing", 500)
        self.assertEqual(("ABORT", "INCOMPLETE_VOTES"),
                         (decision["outcome"], decision["reason"]))
        self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0},
                         self.journal.snapshot(500)["used"])

    def test_vote_at_exact_cutoff_is_late_even_if_all_members_voted(self):
        self.journal.create_group("late", "intent-late", MEMBERS,
                                  {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64, 1, 0, 500, 1000)
        self.journal.record_vote("late", MEMBERS[0], "ACCEPT", 499)
        self.journal.record_vote("late", MEMBERS[1], "ACCEPT", 499)
        self.journal.record_vote("late", MEMBERS[2], "ACCEPT", 500)
        decision = self.journal.finalize("late", 500)
        self.assertEqual(("ABORT", "INCOMPLETE_VOTES"),
                         (decision["outcome"], decision["reason"]))
        self.assertEqual(0, self.journal.snapshot(500)["used"]["cpuMilli"])

    def test_complete_on_time_votes_can_finalize_after_cutoff_within_lease(self):
        self.prepare("decision-window")
        decision = self.journal.finalize("decision-window", 700)
        self.assertEqual(("COMMIT", "ALL_ACCEPTED_AND_FEASIBLE"),
                         (decision["outcome"], decision["reason"]))

    def test_finalization_cannot_precede_a_recorded_vote(self):
        self.journal.create_group("time-causality", "intent-time-causality", MEMBERS,
                                  {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64,
                                  1, 0, 500, 1000)
        for member, received_ms in zip(MEMBERS, (20, 30, 40)):
            self.journal.record_vote("time-causality", member, "ACCEPT", received_ms)
        with self.assertRaisesRegex(ValueError, "precedes a recorded vote"):
            self.journal.finalize("time-causality", 39)
        self.assertEqual("COMMIT", self.journal.finalize("time-causality", 40)["outcome"])

    def test_duplicate_timely_vote_replay_keeps_its_first_receipt_time(self):
        self.journal.create_group("replay-time", "intent-replay-time", MEMBERS,
                                  {"cpuMilli": 100, "bandwidthKbps": 100}, "a" * 64,
                                  1, 0, 500, 1000)
        self.journal.record_vote("replay-time", MEMBERS[0], "ACCEPT", 499)
        self.assertEqual("IDENTICAL_REPLAY",
                         self.journal.record_vote("replay-time", MEMBERS[0], "ACCEPT", 501))
        for member in MEMBERS[1:]:
            self.journal.record_vote("replay-time", member, "ACCEPT", 499)
        decision = self.journal.finalize("replay-time", 700)
        self.assertEqual("COMMIT", decision["outcome"])
        stored_time = self.journal.db.execute(
            "SELECT received_ms FROM votes WHERE group_id='replay-time' AND member_id=?",
            (MEMBERS[0],)).fetchone()[0]
        self.assertEqual(499, stored_time)


if __name__ == "__main__":
    unittest.main()
