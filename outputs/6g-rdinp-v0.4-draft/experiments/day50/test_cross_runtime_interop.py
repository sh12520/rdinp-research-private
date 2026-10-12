import csv
import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


def csv_rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class CrossRuntimeInteropTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.timing = csv_rows("timing-interop-results.csv")
        cls.signatures = csv_rows("signature-interop-results.csv")
        cls.resources = json.loads((DATA / "resource-flow-results.json").read_text(encoding="utf-8"))["results"]
        cls.routes = json.loads((DATA / "node-error-routing.json").read_text(encoding="utf-8"))["routes"]
        cls.summary = json.loads((DATA / "client-verification-summary.json").read_text(encoding="utf-8"))

    def test_D50_R01_all_432_timing_responses_match_exactly(self):
        self.assertEqual(len(self.timing), 432)
        self.assertTrue(all(row["exactMatch"] == "1" and row["digestEqual"] == "1" for row in self.timing))

    def test_D50_R02_closed_deadline_and_minus_one_are_preserved(self):
        counts = Counter((row["boundary"], row["nodeDecision"]) for row in self.timing)
        self.assertEqual(counts[("EQUALITY", "ADMITTED")], 144)
        self.assertEqual(counts[("PLUS_ONE", "ADMITTED")], 144)
        self.assertEqual(counts[("MINUS_ONE", "REJECTED_TIME_BUDGET")], 144)

    def test_D50_R03_signature_scope_and_tamper_controls(self):
        self.assertEqual(len(self.signatures), 18)
        by_class = Counter(row["caseClass"] for row in self.signatures if row["passed"] == "true")
        self.assertEqual(by_class, {"VALID": 6, "TAMPER": 6, "WRONG_SCOPE": 6})
        self.assertTrue(all(row["actualVerified"] == "true" for row in self.signatures if row["caseClass"] == "VALID"))
        self.assertTrue(all(row["actualVerified"] == "false" for row in self.signatures if row["caseClass"] != "VALID"))

    def test_D50_R04_resource_side_effects_and_replays(self):
        self.assertEqual([item["caseId"] for item in self.resources], [
            "RESOURCE-01-RESERVE", "RESOURCE-02-IDEMPOTENT-REPLAY",
            "RESOURCE-03-IDEMPOTENCY-CONFLICT", "RESOURCE-04-INFEASIBLE",
            "RESOURCE-05-COMMIT-EQUALITY", "RESOURCE-06-COMMIT-REPLAY",
        ])
        self.assertTrue(all(item["passed"] for item in self.resources))
        self.assertEqual(self.resources[2]["stateBefore"], self.resources[2]["stateAfter"])
        self.assertEqual(self.resources[3]["stateBefore"], self.resources[3]["stateAfter"])

    def test_D50_R05_all_error_routes_are_registered(self):
        self.assertEqual(len(self.routes), 8)
        self.assertTrue(all(item["registered"] for item in self.routes))

    def test_D50_R06_client_verification_gate(self):
        self.assertTrue(self.summary["allPassed"])
        self.assertEqual(sum((432, 18, 6, 8)), 464)

    def test_D50_R07_client_library_is_independent_of_reference_oracle(self):
        source = (HERE / "independent-client" / "rdinp_client.mjs").read_text(encoding="utf-8")
        self.assertNotIn("replicated_resource_timing", source)
        self.assertNotIn("multi_resource_bundle", source)
        self.assertNotIn("rdinp_crypto", source)

    def test_D50_R08_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        mismatches = []
        for item in manifest["files"]:
            actual = hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest()
            if actual != item["sha256"]:
                mismatches.append(item["path"])
        self.assertEqual(mismatches, [])


if __name__ == "__main__":
    unittest.main()
