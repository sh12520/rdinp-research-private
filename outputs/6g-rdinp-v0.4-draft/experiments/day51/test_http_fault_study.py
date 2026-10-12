import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ROWS = [json.loads(line) for line in (DATA / "http-study-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class HttpFaultStudyTests(unittest.TestCase):
    def test_D51_R01_complete_balanced_matrix(self):
        self.assertEqual(len(ROWS), 160)
        self.assertEqual(set(Counter(row["scenario"] for row in ROWS).values()), {20})
        self.assertTrue(all(row["passed"] for row in ROWS))

    def test_D51_R02_closed_deadline_http_semantics(self):
        equality = [row for row in ROWS if row["scenario"] == "S01_DEADLINE_EQUALITY"]
        minus = [row for row in ROWS if row["scenario"] == "S02_DEADLINE_MINUS_ONE"]
        self.assertTrue(all(row["actual"] == "200/ADMITTED" for row in equality))
        self.assertTrue(all(row["actual"] == "200/REJECTED_TIME_BUDGET" for row in minus))

    def test_D51_R03_reordering_is_observed_not_assumed(self):
        rows = [row for row in ROWS if row["scenario"] == "S04_CONCURRENT_REORDER"]
        self.assertTrue(all(row["actual"].startswith(f"order-2-{row['trial']}>order-1-{row['trial']}") for row in rows))

    def test_D51_R04_response_loss_recovers_one_reservation(self):
        rows = [row for row in ROWS if row["scenario"] == "S07_RESPONSE_LOSS_RETRY"]
        self.assertTrue(all(row["actual"] == "true/1/1" for row in rows))

    def test_D51_R05_partial_body_has_zero_side_effect(self):
        rows = [row for row in ROWS if row["scenario"] == "S08_PARTIAL_BODY_DISCONNECT"]
        self.assertTrue(all(row["actual"] == "0->1" for row in rows))

    def test_D51_R06_harness_is_loopback_and_not_in_openapi(self):
        server = (HERE / "http_server.py").read_text(encoding="utf-8")
        self.assertIn('("127.0.0.1", args.port)', server)
        openapi = "\n".join(path.read_text(encoding="utf-8") for path in HERE.parent.parent.glob("*openapi.yaml"))
        self.assertNotIn("/__test/", openapi)
        self.assertNotIn("X-RDINP-Test-", openapi)

    def test_D51_R07_first_integration_failure_is_not_overexplained(self):
        item = json.loads((DATA / "integration-remediation.json").read_text(encoding="utf-8"))
        self.assertEqual(item["firstObservedExitCode"], 1)
        self.assertTrue(item["rootCause"].startswith("UNRESOLVED"))
        self.assertEqual(item["rerunPassed"], 160)

    def test_D51_R08_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        bad = [item["path"] for item in manifest["files"] if hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest() != item["sha256"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
