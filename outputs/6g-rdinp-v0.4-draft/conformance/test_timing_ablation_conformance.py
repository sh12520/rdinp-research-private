import csv
import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day48" / "data"


class TimingAblationConformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (DAY / "ablation-results.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.witnesses = json.loads((DAY / "minimal-counterexamples.json").read_text(encoding="utf-8"))

    def test_D48_C01_unconditional_and_conditional_activation(self):
        counts = Counter(r["ablationId"] for r in self.rows if r["counterexampleFound"] == "1")
        self.assertEqual([counts[k] for k in (
            "A01_NORMAL_ONLY_ADMISSION", "A02_DROP_SECOND_PROOF_REPLAY",
            "A03_DROP_TERMINAL_ACK", "A05_OPEN_DEADLINE_BOUNDARY",
        )], [576, 576, 576, 576])
        self.assertEqual(counts["A04_DROP_CLOCK_MARGIN"], 288)
        self.assertEqual(counts["A06_SPLIT_DATA_ACK_LOSS_BUDGET"], 384)

    def test_D48_C02_each_ablation_has_a_constructive_witness(self):
        self.assertEqual(len(self.witnesses), 6)
        for name, item in self.witnesses.items():
            result = item["ablation"]
            self.assertTrue(result["counterexampleFound"], name)
            if name == "A05_OPEN_DEADLINE_BOUNDARY":
                self.assertEqual(result["failureMarginMs"], 0)
                self.assertNotEqual(result["expectedOutcome"], result["flawedOutcome"])
            else:
                self.assertGreater(result["correctActualMs"], result["flawedDeadlineMs"])

    def test_D48_C03_ablation_evidence_is_not_a_runtime_endpoint(self):
        binding = (ROOT / "replicated-resource-timing.openapi.yaml").read_text(encoding="utf-8")
        self.assertNotIn("TIMING_ABLATION_COUNTEREXAMPLE", binding)
        self.assertNotIn("/ablations/", binding)


if __name__ == "__main__":
    unittest.main()
