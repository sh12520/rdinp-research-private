import copy
import json
import unittest
from pathlib import Path

from audit_rdinp_v3b0_owner_decision_intake_v2 import audit_intake


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
INTAKE_PATH = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.json"
SCHEMA_PATH = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.schema.json"
REGISTER_PATH = REPO_ROOT / "outputs/rdinp-v3b0-freeze-decision-register-v1-20260924.md"


def read_json(path):
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def fill_common(record, selection=None):
    if selection is not None:
        record["selectedOption"] = selection
    record["rationale"] = "Synthetic unit-test fixture only; not an owner decision."
    record["recordedBy"] = "synthetic-test-fixture"
    record["recordedAtUtc"] = "2026-09-24T12:00:00Z"
    record["evidenceRefs"] = ["fixture://sha256/" + "a" * 64]


def complete_fixture(template, d1="A", d3="A"):
    record = copy.deepcopy(template)
    decisions = record["decisions"]
    for key in ("D1", "D4", "D5", "D6", "D8", "D9"):
        fill_common(decisions[key], decisions[key]["options"][0])
    fill_common(decisions["D1"], d1)

    fill_common(decisions["D2"], "UNIFIED_RTO_PROFILE")
    decisions["D2"]["operationProfiles"] = [{
        "operationClass": "ALL",
        "rtoNs": "250000000",
        "maxAttempts": 9,
        "phaseDeadlineNs": "2250000000",
    }]

    fill_common(decisions["D3"], d3)
    decisions["D3"].update({
        "runtimeDomain": "synthetic test domain; not a real runtime claim",
        "dispatchLagBoundNs": "100000",
        "successfulCompletionBoundNs": "70000000",
        "semanticToLatchReserveBoundNs": "1000000",
    })

    d7 = decisions["D7"]
    d7["applicability"] = "NOT_APPLICABLE" if d1 == "A" else "APPLICABLE"
    d7["rationale"] = "Synthetic unit-test fixture only; not an owner decision."
    d7["recordedBy"] = "synthetic-test-fixture"
    d7["recordedAtUtc"] = "2026-09-24T12:00:00Z"
    d7["evidenceRefs"] = ["fixture://sha256/" + "b" * 64]
    if d7["applicability"] == "APPLICABLE":
        d7.update({
            "targetSuccessProbability": 0.99,
            "familyWiseConfidence": 0.95,
            "claimCountM": 12,
            "independentUnitDefinition": "one independent synthetic block",
            "retryTransitionsPerBlock": 8,
            "plannedBlocksPerClaim": 546,
        })

    d10 = decisions["D10"]
    d10.update({
        "selectedOptions": ["A"],
        "rationale": "Synthetic unit-test fixture only; not an owner decision.",
        "recordedBy": "synthetic-test-fixture",
        "recordedAtUtc": "2026-09-24T12:00:00Z",
        "evidenceRefs": ["fixture://sha256/" + "c" * 64],
        "trustRootAndAuthority": "synthetic fixture",
        "revocationAndRotationPolicy": "synthetic fixture",
        "implementationProvenancePolicy": "synthetic fixture",
    })

    d11 = decisions["D11"]
    d11["recordedBy"] = "synthetic-test-fixture"
    d11["recordedAtUtc"] = "2026-09-24T12:00:00Z"
    for name in (
        "attemptRetirement", "receiveProcessingAdmission", "terminalLinearization",
        "rtoRetirementEndpoint", "operationDeadlineEndpoint", "rmaxEndpoint",
        "serverStateConsistency", "finishReadLatchRelation",
    ):
        axis = d11[name]
        axis["selectedOption"] = axis["options"][0]
        axis["rationale"] = "Synthetic unit-test fixture only; not an owner decision."
        axis["evidenceRefs"] = ["fixture://sha256/" + "d" * 64]
    d11["receiveProcessingAdmission"].update({
        "executionReserveNs": None,
        "reserveEvidenceRef": None,
    })
    return record


class OwnerDecisionIntakeAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = read_json(INTAKE_PATH)
        cls.schema = read_json(SCHEMA_PATH)

    def audit(self, record, register_path=REGISTER_PATH):
        return audit_intake(record, self.schema, register_path)

    def test_blank_form_is_schema_valid_but_incomplete(self):
        result = self.audit(self.template)
        self.assertTrue(result["schemaValid"])
        self.assertFalse(result["completeForIndependentReview"])
        self.assertFalse(result["approved"])
        self.assertFalse(result["protocolDecisionFrozen"])
        self.assertFalse(result["formalHostRunAllowed"])
        self.assertTrue(any("D1.selectedOption" in error for error in result["errors"]))

    def test_complete_synthetic_fixture_is_review_ready_not_approved(self):
        result = self.audit(complete_fixture(self.template))
        self.assertTrue(result["schemaValid"], result["errors"])
        self.assertTrue(result["completeForIndependentReview"], result["errors"])
        self.assertFalse(result["approved"])
        self.assertFalse(result["protocolDecisionFrozen"])
        self.assertFalse(result["formalHostRunAllowed"])

    def test_d1_d3_claim_route_must_match(self):
        record = complete_fixture(self.template, d1="A", d3="B")
        result = self.audit(record)
        self.assertTrue(any("D1=A" in error and "D3=A" in error for error in result["errors"]))

    def test_d1_d7_statistical_applicability_must_match(self):
        record = complete_fixture(self.template, d1="B", d3="B")
        record["decisions"]["D7"]["applicability"] = "NOT_APPLICABLE"
        result = self.audit(record)
        self.assertTrue(any("D7.applicability must be APPLICABLE" in error for error in result["errors"]))

    def test_malformed_d7_fails_closed_without_raising(self):
        record = complete_fixture(self.template, d1="B", d3="B")
        record["decisions"]["D7"] = "not-an-object"
        result = self.audit(record)
        self.assertFalse(result["schemaValid"])
        self.assertFalse(result["completeForIndependentReview"])
        self.assertFalse(result["approved"])
        self.assertTrue(result["errors"])

    def test_d8_full_worst_path_requires_eight_retry_transitions(self):
        record = complete_fixture(self.template, d1="B", d3="B")
        record["decisions"]["D7"]["retryTransitionsPerBlock"] = 7
        result = self.audit(record)
        self.assertTrue(any("D8=A requires" in error for error in result["errors"]))

    def test_d8_full_worst_path_allows_more_than_eight_transitions(self):
        record = complete_fixture(self.template, d1="B", d3="B")
        record["decisions"]["D7"]["retryTransitionsPerBlock"] = 9
        result = self.audit(record)
        self.assertTrue(result["completeForIndependentReview"], result["errors"])

    def test_hard_bound_route_requires_both_bounds(self):
        record = complete_fixture(self.template)
        record["decisions"]["D3"]["dispatchLagBoundNs"] = None
        result = self.audit(record)
        self.assertTrue(any("dispatchLagBoundNs is required" in error for error in result["errors"]))

    def test_each_d11_axis_requires_evidence(self):
        record = complete_fixture(self.template)
        record["decisions"]["D11"]["serverStateConsistency"]["evidenceRefs"] = []
        result = self.audit(record)
        self.assertTrue(any("serverStateConsistency.evidenceRefs" in error for error in result["errors"]))

    def test_receive_processing_reserve_option_requires_bound_and_evidence(self):
        record = complete_fixture(self.template)
        receive = record["decisions"]["D11"]["receiveProcessingAdmission"]
        receive["selectedOption"] = "C_RECEIVE_PLUS_EXECUTION_RESERVE"
        receive["executionReserveNs"] = "0"
        receive["reserveEvidenceRef"] = None
        result = self.audit(record)
        self.assertTrue(any("positive integer" in error for error in result["errors"]))
        self.assertTrue(any("reserveEvidenceRef" in error for error in result["errors"]))

    def test_record_timestamp_must_be_real_utc(self):
        record = complete_fixture(self.template)
        record["decisions"]["D1"]["recordedAtUtc"] = "2026-02-30T12:00:00Z"
        result = self.audit(record)
        self.assertTrue(any("real UTC timestamp" in error for error in result["errors"]))

    def test_wrong_register_file_does_not_pass_pin_check(self):
        result = self.audit(complete_fixture(self.template), HERE / "rdinp-v3b0-owner-decision-intake-guide-v2-20260924.md")
        self.assertTrue(any("sourceDecisionRegister.sha256" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
