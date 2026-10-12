from __future__ import annotations

import copy
import json
import tempfile
import unittest
import uuid
from pathlib import Path

from rpc_process_cluster import ReplicaProcessHarness, RpcDecisionLogClient, RpcFailure

import sys
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from distributed_bundle_commit import certificate_digest  # noqa: E402


def cert(transaction_id: str, decision: str = "COMMIT") -> dict:
    value = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "DECISION_CERTIFICATE", "transactionId": transaction_id,
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, transaction_id)),
        "decision": decision, "reasonCode": "test",
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


class RpcProcessClusterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-rpc-test-")
        self.harness = ReplicaProcessHarness(self.temp.name)
        self.harness.start_all()
        self.client = RpcDecisionLogClient(self.harness.endpoints)

    def tearDown(self):
        self.harness.close()
        self.temp.cleanup()

    def test_replicas_are_three_distinct_live_processes(self):
        pids = {process.pid for process in self.harness.processes.values()}
        self.assertEqual(3, len(pids))
        self.assertTrue(all(process.poll() is None for process in self.harness.processes.values()))

    def test_same_ballot_promise_and_accept_are_idempotent(self):
        tx = "rpc-duplicate"
        lease = self.client.begin_epoch(tx, 1)
        for replica_id in self.client.online:
            first = self.client.post(replica_id, "/promise", {"transactionId": tx, "ballot": lease.ballot})
            second = self.client.post(replica_id, "/promise", {"transactionId": tx, "ballot": lease.ballot})
            self.assertEqual(first, second)
        value = cert(tx)
        first = self.client.accept_one("r1", lease, value)
        second = self.client.accept_one("r1", lease, value)
        self.assertEqual(first, second)

    def test_learn_without_quorum_evidence_is_rejected(self):
        tx = "rpc-invalid-learn"
        lease = self.client.begin_epoch(tx, 1)
        value = cert(tx)
        receipt = self.client.accept_one("r1", lease, value)
        with self.assertRaises(RpcFailure) as raised:
            self.client.learn_one("r1", tx, value, (receipt,))
        self.assertEqual("DECISION_CERTIFICATE_INVALID", raised.exception.code)
        self.assertIsNone(self.client.read_learned("r1", tx))

    def test_forged_member_names_cannot_fake_accept_quorum(self):
        tx = "rpc-forged-learn"
        value = cert(tx)
        forged = [
            {"replicaId": name, "ballot": 1, "certificateDigest": value["certificateDigest"]}
            for name in ("attacker-a", "attacker-b")
        ]
        with self.assertRaises(RpcFailure) as raised:
            self.client.post("r1", "/learn", {
                "transactionId": tx, "certificate": value,
                "acceptedBy": ["attacker-a", "attacker-b"], "acceptReceipts": forged,
            })
        self.assertEqual("DECISION_CERTIFICATE_INVALID", raised.exception.code)
        self.assertIsNone(self.client.read_learned("r1", tx))

    def test_learn_requires_matching_durable_accepts_and_persists_evidence(self):
        tx = "rpc-durable-learn-proof"
        lease = self.client.begin_epoch(tx, 1)
        value = cert(tx)
        receipt1 = self.client.accept_one("r1", lease, value)
        forged2 = copy.deepcopy(receipt1)
        forged2["replicaId"] = "r2"
        with self.assertRaises(RpcFailure) as raised:
            self.client.learn_one("r3", tx, value, (receipt1, forged2))
        self.assertEqual("DECISION_CERTIFICATE_INVALID", raised.exception.code)
        receipt2 = self.client.accept_one("r2", lease, value)
        self.client.learn_one("r3", tx, value, (receipt1, receipt2))
        before = self.client.read_learned_record("r3", tx)
        self.harness.stop_node("r3")
        self.harness.start_node("r3")
        after = self.client.read_learned_record("r3", tx)
        self.assertEqual(before, after)
        self.assertEqual(["r1", "r2"], after["acceptedBy"])

    def test_replica_restart_preserves_accepted_value(self):
        tx = "rpc-restart"
        lease = self.client.begin_epoch(tx, 1)
        value = cert(tx)
        self.client.accept_one("r1", lease, value)
        before = self.client.read_accepted("r1", tx)
        self.harness.stop_node("r1")
        self.harness.start_node("r1")
        after = self.client.read_accepted("r1", tx)
        self.assertEqual(before, after)

    def test_reordered_learn_after_remote_quorum_is_safe(self):
        tx = "rpc-reordered"
        lease = self.client.begin_epoch(tx, 1)
        value = cert(tx)
        receipts = [self.client.accept_one(replica_id, lease, value) for replica_id in ("r1", "r2")]
        self.client.learn_one("r3", tx, value, receipts)
        self.assertEqual("COMMIT", self.client.read_learned("r3", tx)["decision"])
        self.assertTrue(self.client.inspect_safety(tx)["singleDecision"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
