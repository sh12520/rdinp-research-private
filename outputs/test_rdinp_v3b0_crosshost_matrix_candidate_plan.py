import unittest

from validate_rdinp_v3b0_crosshost_matrix_candidate_plan import (
    EXPECTED_FAULT_GROUPS,
    EXPECTED_TRIALS,
    PLAN_PATH,
    SCHEMA_PATH,
    MAP_PATH,
    _load_json,
    _validate_instance_schema_subset,
    _validate_message_schema_bindings,
    validate_candidate_plan,
)


class CandidatePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = validate_candidate_plan()

    def test_candidate_is_not_frozen_or_authorized(self):
        self.assertEqual(self.result["planStatus"], "CANDIDATE_NOT_FROZEN")
        self.assertIs(self.result["formalHostRunAllowed"], False)

    def test_actual_plan_matches_declared_schema_subset(self):
        self.assertIs(self.result["schemaSubsetValidated"], True)

    def test_schema_subset_rejects_unknown_nested_property(self):
        plan = _load_json(PLAN_PATH)
        schema = _load_json(SCHEMA_PATH)
        plan["trialDesign"]["unregisteredField"] = 1
        with self.assertRaisesRegex(ValueError, "additional properties"):
            _validate_instance_schema_subset(plan, schema, schema)

    def test_three_preregistered_trials_are_retained(self):
        self.assertEqual(self.result["trialCount"], 3)
        self.assertEqual(EXPECTED_TRIALS, (
            "V3B0Q-NO_LOSS-C1",
            "V3B0Q-RESPONSE_DROP_2-C2",
            "V3B0Q-B2_COMPOSED_WORST-C3",
        ))

    def test_fault_groups_expand_to_24_events(self):
        self.assertEqual(self.result["plannedFaultGroupCount"], 10)
        self.assertEqual(self.result["plannedFaultEventCount"], 24)
        self.assertEqual(self.result["faultEventsByTrial"], {
            EXPECTED_TRIALS[0]: 0,
            EXPECTED_TRIALS[1]: 4,
            EXPECTED_TRIALS[2]: 20,
        })

    def test_preregistered_loss_attempt_multisets_are_explicit(self):
        self.assertEqual(len(EXPECTED_FAULT_GROUPS[EXPECTED_TRIALS[1]]), 2)
        self.assertEqual(len(EXPECTED_FAULT_GROUPS[EXPECTED_TRIALS[2]]), 8)
        self.assertEqual(EXPECTED_FAULT_GROUPS[EXPECTED_TRIALS[2]][0][-1], (1, 2, 4, 5, 7, 8))
        self.assertEqual(EXPECTED_FAULT_GROUPS[EXPECTED_TRIALS[2]][1][-1], (3, 6))

    def test_pinned_source_hashes_and_attempt_map_match(self):
        self.assertEqual(self.result["sourceBindingsVerified"], 6)
        self.assertEqual(self.result["attemptReferenceMapMessages"], 24)
        self.assertEqual(self.result["messageSchemaFilesVerified"], 8)
        self.assertEqual(self.result["messageSchemaAttemptFieldsVerified"], 24)

    def test_message_schema_hash_tampering_is_rejected(self):
        attempt_map = _load_json(MAP_PATH)
        filename = next(iter(attempt_map["sourceSchemaSha256"]))
        attempt_map["sourceSchemaSha256"][filename] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            _validate_message_schema_bindings(attempt_map, PLAN_PATH.parents[1])

    def test_runtime_bounds_and_d11_remain_open(self):
        self.assertEqual(self.result["runtimeBounds"], "UNPROVEN")
        self.assertEqual(self.result["d11"], "OPEN")


if __name__ == "__main__":
    unittest.main()
