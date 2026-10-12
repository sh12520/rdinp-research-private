import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day49"


class ProtocolRegistryConformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads((ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8"))
        cls.diagnostics = json.loads((DAY / "data" / "freeze-diagnostics.json").read_text(encoding="utf-8"))

    def test_D49_C01_all_freeze_gates_and_diagnostics_are_clean(self):
        self.assertEqual(len(self.registry["checks"]), 9)
        self.assertTrue(all(self.registry["checks"].values()))
        self.assertTrue(all(not value for value in self.diagnostics.values()))

    def test_D49_C02_canonical_receipt_and_admission_contracts(self):
        receipt = next(item for item in self.registry["messageTypes"] if item["messageType"] == "ACCEPT_RECEIPT")
        self.assertEqual((receipt["canonicalArtifact"], receipt["sourceCount"]), ("accept-receipt.schema.json", 1))
        admission = next(item for item in self.registry["messageTypes"] if item["messageType"] == "REPLICATED_RESOURCE_TIMING_ADMISSION")
        self.assertEqual(admission["canonicalArtifact"], "replicated-resource-timing-admission.schema.json")
        endpoint = next(item for item in self.registry["endpoints"] if item["operationId"] == "admitReplicatedResourceTiming")
        self.assertEqual((endpoint["method"], endpoint["path"]), ("POST", "/replicated-resource-timing/admit"))
        binding = (ROOT / "replicated-resource-timing.openapi.yaml").read_text(encoding="utf-8")
        self.assertIn("'./replicated-resource-timing-admission.schema.json'", binding)

    def test_D49_C03_inventory_and_scope_boundary_are_frozen(self):
        self.assertEqual(self.registry["counts"], {
            "messageTypes": 36, "endpoints": 23, "schemas": 35,
            "errorCodes": 50, "stateValues": 112, "signatureScopes": 6,
            "openapiDocuments": 12, "compactBindings": 1,
        })
        self.assertIn("DYNAMIC_AGENT_DISCOVERY", self.registry["excluded"])
        self.assertNotIn("TIMING_ABLATION_COUNTEREXAMPLE", [item["messageType"] for item in self.registry["messageTypes"]])


if __name__ == "__main__":
    unittest.main()
