import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day52"
ROWS = [json.loads(line) for line in (DAY / "data" / "logical-loss-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class LogicalLossProxyConformanceTests(unittest.TestCase):
    def test_D52_C01_complete_matrix_and_exact_retry_cap(self):
        cells = Counter((row["B"], row["D"], row["R"], row["dropPhase"], row["contractCase"]) for row in ROWS)
        self.assertEqual(len(ROWS), 240)
        self.assertEqual(len(cells), 48)
        self.assertEqual(set(cells.values()), {5})
        self.assertTrue(all(row["passed"] and row["attempts"] == row["B"] + 1 for row in ROWS))

    def test_D52_C02_bounded_success_and_breach_side_effects(self):
        in_bound = [row for row in ROWS if row["contractCase"] == "IN_BOUND"]
        breaches = [row for row in ROWS if row["contractCase"] == "B_PLUS_ONE"]
        self.assertTrue(all(row["success"] and row["protocolOutcome"] in {"ADMITTED", "BUNDLE_RESERVED"} for row in in_bound))
        self.assertTrue(all(not row["success"] and row["protocolOutcome"] == "ASSUMPTION_BOUND_EXCEEDED" and row["noFalseCompletion"] for row in breaches))
        self.assertTrue(all(row["stateSafe"] and row["eventsCorrect"] for row in ROWS))
        self.assertTrue(all(row["serverBundleCount"] == 0 for row in ROWS if row["dropPhase"] == "REQUEST"))
        self.assertTrue(all(row["serverBundleCount"] == 1 for row in ROWS if row["dropPhase"] == "RESPONSE"))

    def test_D52_C03_proxy_controls_are_isolated_and_claim_is_bounded(self):
        all_openapi = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*openapi.yaml"))
        self.assertNotIn("/__proxy/", all_openapi)
        self.assertNotIn("X-RDINP-Transmission-ID", all_openapi)
        self.assertNotIn("X-RDINP-Attempt", all_openapi)
        question = (DAY / "research-question.md").read_text(encoding="utf-8")
        self.assertIn("不能称为IP分组丢包", question)
        self.assertIn("不是无线WCET", (DAY / "analysis-output" / "stats-appendix.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
