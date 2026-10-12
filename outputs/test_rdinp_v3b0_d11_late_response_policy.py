import unittest

from analyze_rdinp_v3b0_d11_late_response_policy import MS, build_cases, evaluate


class LateResponsePolicyTests(unittest.TestCase):
    def case(self, case_id):
        return next(item for item in build_cases() if item["caseId"] == case_id)

    def test_late_old_attempt_can_be_protocol_success_but_claim_violation(self):
        trace = self.case("late_old_attempt_after_retry_send")
        result = evaluate(trace)
        self.assertEqual(result["protocolOutcome"], "ACCEPTED")
        self.assertEqual(result["timingClaim"], "VIOLATION")
        self.assertEqual(result["violations"], ["ATTEMPT_OR_OPERATION_CUTOFF"])
        self.assertEqual(result["responseLatencyNs"], 12 * MS)

    def test_retired_attempt_rejects_same_late_response(self):
        trace = self.case("late_old_attempt_after_retry_send")
        result = evaluate(trace, retire_attempt_at_rto=True)
        self.assertEqual(result["protocolOutcome"], "REJECTED")
        self.assertEqual(result["reason"], "ATTEMPT_RETIRED_AT_RTO")
        self.assertEqual(result["timingClaim"], "VIOLATION")

    def test_receive_reserve_fails_closed_when_validation_cannot_fit(self):
        trace = self.case("receive_before_deadline_semantic_after_deadline")
        result = evaluate(trace, require_receive_reserve=True)
        self.assertEqual(result["reason"], "INSUFFICIENT_VALIDATION_RESERVE")
        self.assertEqual(result["protocolOutcome"], "REJECTED")

    def test_semantic_decision_at_global_deadline_is_rejected(self):
        trace = self.case("semantic_decision_at_operation_deadline")
        result = evaluate(trace)
        self.assertEqual(result["reason"], "OPERATION_DEADLINE_EXCEEDED")
        self.assertEqual(result["timingClaim"], "VIOLATION")

    def test_attempt_cutoff_equality_differs_between_a_and_b(self):
        trace = self.case("semantic_decision_at_attempt_cutoff")
        self.assertEqual(evaluate(trace)["protocolOutcome"], "ACCEPTED")
        self.assertEqual(evaluate(trace)["timingClaim"], "VIOLATION")
        self.assertEqual(evaluate(trace, retire_attempt_at_rto=True)["reason"],
                         "ATTEMPT_RETIRED_AT_RTO")

    def test_identity_or_digest_mismatch_fails_closed(self):
        trace = self.case("on_time_response_all_gates_pass")
        trace["requestDigestMatched"] = False
        result = evaluate(trace)
        self.assertEqual(result["protocolOutcome"], "REJECTED")
        self.assertEqual(result["reason"], "RESPONSE_BINDING_MISMATCH")
        self.assertEqual(result["timingClaim"], "NOT_EVALUABLE")

    def test_response_cannot_precede_matched_send_return(self):
        trace = self.case("on_time_response_all_gates_pass")
        trace["receiveMonoNs"] = -1
        with self.assertRaises(ValueError):
            evaluate(trace)

    def test_fast_response_passes_protocol_and_claim(self):
        trace = self.case("on_time_response_all_gates_pass")
        for retire, reserve in ((False, False), (True, False), (False, True)):
            result = evaluate(trace, retire_attempt_at_rto=retire,
                              require_receive_reserve=reserve)
            self.assertEqual(result["protocolOutcome"], "ACCEPTED")
            self.assertEqual(result["timingClaim"], "PASS")

    def test_deadline_must_match_start_plus_attempt_budget(self):
        trace = self.case("on_time_response_all_gates_pass")
        trace["operationDeadlineMonoNs"] += 1
        with self.assertRaises(ValueError):
            evaluate(trace)


if __name__ == "__main__":
    unittest.main()
