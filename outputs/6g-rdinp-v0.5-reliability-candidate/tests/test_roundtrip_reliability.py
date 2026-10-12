import copy
import json
import unittest
from pathlib import Path

from jcs_integer_profile import MAX_SAFE
from roundtrip_reliability import load_profile, validate_profile


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "b2-bidirectional-candidate.json"
SCHEMA = ROOT / "roundtrip-reliability-profile.schema.json"


class CandidateProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile(EXAMPLE)

    def test_example_arithmetic(self):
        self.assertEqual([], validate_profile(self.profile))

    def test_b_plus_one_is_not_a_bidirectional_bound(self):
        self.profile["maxAttempts"] = 3
        self.assertIn("maxAttempts must equal the directional round-trip bound",
                      validate_profile(self.profile))

    def test_first_guard_cannot_reuse_old_formula(self):
        self.profile["firstResponseGuardMs"] = 170
        self.assertIn("firstResponseGuardMs does not equal (maxAttempts-1)*R+C",
                      validate_profile(self.profile))

    def test_deadline_boundary_is_strict(self):
        self.profile["operationDeadlineMs"] = 470
        self.assertIn("operationDeadlineMs must be strictly later than firstResponseGuardMs",
                      validate_profile(self.profile))

    def test_cross_runtime_integer_inputs_and_derived_guard_are_bounded(self):
        for field in ("retryIntervalMs", "cleanExchangeBudgetMs",
                      "firstResponseGuardMs", "operationDeadlineMs"):
            with self.subTest(field=field):
                altered = copy.deepcopy(self.profile)
                altered[field] = MAX_SAFE + 1
                self.assertTrue(validate_profile(altered))
        self.profile["retryIntervalMs"] = MAX_SAFE
        self.profile["cleanExchangeBudgetMs"] = MAX_SAFE
        self.profile["firstResponseGuardMs"] = MAX_SAFE
        self.profile["operationDeadlineMs"] = MAX_SAFE
        self.assertIn("firstResponseGuardMs derivation exceeds cross-runtime exact integer bound",
                      validate_profile(self.profile))

    def test_unknown_field_and_boolean_integer_fail_closed(self):
        extra = copy.deepcopy(self.profile)
        extra["unregisteredFaultScope"] = "ANY"
        self.assertTrue(validate_profile(extra))
        self.profile["maxAttempts"] = True
        self.assertIn("maxAttempts must be a positive integer <= 289 (cross-runtime exact bound)",
                      validate_profile(self.profile))

    def test_schema_positive_and_negative(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)
        self.assertEqual([], list(validator.iter_errors(self.profile)))
        for mutation in (lambda p: p.pop("faultModel"),
                         lambda p: p.update({"maxAttempts": "9"}),
                         lambda p: p.update({"qualificationStatus": "HOST_QUALIFIED"}),
                         lambda p: p.update({"retryIntervalMs": MAX_SAFE + 1}),
                         lambda p: p.update({"extra": 1})):
            altered = copy.deepcopy(self.profile)
            mutation(altered)
            self.assertTrue(list(validator.iter_errors(altered)))


if __name__ == "__main__":
    unittest.main()
