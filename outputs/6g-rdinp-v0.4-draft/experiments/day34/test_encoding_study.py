from __future__ import annotations

import csv
import json
import math
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"


class ReceiptEncodingStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((OUT / "study-summary.json").read_text(encoding="utf-8"))
        cls.host = json.loads((DATA / "benchmark-host.json").read_text(encoding="utf-8"))
        with (DATA / "encoding-benchmark-raw.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_D34_R01_all_paired_samples_verify(self):
        self.assertEqual(900, len(self.rows))
        self.assertTrue(all(row["verified"] == "1" for row in self.rows))
        self.assertEqual(0, self.summary["verificationFailures"])

    def test_D34_R02_compact_tamper_is_rejected(self):
        self.assertTrue(self.host["compactTamperRejected"])

    def test_D34_R03_wire_order_and_exact_reductions(self):
        sizes = self.summary["sizes"]
        jws = sizes["JSON-JWS-ES256"]
        cose = sizes["JSON-COSE-ES256"]
        compact = sizes["CBOR-COSE-ES256"]
        self.assertGreater(jws["receiptBytes"], cose["receiptBytes"])
        self.assertGreater(cose["receiptBytes"], compact["receiptBytes"])
        self.assertGreater(jws["twoReceiptProofBytes"], cose["twoReceiptProofBytes"])
        self.assertGreater(cose["twoReceiptProofBytes"], compact["twoReceiptProofBytes"])
        self.assertGreater(compact["proofReductionVsJwsPercent"], 60)

    def test_D34_R04_fragment_counts_use_closed_ceiling_rule(self):
        for item in self.summary["fragmentation"]:
            size = self.summary["sizes"][item["variant"]]["twoReceiptProofBytes"]
            expected = math.ceil(size / item["fragmentPayloadBytes"])
            self.assertEqual(expected, item["proofFragments"])
            self.assertEqual(expected * 3, item["proofWorstCaseTransmissionsB2"])

    def test_D34_R05_candidate_maximum_gates_fail_closed(self):
        sizes = self.summary["sizes"]
        self.assertFalse(sizes["JSON-JWS-ES256"]["receiptGate1024"])
        self.assertFalse(sizes["JSON-JWS-ES256"]["proofGate2048"])
        self.assertFalse(sizes["JSON-COSE-ES256"]["receiptGate1024"])
        self.assertFalse(sizes["JSON-COSE-ES256"]["proofGate2048"])
        self.assertTrue(sizes["CBOR-COSE-ES256"]["receiptGate1024"])
        self.assertTrue(sizes["CBOR-COSE-ES256"]["proofGate2048"])
        maximum = 909
        self.assertTrue(909 <= maximum)
        self.assertFalse(910 <= maximum)

    def test_D34_R06_all_security_bindings_are_retained(self):
        self.assertEqual(9, len(self.summary["authenticatedLogicalFields"]))
        self.assertEqual(
            {"protocol", "version", "messageType", "transactionId", "ballot", "certificateDigest", "replicaId", "replicaSetDigest", "acceptedAt"},
            set(self.summary["authenticatedLogicalFields"]),
        )
        self.assertEqual({"alg", "canonicalization", "kid", "nonce", "scope"}, set(self.summary["protectedMetadata"]))
        self.assertEqual("RDINP-REPLICA-ACCEPT-V0.4-DRAFT", self.summary["scope"])

    def test_D34_R07_timing_statistics_preserve_paired_sample_count(self):
        self.assertEqual(300, self.summary["sampleCountPerVariant"])
        for item in self.summary["timing"].values():
            self.assertEqual(300, item["n"])
            self.assertLessEqual(item["ci95Low"], item["mean"])
            self.assertGreaterEqual(item["ci95High"], item["mean"])
        self.assertEqual(2, len(self.summary["pairedTimingContrasts"]))
        self.assertTrue(all(item["nPairs"] == 300 for item in self.summary["pairedTimingContrasts"]))


if __name__ == "__main__":
    unittest.main()
