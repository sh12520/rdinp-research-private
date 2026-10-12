"""Static checks for the candidate OpenAPI binding, not an HTTP test."""

import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(yaml is None, "PyYAML is not installed")
class OpenApiCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = yaml.safe_load((ROOT / "negotiation.openapi.yaml").read_text(encoding="utf-8"))

    def test_four_known_peer_routes_and_versions(self):
        self.assertEqual("3.1.0", self.document["openapi"])
        self.assertEqual(4, len(self.document["paths"]))
        self.assertTrue(all(path.startswith("/rdinp/v0.5/") for path in self.document["paths"]))

    def test_local_schema_refs_resolve_to_files(self):
        def walk(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key == "$ref" and child.startswith("./"):
                        self.assertTrue((ROOT / child.split("#", 1)[0]).is_file(), child)
                    walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)
        walk(self.document)

    def test_transport_errors_are_not_authoritative_decisions(self):
        description = self.document["components"]["responses"]["TransportProblem"]["description"]
        self.assertIn("never interpretable as RESOURCE_REJECTED", description)
        for path, operations in self.document["paths"].items():
            if "/intents/" in path or "/commits/" in path:
                self.assertIn("200", operations["post"]["responses"])
                self.assertIn("409", operations["post"]["responses"])

    def test_route_identity_binding_is_explicit_for_both_exchange_operations(self):
        for path, operations in self.document["paths"].items():
            if "/intents/" in path or "/commits/" in path:
                contract = operations["post"]["description"]
                self.assertIn("route negotiationId and phaseId MUST equal", contract)
                self.assertIn("fails closed", contract)

    def test_commit_200_does_not_claim_every_receipt_applied_resources(self):
        path = "/rdinp/v0.5/negotiations/{negotiationId}/commits/{phaseId}"
        description = self.document["paths"][path]["post"]["responses"]["200"]["description"]
        self.assertIn("RESOURCE_COMMITTED", description)
        self.assertIn("COMMIT_NOT_APPLIED", description)
        self.assertIn("recovery evidence", description)


if __name__ == "__main__":
    unittest.main()
