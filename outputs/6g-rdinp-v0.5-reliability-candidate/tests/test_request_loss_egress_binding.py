"""Synthetic request egress/loss join; no actual capture qualification."""

import json
import unittest

from request_loss_egress_binding import (audit_request_egress_loss_bytes,
                                         audit_trace_request_loss_histories_bytes)
from tests.test_negotiation_message_pair import PLAN_RAW, encode, next_attempt, pair
from tests.test_negotiation_trace_transcript import (
    bound_inputs, bound_unconfirmed_commit_recovery_inputs)


class RequestLossEgressBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.initial, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")

    def audit(self, raws, drops):
        return audit_request_egress_loss_bytes(PLAN_RAW, raws, drops)

    def test_ordered_bytes_and_loss_bits_share_actual_send_count(self):
        second = next_attempt(self.initial, 2)
        result = self.audit([self.initial, second, second], [True, True, False])
        self.assertTrue(result["requestEgressBindingVerified"])
        self.assertTrue(result["phaseDirectionBoundHeldInGivenTrace"])
        self.assertEqual(3, result["actualSendCount"])
        self.assertEqual(2, result["distinctAttemptCount"])
        self.assertEqual(1, result["additionalSameAttemptSends"])
        self.assertEqual(3, len(result["requestWireSha256"]))
        self.assertFalse(result["lossObservationProvenanceVerified"])
        self.assertFalse(result["captureProvenanceVerified"])
        self.assertFalse(result["signatureVerified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_loss_bits_cannot_be_omitted_or_non_boolean(self):
        for drops in ([True, False], [True, 1, False], None):
            with self.subTest(drops=drops), self.assertRaisesRegex(
                    ValueError, "one strict boolean loss observation"):
                self.audit([self.initial] * 3, drops)

    def test_three_correlated_request_losses_exceed_registered_burst(self):
        raws = [self.initial, next_attempt(self.initial, 2),
                next_attempt(self.initial, 3)]
        result = self.audit(raws, [True, True, True])
        self.assertEqual(3, result["phaseDirectionMaxConsecutiveLoss"])
        self.assertFalse(result["phaseDirectionBoundHeldInGivenTrace"])
        self.assertFalse(result["futureLossBoundQualified"])

    def test_invalid_egress_identity_or_budget_fails_before_loss_join(self):
        other_phase, _ = pair("INTENT_REQUEST", "INTENT_REPLAY")
        drift = json.loads(self.initial)
        drift["phasePlanSha256"] = "0" * 64
        for raws in ([self.initial, other_phase],
                     [self.initial, encode(drift)],
                     [self.initial] * 10):
            with self.subTest(raws=len(raws)), self.assertRaisesRegex(
                    ValueError, "request egress history rejected"):
                self.audit(raws, [False] * len(raws))

    def test_complete_four_phase_trace_joins_request_loss_observations(self):
        trace, pairs = bound_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        losses = [[False] for _ in pairs]
        result = audit_trace_request_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, histories, losses)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(4, len(result["phaseResults"]))
        self.assertTrue(result["requestLossBoundsHeldInGivenTrace"])
        self.assertTrue(result["responseToDeliveredRequestConsistent"])
        self.assertFalse(result["responseDirectionLossVerified"])
        self.assertFalse(result["captureProvenanceVerified"])
        self.assertFalse(result["fullProtocolQualified"])

        losses[0] = [True]
        contradicted = audit_trace_request_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, histories, losses)
        self.assertFalse(contradicted["valid"])
        self.assertIn("response refers to a request reported lost",
                      " ".join(contradicted["errors"]))

    def test_outstanding_commit_can_diagnose_request_burst_violation(self):
        trace, pairs = bound_unconfirmed_commit_recovery_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        histories[-1] = [histories[-1][0]] * 3
        trace["phases"][-1]["requestAttemptsSent"] = 3
        losses = [[False], [False], [True, True, True]]
        result = audit_trace_request_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, histories, losses)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["requestLossBoundsHeldInGivenTrace"])
        self.assertEqual(3, result["phaseResults"][-1]["actualSendCount"])
        self.assertFalse(result["futureLossBoundQualified"])

    def test_four_stage_join_rejects_missing_loss_phase(self):
        trace, pairs = bound_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        with self.assertRaisesRegex(ValueError, "one request loss history"):
            audit_trace_request_loss_histories_bytes(
                PLAN_RAW, encode(trace), pairs, histories,
                [[False] for _ in pairs[:-1]])


if __name__ == "__main__":
    unittest.main()
