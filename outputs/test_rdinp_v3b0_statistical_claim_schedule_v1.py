import copy
import json
import unittest
from pathlib import Path

from audit_rdinp_v3b0_statistical_claim_schedule_v1 import audit_schedule
from rdinp_v3b0_statistical_math import minimum_n_zero_fail


HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCHEDULE_PATH = HERE / "rdinp-v3b0-statistical-claim-schedule-v1-20260924.json"
SCHEMA_PATH = HERE / "rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json"
INTAKE_PATH = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.json"
INVENTORY_PATH = HERE / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
STATISTICAL_MATH_PATH = HERE / "rdinp_v3b0_statistical_math.py"


def load(path):
    with open(str(path), "r", encoding="utf-8") as stream:
        return json.load(stream)


class StatisticalClaimScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = load(SCHEDULE_PATH)
        cls.schema = load(SCHEMA_PATH)
        cls.intake = load(INTAKE_PATH)
        cls.inventory = load(INVENTORY_PATH)

    def fixture(self, construction="JOINT_D_AND_RMAX"):
        schedule = copy.deepcopy(self.schedule)
        intake = copy.deepcopy(self.intake)
        intake["decisions"]["D1"]["selectedOption"] = "B"
        d7 = intake["decisions"]["D7"]
        d7.update({
            "applicability": "APPLICABLE",
            "targetSuccessProbability": 0.99,
            "familyWiseConfidence": 0.95,
            "claimCountM": 12 if construction == "JOINT_D_AND_RMAX" else 24,
            "independentUnitDefinition": "Synthetic test-only independent block",
            "retryTransitionsPerBlock": 8,
            "plannedBlocksPerClaim": 546 if construction == "JOINT_D_AND_RMAX" else 615,
        })
        schedule["claimConstruction"] = construction
        schedule["coverageMode"] = "FULL_COVERAGE"
        schedule["sampleSizeMethod"] = "ZERO_VIOLATION_BONFERRONI_FIXED_N"
        schedule["sampleSizeMethodEvidenceRef"] = "outputs/rdinp_v3b0_statistical_math.py"
        schedule["runtimeDomain"] = "SYNTHETIC_TEST_ONLY"
        schedule["strata"] = [{
            "stratumId": "S-ALL",
            "runtimeStratumId": "R-ALL",
            "runtimeDefinition": "Synthetic test-only runtime stratum",
            "faultStratumId": "F-ALL",
            "faultDefinition": "Synthetic test-only fault stratum",
        }]
        metrics = ["JOINT_D_RMAX"] if construction == "JOINT_D_AND_RMAX" else ["D", "RMAX"]
        claims = []
        for family in self.inventory["operationFamilies"]:
            for metric in metrics:
                claims.append({
                    "claimId": "C-%s-%s" % (family["operationClassId"], metric),
                    "operationClassId": family["operationClassId"],
                    "stratumId": "S-ALL",
                    "metric": metric,
                })
        schedule["claims"] = claims
        return schedule, intake

    def audit(self, schedule, intake=None, inventory=None):
        return audit_schedule(
            schedule, self.schema, intake or self.intake,
            inventory or self.inventory, SCHEDULE_PATH, INTAKE_PATH, INVENTORY_PATH,
            STATISTICAL_MATH_PATH,
        )

    def test_blank_owner_schedule_is_schema_valid_but_not_ready(self):
        result = self.audit(self.schedule)
        self.assertTrue(result["scheduleSchemaValid"])
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertFalse(result["approved"])
        self.assertFalse(result["protocolDecisionFrozen"])
        self.assertFalse(result["formalHostRunAllowed"])

    def test_joint_route_reconstructs_twelve_claims_without_selecting_owner_record(self):
        schedule, intake = self.fixture("JOINT_D_AND_RMAX")
        result = self.audit(schedule, intake)
        self.assertTrue(result["statisticalScheduleReadyForIndependentReview"], result["errors"])
        self.assertEqual(12, result["observedClaimCount"])
        self.assertEqual(12, result["expectedCandidateCellCount"])
        self.assertEqual("B0_CERT_START", result["resolvedClaims"][0]["requestType"])
        self.assertFalse(result["approved"])

    def test_separate_route_reconstructs_twenty_four_claims(self):
        schedule, intake = self.fixture("SEPARATE_D_AND_RMAX")
        result = self.audit(schedule, intake)
        self.assertTrue(result["statisticalScheduleReadyForIndependentReview"], result["errors"])
        self.assertEqual(24, result["observedClaimCount"])
        self.assertEqual(615, result["sampleSizeAssessment"]["minimumBlocksPerClaim"])
        self.assertTrue(result["sampleSizeAssessment"]["machineChecked"])

    def test_existing_zero_violation_examples_recompute_exactly(self):
        cases = (
            (990000, 950000, 12, 546),
            (990000, 950000, 24, 615),
            (999000, 950000, 12, 5478),
            (999000, 950000, 24, 6171),
        )
        for p_ppm, confidence_ppm, claims, expected_n in cases:
            self.assertEqual(expected_n,
                             minimum_n_zero_fail(p_ppm, confidence_ppm, claims))

    def test_zero_violation_method_rejects_planned_n_below_minimum(self):
        schedule, intake = self.fixture("JOINT_D_AND_RMAX")
        intake["decisions"]["D7"]["plannedBlocksPerClaim"] = 545
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertEqual(546, result["sampleSizeAssessment"]["minimumBlocksPerClaim"])
        self.assertTrue(any("below the exact zero-violation" in error for error in result["errors"]))

    def test_other_owner_registered_method_is_never_reported_as_machine_checked(self):
        schedule, intake = self.fixture()
        schedule["sampleSizeMethod"] = "OTHER_PREREGISTERED_METHOD"
        schedule["sampleSizeMethodEvidenceRef"] = "OWNER-REGISTERED-METHOD-REF"
        result = self.audit(schedule, intake)
        self.assertTrue(result["statisticalScheduleReadyForIndependentReview"], result["errors"])
        self.assertFalse(result["sampleSizeAssessment"]["machineChecked"])
        self.assertEqual("OWNER_METHOD_REFERENCE_PRESENT_NOT_MACHINE_CHECKED",
                         result["sampleSizeAssessment"]["status"])

    def test_duplicate_logical_claim_cell_is_rejected(self):
        schedule, intake = self.fixture()
        schedule["claims"].append(copy.deepcopy(schedule["claims"][0]))
        schedule["claims"][-1]["claimId"] = "C-DUPLICATE-ID-BUT-DIFFERENT"
        intake["decisions"]["D7"]["claimCountM"] = 13
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertTrue(any("duplicate operation/stratum/metric" in error for error in result["errors"]))

    def test_missing_cell_fails_full_coverage(self):
        schedule, intake = self.fixture()
        schedule["claims"].pop()
        intake["decisions"]["D7"]["claimCountM"] = 11
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertTrue(any("do not exactly cover" in error for error in result["errors"]))

    def test_explicit_exclusion_requires_rationale_and_evidence_and_preserves_exact_partition(self):
        schedule, intake = self.fixture()
        excluded = schedule["claims"].pop()
        schedule["coverageMode"] = "EXPLICIT_EXCLUSIONS"
        schedule["excludedCells"] = [{
            "operationClassId": excluded["operationClassId"],
            "stratumId": excluded["stratumId"],
            "metric": excluded["metric"],
            "rationale": "Synthetic test-only exclusion",
            "evidenceRefs": ["TEST-FIXTURE-ONLY"],
        }]
        intake["decisions"]["D7"]["claimCountM"] = 11
        result = self.audit(schedule, intake)
        self.assertTrue(result["statisticalScheduleReadyForIndependentReview"], result["errors"])
        schedule["excludedCells"][0]["evidenceRefs"] = []
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])

    def test_source_hash_mismatch_is_rejected(self):
        schedule, intake = self.fixture()
        schedule["sourceInputs"]["inventorySha256"] = "0" * 64
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertTrue(any("inventorySha256" in error for error in result["errors"]))

    def test_closed_schema_rejects_unrecognized_root_field(self):
        schedule, intake = self.fixture()
        schedule["ownerApprovedByAssistant"] = True
        result = self.audit(schedule, intake)
        self.assertFalse(result["scheduleSchemaValid"])
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertTrue(any("additional property" in error for error in result["errors"]))

    def test_boolean_contract_does_not_accept_integer_zero(self):
        schedule, intake = self.fixture()
        schedule["approved"] = 0
        result = self.audit(schedule, intake)
        self.assertFalse(result["scheduleSchemaValid"])
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])

    def test_claim_count_must_match_explicit_rows(self):
        schedule, intake = self.fixture()
        intake["decisions"]["D7"]["claimCountM"] = 13
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertTrue(any("claimCountM=13" in error for error in result["errors"]))

    def test_separate_route_requires_both_metrics_for_each_candidate_cell(self):
        schedule, intake = self.fixture("SEPARATE_D_AND_RMAX")
        schedule["claims"] = [claim for claim in schedule["claims"] if claim["metric"] != "RMAX"]
        intake["decisions"]["D7"]["claimCountM"] = 12
        result = self.audit(schedule, intake)
        self.assertFalse(result["statisticalScheduleReadyForIndependentReview"])
        self.assertTrue(any("do not exactly cover" in error for error in result["errors"]))

    def test_d1_a_requires_d7_schedule_to_remain_empty(self):
        intake = copy.deepcopy(self.intake)
        intake["decisions"]["D1"]["selectedOption"] = "A"
        intake["decisions"]["D7"]["applicability"] = "NOT_APPLICABLE"
        result = self.audit(copy.deepcopy(self.schedule), intake)
        self.assertTrue(result["statisticalScheduleReadyForIndependentReview"], result["errors"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
