"""Finite synthetic bidirectional loss-stream evidence join."""

import unittest

from bidirectional_exchange_loss_binding import (
    audit_bidirectional_exchange_loss_bytes,
    audit_trace_bidirectional_loss_histories_bytes)
from tests.test_negotiation_message_pair import PLAN_RAW, encode, next_attempt, pair
from tests.test_negotiation_trace_transcript import (
    bound_inputs, bound_unconfirmed_commit_recovery_inputs)


class BidirectionalExchangeLossBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request, cls.response = pair("INTENT_REQUEST", "INTENT_INITIAL")

    def audit(self, requests, request_drops, arrivals, response_drops):
        return audit_bidirectional_exchange_loss_bytes(
            PLAN_RAW, requests, request_drops, arrivals, response_drops)

    def test_request_loss_then_correlated_response_delivery(self):
        request = self.request
        result = self.audit([request, request, request], [True, True, False],
                            [(request, [self.response])], [False])
        self.assertTrue(result["valid"])
        self.assertTrue(result["requestBoundHeldInGivenTrace"])
        self.assertTrue(result["responseBoundHeldInGivenTrace"])
        self.assertEqual(3, result["requestScope"]["actualSendCount"])
        self.assertEqual(1, result["generatedResponseCount"])
        self.assertEqual(4, result["observedLogicalDatagrams"])
        self.assertTrue(result["withinRegistered2ABudget"])
        self.assertFalse(result["captureProvenanceVerified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_missing_or_phantom_arrival_cannot_hide_request_loss(self):
        request = self.request
        for requests, drops, arrivals, response_drops in (
                ([request], [False], [], []),
                ([request], [True], [(request, [self.response])], [False]),
                ([request, request], [False, False], [(request, [self.response])], [False])):
            with self.subTest(drops=drops, arrivals=len(arrivals)), self.assertRaisesRegex(
                    ValueError, "arrivals differ from the exact delivered request multiset"):
                self.audit(requests, drops, arrivals, response_drops)

    def test_zero_arrival_is_explicitly_not_delivery_or_qualification(self):
        result = self.audit([self.request], [True], [], [])
        self.assertTrue(result["valid"])
        self.assertEqual(0, result["generatedResponseCount"])
        self.assertIsNone(result["responseScope"])
        self.assertTrue(result["responseBoundHeldInGivenTrace"])
        self.assertTrue(result["requestArrivalResponseBindingVerified"])
        self.assertFalse(result["futureLossBoundQualified"])

    def test_response_loss_run_uses_generated_response_send_order(self):
        request = self.request
        result = self.audit([request, request, request], [False] * 3,
                            [(request, [self.response])] * 3, [True] * 3)
        self.assertTrue(result["valid"])
        self.assertEqual(3, result["responseScope"]["phaseDirectionMaxConsecutiveLoss"])
        self.assertFalse(result["responseBoundHeldInGivenTrace"])
        self.assertFalse(result["futureLossBoundQualified"])

    def test_pair_and_response_observation_shape_fail_closed(self):
        request = self.request
        wrong = next_attempt(request, 2)
        for arrivals, drops, expected in (
                ([(request, [self.response])], [], "strict boolean"),
                ([(request, [self.response])], [1], "strict boolean"),
                ([(request, [])], [False], "mapping rejected"),
                ([(request, [self.response, self.response])], [False], "mapping rejected"),
                ([(wrong, [self.response])], [False], "mapping rejected")):
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                self.audit([request], [False], arrivals, drops)

    def test_complete_four_phase_trace_has_both_direction_observation_lists(self):
        trace, pairs = bound_inputs()
        requests = [[request_raw] for request_raw, _ in pairs]
        request_drops = [[False] for _ in pairs]
        arrivals = [[(request_raw, [response_raw])]
                    for request_raw, response_raw in pairs]
        response_drops = [[False] for _ in pairs]
        result = audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, requests, request_drops,
            arrivals, response_drops)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(4, len(result["phaseResults"]))
        self.assertTrue(result["requestLossBoundsHeldInGivenTrace"])
        self.assertTrue(result["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["futureLossBoundQualified"])
        self.assertFalse(result["fullProtocolQualified"])

        response_drops[0] = [True]
        contradicted = audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, requests, request_drops,
            arrivals, response_drops)
        self.assertFalse(contradicted["valid"])
        self.assertIn("selected response is not a delivered response send",
                      " ".join(contradicted["errors"]))

    def test_complete_trace_exposes_response_burst_failure_without_false_qualification(self):
        trace, pairs = bound_inputs()
        requests = [[request_raw] for request_raw, _ in pairs]
        arrivals = [[(request_raw, [response_raw])]
                    for request_raw, response_raw in pairs]
        request_drops = [[False] for _ in pairs]
        response_drops = [[False] for _ in pairs]
        requests[0] *= 4
        arrivals[0] *= 4
        request_drops[0] = [False] * 4
        response_drops[0] = [True, True, True, False]
        trace["phases"][0]["requestAttemptsSent"] = 4
        result = audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, requests, request_drops,
            arrivals, response_drops)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["requestLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["futureLossBoundQualified"])

    def test_pending_commit_can_report_observed_request_bound_failure(self):
        trace, pairs = bound_unconfirmed_commit_recovery_inputs()
        requests = [[request_raw] for request_raw, _ in pairs]
        requests[-1] *= 3
        trace["phases"][-1]["requestAttemptsSent"] = 3
        request_drops = [[False], [False], [True, True, True]]
        arrivals = [[(request_raw, [response_raw])]
                    for request_raw, response_raw in pairs[:-1]] + [[]]
        response_drops = [[False], [False], []]
        result = audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, requests, request_drops,
            arrivals, response_drops)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["requestLossBoundsHeldInGivenTrace"])
        self.assertTrue(result["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_trace_join_requires_each_phase_observation_list(self):
        trace, pairs = bound_inputs()
        requests = [[request_raw] for request_raw, _ in pairs]
        arrivals = [[(request_raw, [response_raw])]
                    for request_raw, response_raw in pairs]
        with self.assertRaisesRegex(ValueError, "one request, arrival"):
            audit_trace_bidirectional_loss_histories_bytes(
                PLAN_RAW, encode(trace), pairs, requests,
                [[False] for _ in pairs[:-1]], arrivals,
                [[False] for _ in pairs])


if __name__ == "__main__":
    unittest.main()
