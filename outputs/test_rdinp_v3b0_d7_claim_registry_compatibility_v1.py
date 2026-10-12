import json
import unittest
from pathlib import Path

from audit_rdinp_v3b0_d7_claim_registry_compatibility_v1 import audit


HERE = Path(__file__).resolve().parent
SCHEDULE_SCHEMA = HERE / "rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json"
REGISTRY_SCHEMA = HERE / "rdinp-v3b0-registered-claim-registry.schema.json"
INTAKE_SCHEMA = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.schema.json"


def load(path):
    with open(str(path), "r", encoding="utf-8") as stream:
        return json.load(stream)


class D7ClaimRegistryCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = load(SCHEDULE_SCHEMA)
        cls.registry = load(REGISTRY_SCHEMA)
        cls.intake = load(INTAKE_SCHEMA)
        cls.paths = [
            ("schedule", SCHEDULE_SCHEMA),
            ("registry", REGISTRY_SCHEMA),
            ("intake", INTAKE_SCHEMA),
        ]

    def test_metric_names_have_explicit_registry_mapping(self):
        result = audit(self.schedule, self.registry, self.intake, self.paths)
        mappings = {item["scheduleMetric"]: item["registryClaimMetric"]
                    for item in result["scheduleToRegistryMetricMap"]}
        self.assertEqual({
            "JOINT_D_RMAX": "JOINT_D_AND_RMAX",
            "D": "RETRY_DISPATCH_LAG",
            "RMAX": "SUCCESSFUL_RESPONSE_LATENCY",
        }, mappings)
        self.assertTrue(all(item["sourcePresent"] and item["targetPresent"]
                            for item in result["scheduleToRegistryMetricMap"]))

    def test_fault_stratum_is_a_real_v1_registry_blocker(self):
        result = audit(self.schedule, self.registry, self.intake, self.paths)
        self.assertFalse(result["compatibleForFrozenRegistry"])
        self.assertEqual(["faultStratumId"], result["missingRegistryClaimFields"])
        self.assertIn("faultStratumId", " ".join(result["errors"]))
        self.assertFalse(result["formalHostRunAllowed"])

    def test_d7_aggregate_fields_are_not_silently_lost(self):
        result = audit(self.schedule, self.registry, self.intake, self.paths)
        gaps = {item["d7Field"]: item["registryRepresentation"]
                for item in result["d7FieldsRequiringAggregateOrExpansionRules"]}
        self.assertIn("targetSuccessProbability", gaps)
        self.assertIn("familyWiseConfidence", gaps)
        self.assertIn("claimCountM", gaps)
        self.assertIn("plannedBlocksPerClaim", gaps)
        self.assertIn("retryTransitionsPerBlock", gaps)

    def test_review_report_never_approves_or_freezes(self):
        result = audit(self.schedule, self.registry, self.intake, self.paths)
        self.assertFalse(result["approved"])
        self.assertFalse(result["protocolDecisionFrozen"])
        self.assertTrue(result["notAnApproval"])
        self.assertTrue(result["notAReleaseManifest"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
