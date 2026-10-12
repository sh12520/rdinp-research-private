import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ROWS = [json.loads(line) for line in (DATA / "logical-loss-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class LogicalLossStudyTests(unittest.TestCase):
    def test_D52_R01_complete_balanced_matrix(self):
        self.assertEqual(len(ROWS), 240)
        cells = Counter((row["B"], row["D"], row["R"], row["dropPhase"], row["contractCase"]) for row in ROWS)
        self.assertEqual(len(cells), 48)
        self.assertEqual(set(cells.values()), {5})
        self.assertTrue(all(row["passed"] for row in ROWS))

    def test_D52_R02_in_bound_succeeds_at_exact_cap(self):
        rows = [row for row in ROWS if row["contractCase"] == "IN_BOUND"]
        self.assertEqual(len(rows), 120)
        self.assertTrue(all(row["success"] and row["attempts"] == row["B"] + 1 and row["failures"] == row["B"] for row in rows))

    def test_D52_R03_b_plus_one_fails_closed(self):
        rows = [row for row in ROWS if row["contractCase"] == "B_PLUS_ONE"]
        self.assertEqual(len(rows), 120)
        self.assertTrue(all(not row["success"] and row["attempts"] == row["B"] + 1 for row in rows))
        self.assertTrue(all(row["protocolOutcome"] == "ASSUMPTION_BOUND_EXCEEDED" and row["noFalseCompletion"] for row in rows))

    def test_D52_R04_request_loss_has_zero_bundle_side_effect(self):
        rows = [row for row in ROWS if row["dropPhase"] == "REQUEST"]
        self.assertTrue(all(row["serverBundleCount"] == 0 and row["stateSafe"] for row in rows))

    def test_D52_R05_response_loss_is_idempotent(self):
        rows = [row for row in ROWS if row["dropPhase"] == "RESPONSE"]
        self.assertTrue(all(row["serverBundleCount"] == 1 and row["stateSafe"] for row in rows))

    def test_D52_R06_proxy_events_prove_fault_activation(self):
        self.assertTrue(all(row["eventsCorrect"] for row in ROWS))
        for row in ROWS:
            event = "request_dropped" if row["dropPhase"] == "REQUEST" else "response_dropped"
            self.assertEqual(row["eventCounts"].get(event, 0), row["configuredDrops"])

    def test_D52_R07_harness_is_loopback_and_not_production_api(self):
        proxy = (HERE / "logical_loss_proxy.py").read_text(encoding="utf-8")
        self.assertIn('ThreadingHTTPServer(("127.0.0.1", args.port)', proxy)
        openapi = "\n".join(path.read_text(encoding="utf-8") for path in HERE.parent.parent.glob("*openapi.yaml"))
        self.assertNotIn("/__proxy/", openapi)
        self.assertNotIn("X-RDINP-Transmission-ID", openapi)
        self.assertNotIn("X-RDINP-Attempt", openapi)

    def test_D52_R08_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        bad = [item["path"] for item in manifest["files"] if hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest() != item["sha256"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
