import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day51"
DATA = DAY / "data"
ROWS = [json.loads(line) for line in (DATA / "http-study-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class HttpFaultInteropConformanceTests(unittest.TestCase):
    def test_D51_C01_all_http_scenarios_pass_balanced_matrix(self):
        self.assertEqual(len(ROWS), 160)
        self.assertEqual(set(Counter(row["scenario"] for row in ROWS).values()), {20})
        self.assertTrue(all(row["passed"] for row in ROWS))

    def test_D51_C02_faults_are_activated_with_safe_side_effects(self):
        by_name = {name: [row for row in ROWS if row["scenario"] == name] for name in {
            "S04_CONCURRENT_REORDER", "S06_BUNDLE_DUPLICATE",
            "S07_RESPONSE_LOSS_RETRY", "S08_PARTIAL_BODY_DISCONNECT",
        }}
        self.assertTrue(all(row["actual"].startswith("order-2-") for row in by_name["S04_CONCURRENT_REORDER"]))
        self.assertTrue(all(row["actual"] == "same" for row in by_name["S06_BUNDLE_DUPLICATE"]))
        self.assertTrue(all(row["actual"] == "true/1/1" for row in by_name["S07_RESPONSE_LOSS_RETRY"]))
        self.assertTrue(all(row["actual"] == "0->1" for row in by_name["S08_PARTIAL_BODY_DISCONNECT"]))

    def test_D51_C03_fault_harness_is_not_production_surface(self):
        all_openapi = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*openapi.yaml"))
        self.assertNotIn("/__test/", all_openapi)
        self.assertNotIn("X-RDINP-Test-", all_openapi)
        remediation = json.loads((DATA / "integration-remediation.json").read_text(encoding="utf-8"))
        self.assertEqual(remediation["secondIssue"]["postRepairObservedConsecutivePasses"], 3)


if __name__ == "__main__":
    unittest.main()
