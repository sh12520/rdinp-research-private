import copy
import unittest

from analyze_rdinp_v3b0_d11_linearization_races import (
    MS, analyze, build_response_cases, evaluate_finish_order,
    evaluate_response_race,
)


class ResponseLinearizationRaceTests(unittest.TestCase):
    def case(self, case_id):
        return copy.deepcopy(next(row for row in build_response_cases()
                                 if row["caseId"] == case_id))

    def test_old_attempt_after_retry_is_a_success_only_under_policy_a(self):
        trace = self.case("old_attempt_response_after_retry_send")
        a = evaluate_response_race(trace, "A_NON_RETIRING", "TERMINAL_LATCH")
        b = evaluate_response_race(trace, "B_RETIRE_AT_RTO", "TERMINAL_LATCH")
        self.assertEqual(a["protocolOutcome"], "ACCEPTED")
        self.assertEqual(a["responses"][0]["semanticTimingClaim"], "VIOLATION")
        self.assertEqual(b["protocolOutcome"], "NO_RESPONSE_ACCEPTED")
        self.assertEqual(b["responses"][0]["status"], "ATTEMPT_RETIRED_AT_RTO")

    def test_deadline_equality_distinguishes_semantic_from_terminal_latch(self):
        trace = self.case("semantic_decision_before_deadline_latch_at_deadline")
        semantic = evaluate_response_race(trace, "A_NON_RETIRING", "SEMANTIC_DECISION")
        latch = evaluate_response_race(trace, "A_NON_RETIRING", "TERMINAL_LATCH")
        self.assertEqual(semantic["protocolOutcome"], "ACCEPTED")
        self.assertEqual(semantic["responses"][0]["terminalVisibilityClaim"], "VIOLATION")
        self.assertEqual(latch["protocolOutcome"], "NO_RESPONSE_ACCEPTED")
        self.assertEqual(latch["responses"][0]["status"], "OPERATION_DEADLINE_EXCEEDED")

    def test_competing_responses_can_change_winner_when_linearization_point_changes(self):
        trace = self.case("semantic-order_and_latch-order_choose_different_responses")
        semantic = evaluate_response_race(trace, "A_NON_RETIRING", "SEMANTIC_DECISION")
        latch = evaluate_response_race(trace, "A_NON_RETIRING", "TERMINAL_LATCH")
        self.assertEqual(semantic["winningResponseId"], "a2")
        self.assertEqual(latch["winningResponseId"], "a1-late")
        self.assertTrue(semantic["singleTerminalLatch"])
        self.assertTrue(latch["singleTerminalLatch"])

    def test_retire_at_rto_removes_late_old_attempt_from_competing_race(self):
        trace = self.case("semantic-order_and_latch-order_choose_different_responses")
        semantic = evaluate_response_race(trace, "B_RETIRE_AT_RTO", "SEMANTIC_DECISION")
        latch = evaluate_response_race(trace, "B_RETIRE_AT_RTO", "TERMINAL_LATCH")
        self.assertEqual(semantic["winningResponseId"], "a2")
        self.assertEqual(latch["winningResponseId"], "a2")

    def test_duplicate_equal_time_deliveries_have_one_ordinal_tiebroken_winner(self):
        trace = self.case("two_identical_deliveries_have_one_serialized_winner")
        result = evaluate_response_race(trace, "A_NON_RETIRING", "SEMANTIC_DECISION")
        self.assertEqual(result["winningResponseId"], "duplicate-1")
        self.assertEqual(sum(row["status"] == "TERMINAL_LATCHED"
                             for row in result["responses"]), 1)
        self.assertEqual(sum(row["status"] == "TERMINAL_ALREADY_LATCHED"
                             for row in result["responses"]), 1)

    def test_receive_time_before_rto_does_not_override_late_semantic_decision(self):
        trace = self.case("receive_before_rto_but_semantic_decision_at_cutoff")
        a = evaluate_response_race(trace, "A_NON_RETIRING", "SEMANTIC_DECISION")
        b = evaluate_response_race(trace, "B_RETIRE_AT_RTO", "SEMANTIC_DECISION")
        self.assertEqual(a["protocolOutcome"], "ACCEPTED")
        self.assertEqual(a["responses"][0]["semanticTimingClaim"], "VIOLATION")
        self.assertEqual(b["protocolOutcome"], "NO_RESPONSE_ACCEPTED")

    def test_identity_mismatch_is_never_a_terminal_candidate(self):
        trace = self.case("identity_mismatch_never_wins_race")
        result = evaluate_response_race(trace, "A_NON_RETIRING", "TERMINAL_LATCH")
        self.assertEqual(result["protocolOutcome"], "NO_RESPONSE_ACCEPTED")
        self.assertEqual(result["responses"][0]["status"], "RESPONSE_BINDING_MISMATCH")

    def test_boolean_attempt_cannot_alias_integer_attempt_one(self):
        trace = self.case("old_attempt_response_after_retry_send")
        trace["responses"][0]["responseToAttempt"] = True
        result = evaluate_response_race(trace, "A_NON_RETIRING", "TERMINAL_LATCH")
        self.assertEqual(result["protocolOutcome"], "NO_RESPONSE_ACCEPTED")
        self.assertEqual(result["responses"][0]["status"], "RESPONSE_ATTEMPT_INVALID")

    def test_immutable_deadline_mismatch_is_rejected(self):
        trace = self.case("old_attempt_response_after_retry_send")
        trace["operationDeadlineMonoNs"] += 1
        with self.assertRaises(ValueError):
            evaluate_response_race(trace, "A_NON_RETIRING", "TERMINAL_LATCH")

    def test_equal_time_requires_unique_local_linearization_ordinal(self):
        trace = self.case("two_identical_deliveries_have_one_serialized_winner")
        trace["responses"][1]["linearizationOrdinal"] = 1
        with self.assertRaises(ValueError):
            evaluate_response_race(trace, "A_NON_RETIRING", "SEMANTIC_DECISION")

    def test_retry_cannot_be_scheduled_before_prior_rto(self):
        trace = self.case("old_attempt_response_after_retry_send")
        trace["sentAttempts"][1]["sendtoReturnMonoNs"] = 9 * MS
        with self.assertRaises(ValueError):
            evaluate_response_race(trace, "A_NON_RETIRING", "SEMANTIC_DECISION")


