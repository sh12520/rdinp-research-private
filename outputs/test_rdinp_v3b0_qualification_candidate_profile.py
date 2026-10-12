import copy
import unittest

import jsonschema
import analyze_rdinp_v3b0_d11_linearization_races as d11_model
import analyze_rdinp_v3b0_finish_visibility_interleavings_v2 as visibility_model

from validate_rdinp_v3b0_qualification_candidate_profile import (
    DEFAULT_PROFILE, DEFAULT_SCHEMA, load_json, validate,
)


class QualificationCandidateProfileTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_json(DEFAULT_SCHEMA)
        self.profile = load_json(DEFAULT_PROFILE)

    def test_candidate_profile_is_valid_but_not_authorized(self):
        profile, errors = validate()
        self.assertEqual(errors, [])
        self.assertFalse(profile["approved"])
        self.assertFalse(profile["qualificationGate"]["formalHostRunAllowed"])
        self.assertFalse(profile["runtimeBounds"]["qualificationEligible"])

    def test_all_v2_failure_classes_are_mapped_once(self):
        ids = [row["failureId"] for row in self.profile["v2FailureRemediation"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 4)

    def test_unproven_runtime_bounds_cannot_be_marked_eligible(self):
        broken = copy.deepcopy(self.profile)
        broken["runtimeBounds"]["qualificationEligible"] = True
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(broken, self.schema)

    def test_candidate_cannot_be_silently_marked_approved(self):
        broken = copy.deepcopy(self.profile)
        broken["approved"] = True
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(broken, self.schema)

    def test_fragment_filter_includes_noninitial_fragments(self):
        capture = self.profile["capture"]
        self.assertIn("ip[6:2] & 0x1fff != 0", capture["filter"])
        self.assertTrue(capture["includeNoninitialIpv4Fragments"])
        self.assertTrue(capture["rejectAnyFragment"])

    def test_retry_budget_candidate_keeps_strict_runtime_slack_condition(self):
        self.assertEqual(self.profile["runtimeBounds"]["requiredStrictSlackFormula"],
                         "8 * D + Rmax < RTO")
        self.assertEqual(self.profile["retry"]["maxAttempts"], 9)
        self.assertEqual(self.profile["retry"]["maxConsecutiveLossPerDirection"], 2)

    def test_retry_accounting_separates_fault_schedule_from_observed_sends(self):
        accounting = self.profile["retryAccounting"]
        self.assertFalse(accounting["fixedTotalSendCountGate"])
        self.assertEqual(accounting["plannedFaultActivation"],
                         "EXACT_TRIAL_OPERATION_MESSAGE_TYPE_DIRECTION_ATTEMPT_MULTISET")
        self.assertEqual(accounting["plannedFaultEventIdentity"],
                         "TRIAL_ID_LOGICAL_OPERATION_ID_MESSAGE_TYPE_DIRECTION_ATTEMPT_REFERENCE")
        self.assertEqual(accounting["attemptReferenceMapId"],
                         "RDINP-V3B0-MESSAGE-ATTEMPT-REFERENCE-MAP-V1-20260924")
        self.assertEqual(accounting["attemptReferenceNormalization"],
                         "ATTEMPT_REFERENCE_FROM_PINNED_MESSAGE_TYPE_SCHEMA_FIELD_PRESERVE_RAW_FIELD")
        self.assertEqual(accounting["actualRetryCount"],
                         "DERIVE_AS_OBSERVED_SENDS_MINUS_INITIAL_SEND")
        self.assertIn("INCLUDING_FAIL_CLOSED", accounting["denominatorPolicy"])

    def test_candidate_b_retirement_uses_registered_l2_latch_point(self):
        self.assertEqual(self.profile["retry"]["attemptRetirement"],
                         "RETIRE_AT_RTO_CANDIDATE_B")
        self.assertEqual(self.profile["terminalSemantics"]["linearizationPoint"],
                         "ATOMIC_TERMINAL_LATCH_CANDIDATE_L2")
        self.assertEqual(self.profile["retry"]["strictBoundary"],
                         "terminalLatchMonoNs < both matchedAttemptCutoffMonoNs and operationDeadlineMonoNs")
        self.assertEqual(self.profile["terminalSemantics"]["lateResponse"],
                         "RETIRED_OR_DEADLINE_EXPIRED_ATTEMPT_CANNOT_WIN")

    def test_candidate_b_l2_s1_replays_distinguishing_races(self):
        policy = "B_RETIRE_AT_RTO" if self.profile["retry"]["attemptRetirement"] == "RETIRE_AT_RTO_CANDIDATE_B" else "A_NON_RETIRING"
        point = "TERMINAL_LATCH" if self.profile["terminalSemantics"]["linearizationPoint"] == "ATOMIC_TERMINAL_LATCH_CANDIDATE_L2" else "SEMANTIC_DECISION"
        results = {}
        for trace in d11_model.build_response_cases():
            results[trace["caseId"]] = d11_model.evaluate_response_race(trace, policy, point)
        self.assertIsNone(results["old_attempt_response_after_retry_send"]["winningResponseId"])
        self.assertEqual(results["semantic-order_and_latch-order_choose_different_responses"]["winningResponseId"], "a2")
        self.assertEqual(results["two_identical_deliveries_have_one_serialized_winner"]["winningResponseId"], "duplicate-1")
        self.assertIsNone(results["receive_before_rto_but_semantic_decision_at_cutoff"]["winningResponseId"])
        self.assertIsNone(results["identity_mismatch_never_wins_race"]["winningResponseId"])
        self.assertTrue(self.profile["serverState"]["probeCommitBeforeSuccessResponse"])
        self.assertEqual(self.profile["serverState"]["finishReadConsistency"],
                         "LINEARIZABLE_READ_YOUR_WRITES")
        safe = visibility_model.evaluate("COMMIT_BEFORE_SEND", "LINEARIZABLE")
        self.assertEqual(safe["acknowledgedButIncompleteAtFinishReadSchedules"], 0)

    def test_terminal_latch_uses_local_clock_and_lock_assigned_ordinal(self):
        terminal = self.profile["terminalSemantics"]
        self.assertTrue(terminal["sampleLatchTimeInsideCriticalSection"])
        self.assertEqual(terminal["clockDomain"],
                         "PER_HOST_MONOTONIC_NO_CROSS_HOST_SUBTRACTION")
        self.assertEqual(terminal["tieBreak"],
                         "UNIQUE_OPERATION_LOCAL_ORDINAL_ASSIGNED_UNDER_LATCH_LOCK")


if __name__ == "__main__":
    unittest.main()
