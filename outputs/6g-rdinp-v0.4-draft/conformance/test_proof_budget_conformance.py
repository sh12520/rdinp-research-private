import copy
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
from proof_budget import ProofBudgetError, admit_replica_proof, utf8_bytes  # noqa: E402


class ProofBudgetConformanceTests(unittest.TestCase):
    def setUp(self):
        self.receipts = [
            {"transactionId": "tx-01", "kid": "kid-r1", "replicaId": "r1"},
            {"transactionId": "tx-01", "kid": "kid-r2", "replicaId": "r2"},
        ]
        self.budget = {
            "maxAcceptReceiptWireBytes": 500, "maxLearnProofWireBytes": 900,
            "fragmentPayloadBytes": 300, "maxFragmentsPerProof": 3,
            "boundedConsecutiveFragmentLoss": 2, "maxTransactionIdUtf8Bytes": 5,
            "maxKidUtf8Bytes": 6, "maxReplicaIdUtf8Bytes": 2, "maxQuorumReceipts": 2,
        }

    def test_all_equal_limits_are_inclusive(self):
        result = admit_replica_proof(
            receipts=self.receipts, receipt_wire_bytes=[500, 500], proof_wire_bytes=900, budget=self.budget,
        )
        self.assertEqual(3, result["proofFragments"])
        self.assertEqual(9, result["proofWorstCaseTransmissions"])

    def test_each_one_unit_over_limit_fails_closed(self):
        cases = []
        for field in ("maxAcceptReceiptWireBytes", "maxLearnProofWireBytes", "maxTransactionIdUtf8Bytes", "maxKidUtf8Bytes", "maxReplicaIdUtf8Bytes"):
            changed = copy.deepcopy(self.budget); changed[field] -= 1
            cases.append((self.receipts, [500, 500], 900, changed))
        cases.append((self.receipts, [500, 500], 901, {**self.budget, "maxLearnProofWireBytes": 901}))
        cases.append((self.receipts + [self.receipts[0]], [500, 500, 500], 900, self.budget))
        for receipts, sizes, proof, budget in cases:
            with self.subTest(budget=budget, count=len(receipts), proof=proof):
                with self.assertRaises(ProofBudgetError) as raised:
                    admit_replica_proof(receipts=receipts, receipt_wire_bytes=sizes, proof_wire_bytes=proof, budget=budget)
                self.assertEqual("SECURITY_PROOF_TOO_LARGE", raised.exception.code)

    def test_utf8_limits_are_measured_in_bytes(self):
        self.assertEqual(9, utf8_bytes("智能体"))
        receipts = [{"transactionId": "智能体", "kid": "k", "replicaId": "r"}] * 2
        budget = {**self.budget, "maxTransactionIdUtf8Bytes": 8, "maxKidUtf8Bytes": 1, "maxReplicaIdUtf8Bytes": 1}
        with self.assertRaises(ProofBudgetError):
            admit_replica_proof(receipts=receipts, receipt_wire_bytes=[1, 1], proof_wire_bytes=1, budget=budget)
