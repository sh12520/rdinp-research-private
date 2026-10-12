import csv
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REGISTRY = json.loads((ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8"))
DIAGNOSTICS = json.loads((HERE / "data" / "freeze-diagnostics.json").read_text(encoding="utf-8"))


class ProtocolRegistryTests(unittest.TestCase):
    def test_D49_R01_frozen_inventory_counts(self):
        self.assertEqual(REGISTRY["counts"], {
            "messageTypes": 36, "endpoints": 23, "schemas": 35,
            "errorCodes": 50, "stateValues": 112, "signatureScopes": 6,
            "openapiDocuments": 12, "compactBindings": 1,
        })

    def test_D49_R02_every_freeze_gate_is_true(self):
        self.assertTrue(all(REGISTRY["checks"].values()))

    def test_D49_R03_message_types_and_operations_are_unique(self):
        message_types = [item["messageType"] for item in REGISTRY["messageTypes"]]
        operations = [item["operationId"] for item in REGISTRY["endpoints"]]
        self.assertEqual(len(message_types), len(set(message_types)))
        self.assertEqual(len(operations), len(set(operations)))
        self.assertNotIn(None, operations)

    def test_D49_R04_all_schemas_have_explicit_disposition(self):
        self.assertTrue(all(item["disposition"] != "UNCLASSIFIED" for item in REGISTRY["schemas"]))
        counts = Counter(item["disposition"] for item in REGISTRY["schemas"])
        self.assertEqual(counts["OPENAPI_BOUND"], 30)
        self.assertEqual(sum(counts.values()), 35)

    def test_D49_R05_external_references_and_diagnostics_are_clean(self):
        self.assertEqual(DIAGNOSTICS, {"brokenRefs": [], "duplicateOperationIds": [], "messageTypeCollisions": {}, "unclassifiedSchemas": []})

    def test_D49_R06_error_codes_and_outcome_mapping_are_closed(self):
        errors = REGISTRY["errorCodes"]
        self.assertEqual(len(errors), len(set(errors)))
        self.assertIn("PROOF_FRAGMENT_COUNT_MISMATCH", errors)
        self.assertTrue(all(item["errorCode"] in errors for item in REGISTRY["outcomeErrorMappings"]))

    def test_D49_R07_all_declared_versions_are_canonical(self):
        for path in list(ROOT.glob("*.schema.json")) + list(ROOT.glob("*openapi.yaml")) + [ROOT / "openapi.yaml"]:
            self.assertNotIn("0.4.0-draft", path.read_text(encoding="utf-8"), path.name)

    def test_D49_R08_accept_receipt_has_one_schema_source(self):
        receipt = next(item for item in REGISTRY["messageTypes"] if item["messageType"] == "ACCEPT_RECEIPT")
        self.assertEqual(receipt["canonicalArtifact"], "accept-receipt.schema.json")
        self.assertEqual(receipt["sourceCount"], 1)
        terminal = json.loads((ROOT / "replicated-resource-terminal-evidence.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(terminal["$defs"]["acceptReceipt"]["$ref"], "./accept-receipt.schema.json")

    def test_D49_R09_timing_admission_has_dedicated_contract(self):
        admission = json.loads((ROOT / "experiments" / "day46" / "data" / "representative-admission.json").read_text(encoding="utf-8"))
        self.assertEqual(admission["messageType"], "REPLICATED_RESOURCE_TIMING_ADMISSION")
        self.assertTrue(admission["admitted"] and admission["prepareAllowed"])
        binding = (ROOT / "replicated-resource-timing.openapi.yaml").read_text(encoding="utf-8")
        self.assertIn("'./replicated-resource-timing-admission.schema.json'", binding)

    def test_D49_R10_dynamic_discovery_is_explicitly_out_of_scope(self):
        self.assertIn("DYNAMIC_AGENT_DISCOVERY", REGISTRY["excluded"])
        self.assertTrue(REGISTRY["checks"]["dynamicDiscoveryExcluded"])


if __name__ == "__main__":
    unittest.main()
