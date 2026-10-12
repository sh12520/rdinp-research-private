import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day50"
DATA = DAY / "data"


def read_csv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class CrossRuntimeInteropConformanceTests(unittest.TestCase):
    def test_D50_C01_timing_and_digest_outputs_are_exact(self):
        rows = read_csv("timing-interop-results.csv")
        self.assertEqual(len(rows), 432)
        self.assertTrue(all(row["exactMatch"] == "1" and row["digestEqual"] == "1" for row in rows))

    def test_D50_C02_security_negative_controls_and_resource_side_effects(self):
        signatures = read_csv("signature-interop-results.csv")
        self.assertEqual(sum(row["actualVerified"] == "true" for row in signatures), 6)
        self.assertEqual(sum(row["actualVerified"] == "false" for row in signatures), 12)
        resources = json.loads((DATA / "resource-flow-results.json").read_text(encoding="utf-8"))["results"]
        self.assertTrue(all(item["passed"] for item in resources))
        self.assertEqual(resources[2]["stateBefore"], resources[2]["stateAfter"])
        self.assertEqual(resources[3]["stateBefore"], resources[3]["stateAfter"])

    def test_D50_C03_independent_client_and_frozen_scope(self):
        source = (DAY / "independent-client" / "rdinp_client.mjs").read_text(encoding="utf-8")
        self.assertNotIn("replicated_resource_timing", source)
        self.assertNotIn("multi_resource_bundle", source)
        self.assertNotIn("rdinp_crypto", source)
        registry = json.loads((ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8"))
        self.assertIn("DYNAMIC_AGENT_DISCOVERY", registry["excluded"])
        self.assertEqual(len(registry["outcomeErrorMappings"]), 8)


if __name__ == "__main__":
    unittest.main()
