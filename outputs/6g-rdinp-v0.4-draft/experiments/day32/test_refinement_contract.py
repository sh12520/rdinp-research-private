from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REFERENCE = ROOT / "reference"
DAY30 = HERE.parent / "day30"
sys.path.insert(0, str(REFERENCE))
sys.path.insert(0, str(DAY30))

from distributed_bundle_commit import (  # noqa: E402
    DistributedDecisionLog,
    certificate_digest,
)
from profile_lifecycle import LifecycleError  # noqa: E402
from replicated_decision_log import ReplicatedDecisionLog, ReplicationInterrupted  # noqa: E402
from rpc_process_cluster import ReplicaProcessHarness, RpcDecisionLogClient, RpcFailure  # noqa: E402


def certificate(transaction_id: str, decision: str, label: str) -> dict:
    value = {
        "protocol": "6G-RDINP",
        "version": "0.4-draft",
        "messageType": "DECISION_CERTIFICATE",
        "transactionId": transaction_id,
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{transaction_id}:{label}")),
        "decision": decision,
        "reasonCode": label,
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


class DecisionAndParticipantRefinementTests(unittest.TestCase):
    def create_log(self, directory: str, transaction_id: str):
        now = datetime(2026, 9, 10, 8, 0, tzinfo=timezone.utc)
        decision_by = now + timedelta(milliseconds=500)
        terminal_guard = now + timedelta(milliseconds=800)
        log = DistributedDecisionLog(Path(directory) / "decision.sqlite")
        log.create_transaction(
            transaction_id=transaction_id,
            bundle_digest="b" * 64,
            participants=("resource-agent-cpu", "resource-agent-radio"),
            coordinator_epoch=1,
            decision_by=decision_by,
            terminal_guard=terminal_guard,
        )
        return log, now, decision_by, terminal_guard

    def test_R01_commit_validity_rejects_commit_when_any_participant_votes_no(self):
        with tempfile.TemporaryDirectory(prefix="rdinp-day32-validity-") as directory:
            log, now, _, _ = self.create_log(directory, "day32-r01")
            try:
                log.record_vote("day32-r01", participant_id="resource-agent-cpu", vote="NO", prepare_digest="1" * 64, now=now)
                log.record_vote("day32-r01", participant_id="resource-agent-radio", vote="PREPARED", prepare_digest="2" * 64, now=now)
                result = log.decide("day32-r01", now=now + timedelta(milliseconds=1))
                self.assertEqual("ABORT", result["decision"])
                self.assertEqual("PARTICIPANT_REJECTED", result["reasonCode"])
            finally:
                log.close()

    def test_R02_prepared_participant_cannot_unilaterally_abort_at_terminal_guard(self):
        with tempfile.TemporaryDirectory(prefix="rdinp-day32-participant-") as directory:
            log, now, _, terminal_guard = self.create_log(directory, "day32-r02")
            try:
                log.record_vote("day32-r02", participant_id="resource-agent-cpu", vote="PREPARED", prepare_digest="1" * 64, now=now)
                state = log.mark_terminal_guard("day32-r02", "resource-agent-cpu", now=terminal_guard)
                self.assertEqual("RECOVERY_REQUIRED", state)
                self.assertNotEqual("ABORTED", state)
            finally:
                log.close()

    def test_R03_recovery_carries_forward_a_partial_accepted_value(self):
        with tempfile.TemporaryDirectory(prefix="rdinp-day32-carry-") as directory:
            log = ReplicatedDecisionLog(directory)
            try:
                tx = "day32-r03"
                commit = certificate(tx, "COMMIT", "all-prepared")
                abort = certificate(tx, "ABORT", "cutoff")
                with self.assertRaises(ReplicationInterrupted):
                    log.propose(log.begin_epoch(tx), commit, fail_after_accepts=1)
                recovered = log.recover(tx, abort)
                self.assertEqual("COMMIT", recovered["decision"])
                self.assertEqual(commit["certificateDigest"], recovered["certificateDigest"])
            finally:
                log.close()


class RpcRefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="rdinp-day32-rpc-")
        cls.harness = ReplicaProcessHarness(cls.temp.name)
        cls.harness.start_all()
        cls.client = RpcDecisionLogClient(cls.harness.endpoints)

    @classmethod
    def tearDownClass(cls):
        cls.harness.close()
        cls.temp.cleanup()

    def test_R04_higher_promise_quorum_fences_old_ballot_accept(self):
        tx = "day32-r04"
        old = self.client.begin_epoch(tx, 1)
        current = self.client.begin_epoch(tx, 2)
        self.assertGreater(current.ballot, old.ballot)
        with self.assertRaises(RpcFailure) as raised:
            self.client.accept_one("r1", old, certificate(tx, "COMMIT", "old"))
        self.assertEqual("COORDINATOR_EPOCH_FENCED", raised.exception.code)
        self.assertIsNone(self.client.read_accepted("r1", tx))

    def test_R05_forged_or_unmatched_accept_evidence_cannot_create_learned_value(self):
        tx = "day32-r05"
        value = certificate(tx, "COMMIT", "forged")
        forged_receipts = [
            {"replicaId": name, "ballot": 1, "certificateDigest": value["certificateDigest"]}
            for name in ("attacker-a", "attacker-b")
        ]
        with self.assertRaises(RpcFailure) as forged:
            self.client.post("r3", "/learn", {
                "transactionId": tx, "certificate": value,
                "acceptedBy": ["attacker-a", "attacker-b"], "acceptReceipts": forged_receipts,
            })
        self.assertEqual("DECISION_CERTIFICATE_INVALID", forged.exception.code)
        lease = self.client.begin_epoch(tx, 1)
        receipt1 = self.client.accept_one("r1", lease, value)
        forged2 = copy.deepcopy(receipt1)
        forged2["replicaId"] = "r2"
        with self.assertRaises(RpcFailure) as unmatched:
            self.client.learn_one("r3", tx, value, (receipt1, forged2))
        self.assertEqual("DECISION_CERTIFICATE_INVALID", unmatched.exception.code)
        self.assertIsNone(self.client.read_learned("r3", tx))

    def test_R06_verified_accept_quorum_and_evidence_survive_learner_restart(self):
        tx = "day32-r06"
        value = certificate(tx, "COMMIT", "valid-quorum")
        lease = self.client.begin_epoch(tx, 1)
        receipts = [self.client.accept_one(replica_id, lease, value) for replica_id in ("r1", "r2")]
        self.client.learn_one("r3", tx, value, receipts)
        before = self.client.read_learned_record("r3", tx)
        self.harness.stop_node("r3")
        self.harness.start_node("r3")
        after = self.client.read_learned_record("r3", tx)
        self.assertEqual(before, after)
        self.assertEqual(["r1", "r2"], after["acceptedBy"])

    def test_R07_tampered_certificate_is_rejected_before_accept_persistence(self):
        tx = "day32-r07"
        lease = self.client.begin_epoch(tx, 1)
        tampered = copy.deepcopy(certificate(tx, "COMMIT", "valid"))
        tampered["decision"] = "ABORT"
        with self.assertRaises(RpcFailure) as raised:
            self.client.accept_one("r1", lease, tampered)
        self.assertEqual("DECISION_CERTIFICATE_INVALID", raised.exception.code)
        self.assertIsNone(self.client.read_accepted("r1", tx))

    def test_R08_no_quorum_fails_closed_before_new_epoch(self):
        client = RpcDecisionLogClient(self.harness.endpoints, online=("r1",))
        with self.assertRaises(LifecycleError) as raised:
            client.begin_epoch("day32-r08", 1)
        self.assertEqual("DECISION_LOG_QUORUM_UNAVAILABLE", raised.exception.code)


if __name__ == "__main__":
    unittest.main(verbosity=2)
