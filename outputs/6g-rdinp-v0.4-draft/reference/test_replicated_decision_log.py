from __future__ import annotations

import tempfile
import unittest
import uuid
from pathlib import Path

from distributed_bundle_commit import certificate_digest
from profile_lifecycle import LifecycleError
from replicated_decision_log import ReplicatedDecisionLog, ReplicationInterrupted


def certificate(transaction_id: str, decision: str, label: str) -> dict:
    value = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "DECISION_CERTIFICATE", "transactionId": transaction_id,
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{transaction_id}:{label}")),
        "decision": decision, "reasonCode": label,
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


class ReplicatedDecisionLogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-replicated-log-")
        self.path = Path(self.temp.name)
        self.log = ReplicatedDecisionLog(self.path)
        self.tx = "tx-replicated-01"
        self.commit = certificate(self.tx, "COMMIT", "all-prepared")
        self.abort = certificate(self.tx, "ABORT", "cutoff")

    def tearDown(self):
        self.log.close()
        self.temp.cleanup()

    def test_normal_commit_is_accepted_by_quorum_and_learned(self):
        lease = self.log.begin_epoch(self.tx)
        record = self.log.propose(lease, self.commit)
        self.assertEqual("CHOSEN", record["status"])
        self.assertEqual("COMMIT", record["decision"])
        self.assertGreaterEqual(len(record["acceptedBy"]), 2)
        self.assertEqual(self.commit["certificateDigest"], self.log.read_chosen(self.tx)["certificateDigest"])
        self.log.assert_safety(self.tx)

    def test_interruption_after_one_accept_has_no_chosen_value(self):
        lease = self.log.begin_epoch(self.tx)
        with self.assertRaises(ReplicationInterrupted):
            self.log.propose(lease, self.commit, fail_after_accepts=1)
        self.assertIsNone(self.log.read_chosen(self.tx))
        self.log.assert_safety(self.tx)

    def test_recovery_carries_forward_observed_partial_accept(self):
        lease = self.log.begin_epoch(self.tx)
        with self.assertRaises(ReplicationInterrupted):
            self.log.propose(lease, self.commit, fail_after_accepts=1)
        recovered = self.log.recover(self.tx, self.abort)
        self.assertEqual("COMMIT", recovered["decision"])
        self.assertEqual(self.commit["decisionId"], recovered["decisionId"])
        self.log.assert_safety(self.tx)

    def test_quorum_accept_survives_crash_before_learn(self):
        lease = self.log.begin_epoch(self.tx)
        with self.assertRaises(ReplicationInterrupted):
            self.log.propose(lease, self.commit, fail_after_accepts=2)
        recovered = self.log.recover(self.tx, self.abort)
        self.assertEqual("COMMIT", recovered["decision"])
        self.log.assert_safety(self.tx)

    def test_partial_learn_replays_same_commit(self):
        lease = self.log.begin_epoch(self.tx)
        with self.assertRaises(ReplicationInterrupted):
            self.log.propose(lease, self.commit, fail_after_learns=1)
        recovered = self.log.recover(self.tx, self.abort)
        self.assertEqual(self.commit["certificateDigest"], recovered["certificateDigest"])
        learned = [node["learned"] for node in self.log.snapshot()["nodes"]]
        self.assertTrue(all(len(rows) == 1 for rows in learned))

    def test_stale_epoch_is_fenced_after_new_promise_quorum(self):
        old = self.log.begin_epoch(self.tx)
        current = self.log.begin_epoch(self.tx)
        self.assertGreater(current.ballot, old.ballot)
        with self.assertRaises(LifecycleError) as raised:
            self.log.propose(old, self.commit)
        self.assertEqual("COORDINATOR_EPOCH_FENCED", raised.exception.code)
        self.assertEqual("ABORT", self.log.propose(current, self.abort)["decision"])

    def test_one_unavailable_replica_retains_progress(self):
        self.log.set_online(["r1", "r2"])
        record = self.log.propose(self.log.begin_epoch(self.tx), self.commit)
        self.assertEqual(2, len(record["acceptedBy"]))
        self.assertEqual("COMMIT", record["decision"])

    def test_two_unavailable_replicas_fail_closed(self):
        self.log.set_online(["r1"])
        with self.assertRaises(LifecycleError) as raised:
            self.log.begin_epoch(self.tx)
        self.assertEqual("DECISION_LOG_QUORUM_UNAVAILABLE", raised.exception.code)
        self.assertIsNone(self.log.nodes["r1"].learned(self.tx))

    def test_chosen_commit_cannot_be_replaced_by_recovery_abort(self):
        self.log.propose(self.log.begin_epoch(self.tx), self.commit)
        recovered = self.log.recover(self.tx, self.abort)
        self.assertEqual("COMMIT", recovered["decision"])
        self.log.assert_safety(self.tx)

    def test_restart_preserves_promises_and_chosen_decision(self):
        self.log.propose(self.log.begin_epoch(self.tx), self.commit)
        self.log.close()
        self.log = ReplicatedDecisionLog(self.path)
        recovered = self.log.recover(self.tx, self.abort)
        self.assertEqual(self.commit["certificateDigest"], recovered["certificateDigest"])
        self.assertEqual("COMMIT", self.log.read_chosen(self.tx)["decision"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
