import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day53"
ROWS = [json.loads(line) for line in (DAY / "data" / "udp-datagram-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class UdpDatagramConformanceTests(unittest.TestCase):
    def test_D53_C01_semantic_matrix_is_complete_and_safe(self):
        cells = Counter((row["B"], row["D"], row["R"], row["dropPhase"], row["contractCase"]) for row in ROWS)
        self.assertEqual(len(ROWS), 144)
        self.assertEqual(len(cells), 48)
        self.assertEqual(set(cells.values()), {3})
        self.assertTrue(all(row["semanticPassed"] and row["stateSafe"] and row["eventsCorrect"] for row in ROWS))
        self.assertTrue(all(row["attempts"] == row["B"] + 1 for row in ROWS))

    def test_D53_C02_timer_gap_is_exposed_not_hidden(self):
        positive = [row for row in ROWS if row["contractCase"] == "IN_BOUND" and row["B"] > 0]
        self.assertEqual(len(positive), 48)
        self.assertEqual({row["inBoundTimerGapMs"] for row in positive}, {80, 160})
        summary = json.loads((DAY / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["timingIntegrationGate"], "BLOCKED_UNSPECIFIED_LOSS_DETECTION_TIMEOUT")

    def test_D53_C03_udp_harness_and_claim_are_isolated(self):
        all_openapi = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*openapi.yaml"))
        self.assertNotIn("/__udp_proxy/", all_openapi)
        capability = json.loads((DAY / "data" / "environment-capability.json").read_text(encoding="utf-8"))
        self.assertFalse(capability["tcNetemExecutable"])
        self.assertIn("must not be reported as kernel", capability["claimBoundary"])


if __name__ == "__main__":
    unittest.main()
