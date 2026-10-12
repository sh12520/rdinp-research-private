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
from proof_timing import ProofTimingError, calculate_proof_timing  # noqa: E402


class ProofTimingGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((HERE / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        cls.definition = json.loads((HERE / "data" / "grid-definition.json").read_text(encoding="utf-8"))
        with (HERE / "data" / "timing-grid.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_D36_R01_grid_is_complete_and_unique(self):
        self.assertEqual(6912, len(self.rows))
        self.assertEqual(6912, len({row["profileId"] for row in self.rows}))

    def test_D36_R02_formula_matches_every_profile(self):
        for row in self.rows:
            fragments = math.ceil(int(row["proofWireBytes"]) / int(row["fragmentPayloadBytes"]))
            one = int(row["boundedConsecutiveFragmentLoss"]) * int(row["fragmentRetryIntervalMs"]) + int(row["maxSuccessfulFragmentRoundTripMs"]) + 2 * int(row["clockErrorMs"])
            proof = int(row["certifiedEncodeMs"]) + fragments * one + int(row["maxReassemblyMs"]) + int(row["certifiedVerifyMs"]) + int(row["certifiedPersistMs"])
            total = int(row["otherRecoveryPhasesBoundMs"]) + proof
            self.assertEqual(fragments, int(row["proofFragments"]))
            self.assertEqual(one, int(row["oneFragmentBoundMs"]))
            self.assertEqual(proof, int(row["proofDeliveryBoundMs"]))
            self.assertEqual(total, int(row["totalRecoveryBoundMs"]))

    def test_D36_R03_deadline_equality_always_accepts(self):
        self.assertEqual(6912, self.summary["boundaryResults"]["deadlineEqualityAccepted"])
        self.assertTrue(all(row["equalityAdmitted"] == "1" for row in self.rows))

    def test_D36_R04_deadline_minus_one_always_rejects(self):
        self.assertEqual(6912, self.summary["boundaryResults"]["deadlineMinusOneRejected"])
        self.assertTrue(all(row["minusOneRejected"] == "1" for row in self.rows))

    def test_D36_R05_b_plus_one_always_reports_assumption_breach(self):
        self.assertEqual(6912, self.summary["boundaryResults"]["bPlusOneAssumptionRejected"])

    def test_D36_R06_fixed_100ms_admission_count_is_exact(self):
        self.assertEqual(4671, self.summary["fixed100msAdmission"]["accepted"])
        self.assertEqual(2241, self.summary["fixed100msAdmission"]["rejected"])

    def test_D36_R07_declared_fragment_mismatch_is_invalid(self):
        contract = json.loads((HERE / "data" / "timing-contract-vector.json").read_text(encoding="utf-8"))
        contract["proofFragments"] += 1
        with self.assertRaises(ProofTimingError) as raised:
            calculate_proof_timing(contract)
        self.assertEqual("PROOF_TIMING_PROFILE_INVALID", raised.exception.code)

    def test_D36_R08_each_primitive_bound_is_monotonic(self):
        contract = json.loads((HERE / "data" / "timing-contract-vector.json").read_text(encoding="utf-8"))
        baseline = calculate_proof_timing(contract)["totalRecoveryBoundMs"]
        for field in (
            "fragmentRetryIntervalMs", "maxSuccessfulFragmentRoundTripMs", "clockErrorMs",
            "certifiedEncodeMs", "maxReassemblyMs", "certifiedVerifyMs",
            "certifiedPersistMs", "otherRecoveryPhasesBoundMs",
        ):
            changed = dict(contract); changed[field] += 1
            with self.subTest(field=field):
                self.assertGreater(calculate_proof_timing(changed)["totalRecoveryBoundMs"], baseline)

    def test_D36_R09_loss_wait_and_success_rtt_are_not_double_counted(self):
        contract = json.loads((HERE / "data" / "timing-contract-vector.json").read_text(encoding="utf-8"))
        result = calculate_proof_timing(contract)
        expected = contract["boundedConsecutiveFragmentLoss"] * contract["fragmentRetryIntervalMs"] + contract["maxSuccessfulFragmentRoundTripMs"] + 2 * contract["clockErrorMs"]
        self.assertEqual(expected, result["oneFragmentBoundMs"])


if __name__ == "__main__":
    unittest.main()
