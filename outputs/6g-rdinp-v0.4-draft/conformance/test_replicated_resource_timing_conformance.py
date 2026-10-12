import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day46"


class ReplicatedResourceTimingConformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads((DAY / "data" / "representative-profile.json").read_text(encoding="utf-8"))
        cls.result = json.loads((DAY / "data" / "representative-result.json").read_text(encoding="utf-8"))
        with (DAY / "data" / "timing-grid.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_D46_C01_profile_result_binding_and_max_branch(self):
        self.assertEqual(self.profile["profileId"], self.result["profileId"])
        bounds = self.result["bounds"]
        self.assertEqual(bounds["certifiedDeadlineBoundMs"], max(
            bounds["normalBoundMs"], bounds["coordinatorRecoveryBoundMs"], bounds["resourceRecoveryBoundMs"]
        ))

    def test_D46_C02_exact_and_minus_one_deadline_semantics(self):
        equality = [r for r in self.rows if r["scenario"] == "S06_DEADLINE_EQUALITY"]
        minus_one = [r for r in self.rows if r["scenario"] == "S07_DEADLINE_MINUS_ONE"]
        self.assertTrue(all(r["outcome"] == "COMMIT" and r["terminalTimeMs"] == r["deadlineMs"] for r in equality))
        self.assertTrue(all(r["outcome"] == "REJECTED_TIME_BUDGET" and r["prepareSent"] == "0" for r in minus_one))

    def test_D46_C03_assumption_breach_never_claims_completion(self):
        breach = [r for r in self.rows if r["scenario"] == "S09_PROOF_LOSS_B_PLUS_ONE"]
        self.assertEqual(len(breach), 576)
        self.assertTrue(all(r["guaranteeApplicable"] == "0" and r["noFalseCompletion"] == "1" for r in breach))
        self.assertTrue(all(r["outcome"] == "ASSUMPTION_BOUND_EXCEEDED" and r["terminalAtomic"] == "0" for r in breach))


if __name__ == "__main__":
    unittest.main()
