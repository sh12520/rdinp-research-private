from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DAY30 = HERE.parent / "day30"
REFERENCE = ROOT / "reference"
sys.path.insert(0, str(DAY30))
sys.path.insert(0, str(REFERENCE))

from distributed_bundle_commit import certificate_digest  # noqa: E402
from rpc_process_cluster import (  # noqa: E402
    ReplicaProcessHarness, RpcDecisionLogClient, RpcFailure, receipt_crypto,
)


def certificate(transaction_id: str, decision: str = "COMMIT") -> dict:
    value = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "DECISION_CERTIFICATE", "transactionId": transaction_id,
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, transaction_id)),
        "decision": decision, "reasonCode": "day33-test",
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


class AcceptReceiptContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="rdinp-day33-")
        cls.harness = ReplicaProcessHarness(cls.temp.name)
        cls.harness.start_all()
        cls.client = RpcDecisionLogClient(cls.harness.endpoints)

    @classmethod
    def tearDownClass(cls):
        cls.harness.close()
        cls.temp.cleanup()

    def accept_pair(self, tx: str):
        value = certificate(tx)
        lease = self.client.begin_epoch(tx, 1)
        receipts = [self.client.accept_one(replica, lease, value) for replica in ("r1", "r2")]
        return value, lease, receipts

    def assert_learn_rejected(self, tx: str, value: dict, receipts: list[dict]):
        with self.assertRaises(RpcFailure) as raised:
            self.client.learn_one("r3", tx, value, receipts)
        self.assertEqual("DECISION_CERTIFICATE_INVALID", raised.exception.code)
        self.assertIsNone(self.client.read_learned("r3", tx))

    def test_D33_R01_public_vector_is_schema_valid_and_cryptographically_valid(self):
        document = json.loads((HERE / "vectors" / "accept-receipt-vector.json").read_text(encoding="utf-8"))
        result = receipt_crypto({
            "op": "verify", "publicKeyPath": str(HERE / "vectors" / document["publicKeyFile"]),
            "receipt": document["receipt"],
            "expected": {
                "kid": document["receipt"]["signature"]["kid"],
                "transactionId": document["receipt"]["transactionId"],
                "ballot": document["receipt"]["ballot"],
                "certificateDigest": document["receipt"]["certificateDigest"],
                "replicaId": document["receipt"]["replicaId"],
                "replicaSetDigest": document["receipt"]["replicaSetDigest"],
            },
        })
        self.assertTrue(result["valid"])

    def test_D33_R02_rpc_accept_returns_schema_valid_real_signature(self):
        tx = "day33-r02"
        value = certificate(tx)
        lease = self.client.begin_epoch(tx, 1)
        receipt = self.client.accept_one("r1", lease, value)
        self.assertEqual("ACCEPT_RECEIPT", receipt["messageType"])
        self.assertEqual("ES256", receipt["signature"]["alg"])
        self.assertEqual("JWS-COMPACT-DETACHED", receipt["signature"]["format"])
        self.assertEqual(self.harness.replica_set_digest, receipt["replicaSetDigest"])
        self.assertEqual("RDINP-REPLICA-ACCEPT-V0.4-DRAFT", receipt["signature"]["scope"])

    def test_D33_R03_same_accept_replay_returns_identical_receipt(self):
        tx = "day33-r03"
        value = certificate(tx)
        lease = self.client.begin_epoch(tx, 1)
        first = self.client.accept_one("r1", lease, value)
        second = self.client.accept_one("r1", lease, value)
        self.assertEqual(first, second)

    def test_D33_R04_learn_verifies_offline_after_both_signers_stop(self):
        tx = "day33-r04"
        value, _, receipts = self.accept_pair(tx)
        self.harness.stop_node("r1")
        self.harness.stop_node("r2")
        try:
            self.client.learn_one("r3", tx, value, receipts)
            self.assertEqual("COMMIT", self.client.read_learned("r3", tx)["decision"])
        finally:
            self.harness.start_node("r1")
            self.harness.start_node("r2")

    def test_D33_R05_transaction_field_tamper_is_rejected(self):
        tx = "day33-r05"
        value, _, receipts = self.accept_pair(tx)
        receipts[0]["transactionId"] = "another-transaction"
        self.assert_learn_rejected(tx, value, receipts)

    def test_D33_R06_ballot_field_tamper_is_rejected(self):
        tx = "day33-r06"
        value, _, receipts = self.accept_pair(tx)
        receipts[0]["ballot"] += 65536
        self.assert_learn_rejected(tx, value, receipts)

    def test_D33_R07_certificate_digest_tamper_is_rejected(self):
        tx = "day33-r07"
        value, _, receipts = self.accept_pair(tx)
        receipts[0]["certificateDigest"] = "f" * 64
        self.assert_learn_rejected(tx, value, receipts)

    def test_D33_R08_replica_identity_or_key_substitution_is_rejected(self):
        tx = "day33-r08"
        value, _, receipts = self.accept_pair(tx)
        receipts[0]["signature"] = copy.deepcopy(receipts[1]["signature"])
        self.assert_learn_rejected(tx, value, receipts)

    def test_D33_R09_replica_set_replacement_is_rejected(self):
        tx = "day33-r09"
        value, _, receipts = self.accept_pair(tx)
        receipts[0]["replicaSetDigest"] = "e" * 64
        self.assert_learn_rejected(tx, value, receipts)

    def test_D33_R10_cross_transaction_receipt_replay_is_rejected(self):
        source = "day33-r10-source"
        _, _, receipts = self.accept_pair(source)
        target = "day33-r10-target"
        self.assert_learn_rejected(target, certificate(target), receipts)

    def test_D33_R11_duplicate_single_replica_receipt_cannot_form_quorum(self):
        tx = "day33-r11"
        value = certificate(tx)
        lease = self.client.begin_epoch(tx, 1)
        receipt = self.client.accept_one("r1", lease, value)
        self.assert_learn_rejected(tx, value, [receipt, copy.deepcopy(receipt)])

    def test_D33_R12_receipt_bundle_survives_learner_restart(self):
        tx = "day33-r12"
        value, _, receipts = self.accept_pair(tx)
        self.client.learn_one("r3", tx, value, receipts)
        before = self.client.read_learned_record("r3", tx)
        self.harness.stop_node("r3")
        self.harness.start_node("r3")
        after = self.client.read_learned_record("r3", tx)
        self.assertEqual(before, after)
        self.assertEqual(2, len(after["acceptReceipts"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
