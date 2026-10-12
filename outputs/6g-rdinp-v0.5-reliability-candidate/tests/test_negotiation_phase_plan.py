import copy
import json
import unittest
from pathlib import Path

from negotiation_phase_plan import validate_plan
from jcs_integer_profile import MAX_SAFE


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "b2-four-phase-shared-clock-candidate.json"
SCHEMA = ROOT / "negotiation-phase-plan.schema.json"


class FourPhasePlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_is_arithmetically_consistent_but_not_qualified(self):
        self.assertEqual([], validate_plan(self.plan))
        self.assertEqual("OPEN", self.plan["resourceLeaseProofStatus"])

    def test_b_plus_one_in_any_phase_fails(self):
        self.plan["phases"][2]["maxAttempts"] = 3
        self.assertIn("phases[2] maxAttempts must equal the two-direction bound",
                      validate_plan(self.plan))

    def test_missing_replay_and_wrong_message_family_fail(self):
        self.plan["phases"][1]["phaseId"] = "COMMIT_INITIAL"
        self.assertIn("phases[1] message family/order mismatch", validate_plan(self.plan))
        self.plan["phases"].pop()
        self.assertIn("phases must contain exactly four ordered exchanges", validate_plan(self.plan))

    def test_boundary_deadline_and_lease_fail_closed(self):
        self.plan["terminalDeadlineMs"] = 1950
        self.assertIn("terminalDeadlineMs must strictly exceed four phase deadlines plus transitions",
                      validate_plan(self.plan))
        self.plan["terminalDeadlineMs"] = 2000
        self.plan["resourceLeaseMs"] = 2000
        self.assertTrue(any("resourceLeaseMs must strictly exceed" in error
                            for error in validate_plan(self.plan)))

    def test_rejection_branch_stops_after_intent_replay(self):
        self.assertEqual(36, self.plan["rejectMaxWireDatagrams"])
        self.plan["rejectTerminalDeadlineMs"] = 970
        self.assertIn("rejectTerminalDeadlineMs must strictly exceed two intent-phase deadlines plus transition",
                      validate_plan(self.plan))
        self.plan["rejectTerminalDeadlineMs"] = 1000
        self.plan["rejectMaxWireDatagrams"] = 72
        self.assertIn("rejectMaxWireDatagrams must equal 2*sum(intent maxAttempts)",
                      validate_plan(self.plan))

    def test_wire_budget_and_release_arithmetic(self):
        self.plan["maxWireDatagrams"] = 71
        self.assertIn("maxWireDatagrams must equal 2*sum(maxAttempts)", validate_plan(self.plan))
        self.plan["maxWireDatagrams"] = 72
        self.plan["resourceReleaseDeadlineMs"] = 2149
        self.assertIn("resourceReleaseDeadlineMs must equal lease plus release budget",
                      validate_plan(self.plan))

    def test_unknown_and_boolean_fields_fail(self):
        self.plan["extra"] = 1
        self.assertTrue(validate_plan(self.plan))
        self.plan.pop("extra")
        self.plan["phases"][0]["maxAttempts"] = True
        self.assertTrue(any("phases[0].maxAttempts must be a positive integer <= 9007199254740991"
                            in error for error in validate_plan(self.plan)))

    def test_input_integer_above_cross_runtime_safe_limit_fails(self):
        self.plan["phases"][0]["retryIntervalMs"] = MAX_SAFE + 1
        errors = validate_plan(self.plan)
        self.assertTrue(any("retryIntervalMs must be a positive integer" in error and
                            "cross-runtime exact bound" in error for error in errors))

    def test_derived_arithmetic_cannot_exceed_cross_runtime_safe_limit(self):
        phase = self.plan["phases"][0]
        phase["retryIntervalMs"] = MAX_SAFE
        phase["cleanExchangeBudgetMs"] = MAX_SAFE
        phase["completionGuardMs"] = MAX_SAFE
        phase["phaseDeadlineMs"] = MAX_SAFE
        errors = validate_plan(self.plan)
        self.assertTrue(any("computed completionGuardMs exceeds" in error for error in errors))

        self.plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for phase in self.plan["phases"]:
            phase["retryIntervalMs"] = 1
            phase["cleanExchangeBudgetMs"] = 1
            phase["completionGuardMs"] = phase["maxAttempts"]
            phase["phaseDeadlineMs"] = MAX_SAFE
        errors = validate_plan(self.plan)
        self.assertTrue(any("computed total phase budget exceeds" in error for error in errors))

        self.plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.plan["resourceLeaseMs"] = MAX_SAFE
        self.plan["resourceReleaseBudgetMs"] = 1
        self.plan["resourceReleaseDeadlineMs"] = MAX_SAFE
        errors = validate_plan(self.plan)
        self.assertTrue(any("computed resourceReleaseDeadlineMs exceeds" in error
                            for error in errors))

    def test_json_schema_positive_and_negative(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)
        self.assertEqual([], list(validator.iter_errors(self.plan)))
        for mutation in (lambda p: p.pop("phases"),
                         lambda p: p.update({"qualificationStatus": "HOST_QUALIFIED"}),
                         lambda p: p["phases"][0].update({"extra": 1}),
                         lambda p: p["phases"][0].update({"retryIntervalMs": MAX_SAFE + 1})):
            altered = copy.deepcopy(self.plan)
            mutation(altered)
            self.assertTrue(list(validator.iter_errors(altered)))


if __name__ == "__main__":
    unittest.main()