class ProbeFinishCausalOrderTests(unittest.TestCase):
    def test_probe_record_before_response_send_makes_causal_finish_complete(self):
        result = evaluate_finish_order({
            "probeRecordCommitMonoNs": 1, "probeResponseSendMonoNs": 2,
            "clientResponseReceiveMonoNs": 3, "finishSendMonoNs": 4,
            "finishReceiveMonoNs": 5, "finishDecisionMonoNs": 6,
        })
        self.assertTrue(result["finishAcceptedForOneExpectedSample"])
        self.assertTrue(result["candidateInvariantPass"])

    def test_response_before_record_commit_exposes_finish_race(self):
        result = evaluate_finish_order({
            "probeRecordCommitMonoNs": 6, "probeResponseSendMonoNs": 1,
            "clientResponseReceiveMonoNs": 2, "finishSendMonoNs": 3,
            "finishReceiveMonoNs": 4, "finishDecisionMonoNs": 5,
        })
        self.assertFalse(result["finishAcceptedForOneExpectedSample"])
        self.assertFalse(result["candidateInvariantPass"])
        self.assertTrue(result["counterexample"])

    def test_finite_analysis_keeps_protocol_and_qualification_unfrozen(self):
        result = analyze()
        self.assertEqual(result["status"], "SYNTHETIC_CANDIDATE_ONLY_NOT_FROZEN")
        self.assertFalse(result["qualificationClaim"])
        self.assertFalse(result["protocolDecisionFrozen"])
        self.assertEqual(result["responseRaceCaseCount"], 6)
        self.assertEqual(result["serverFinishCausalCaseCount"], 2)


if __name__ == "__main__":
    unittest.main()
