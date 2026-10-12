from __future__ import annotations

import csv
import json
import math
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from proof_budget import ProofBudgetError, admit_replica_proof, utf8_bytes  # noqa: E402


class BoundaryGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((HERE / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        cls.definition = json.loads((HERE / "data" / "grid-definition.json").read_text(encoding="utf-8"))
        with (HERE / "data" / "boundary-grid.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_D35_R01_grid_is_complete_and_ids_are_unique(self):
        self.assertEqual(2916, len(self.rows))
        self.assertEqual(2916, len({row["profileId"] for row in self.rows}))
        self.assertEqual(2916, self.summary["profileCount"])

    def test_D35_R02_all_real_signatures_verify(self):
        self.assertEqual(810, self.definition["signatureChecks"])
        self.assertEqual(0, self.definition["verificationFailures"])

    def test_D35_R03_all_equality_boundaries_accept(self):
        audit = self.summary["boundaryAudit"]
        self.assertEqual(2916, audit["equalityCaseCount"])
        self.assertEqual(audit["equalityCaseCount"], audit["equalityPassCount"])

    def test_D35_R04_all_plus_one_boundaries_reject(self):
        audit = self.summary["boundaryAudit"]
        self.assertEqual(20412, audit["plusOneCaseCount"])
        self.assertEqual(audit["plusOneCaseCount"], audit["plusOneRejectCount"])

    def test_D35_R05_fragment_and_burst_formulas_hold_for_every_profile(self):
        for row in self.rows:
            proof = int(row["learnProofWireBytes"])
            payload = int(row["fragmentPayloadBytes"])
            fragments = math.ceil(proof / payload)
            self.assertEqual(fragments, int(row["proofFragments"]))
            self.assertEqual(
                fragments * (int(row["boundedConsecutiveFragmentLoss"]) + 1),
                int(row["proofWorstCaseTransmissions"]),
            )

    def test_D35_R06_proof_size_is_monotonic_in_quorum(self):
        selected = {}
        for row in self.rows:
            key = (
                row["variant"], int(row["transactionIdUtf8Bytes"]),
                int(row["kidUtf8Bytes"]), int(row["replicaIdUtf8Bytes"]),
                int(row["quorumReceipts"]),
            )
            selected.setdefault(key, int(row["learnProofWireBytes"]))
        bases = {(key[0], key[1], key[2], key[3]) for key in selected}
        for base in bases:
            sizes = [selected[(*base, quorum)] for quorum in (2, 3, 5)]
            self.assertLess(sizes[0], sizes[1])
            self.assertLess(sizes[1], sizes[2])

    def test_D35_R07_candidate_admission_counts_are_exact(self):
        admission = self.summary["candidateAdmission"]
        self.assertEqual(0, admission["JSON-JWS-ES256"]["accepted"])
        self.assertEqual(0, admission["JSON-COSE-ES256"]["accepted"])
        self.assertEqual(498, admission["CBOR-COSE-ES256"]["accepted"])
        self.assertEqual(474, admission["CBOR-COSE-ES256"]["rejected"])

    def test_D35_R08_utf8_caps_count_bytes_not_characters(self):
        self.assertEqual(9, utf8_bytes("智能体"))
        receipt = {"transactionId": "智能体", "kid": "k", "replicaId": "r"}
        budget = {
            "maxAcceptReceiptWireBytes": 10, "maxLearnProofWireBytes": 10,
            "fragmentPayloadBytes": 10, "maxFragmentsPerProof": 1,
            "boundedConsecutiveFragmentLoss": 0, "maxTransactionIdUtf8Bytes": 3,
            "maxKidUtf8Bytes": 1, "maxReplicaIdUtf8Bytes": 1, "maxQuorumReceipts": 2,
        }
        with self.assertRaises(ProofBudgetError):
            admit_replica_proof(receipts=[receipt, receipt], receipt_wire_bytes=[10, 10], proof_wire_bytes=10, budget=budget)

    def test_D35_R09_fixed_vector_is_not_a_universal_upper_bound(self):
        sizes = self.summary["proofSizeSummary"]["CBOR-COSE-ES256"]
        self.assertLessEqual(sizes["minProofBytes"], 909)
        self.assertGreater(sizes["maxProofBytes"], 2048)
        self.assertEqual(3511, sizes["maxProofBytes"])


if __name__ == "__main__":
    unittest.main()
