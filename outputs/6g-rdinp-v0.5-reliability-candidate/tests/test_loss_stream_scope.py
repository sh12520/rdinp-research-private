"""Finite counterexamples to aggregate-direction loss-burst claims."""

import hashlib
import unittest
from pathlib import Path

from loss_stream_scope import (audit_correlated_loss_scope,
                               audit_phase_direction_loss_scope)


PLAN_RAW = (Path(__file__).resolve().parents[1] / "examples" /
            "b2-four-phase-shared-clock-candidate.json").read_bytes()
PLAN_SHA256 = hashlib.sha256(PLAN_RAW).hexdigest()


def response(operation_id, dropped):
    return {"operationId": operation_id, "dropped": dropped}


def send(operation_id, phase_id, direction, ordinal, dropped,
         negotiation_id="neg-a", plan_sha256=PLAN_SHA256):
    return {"negotiationId": negotiation_id, "operationId": operation_id,
            "phasePlanSha256": plan_sha256, "phaseId": phase_id,
            "direction": direction, "attemptOrdinal": ordinal,
            "dropped": dropped}


class LossStreamScopeTests(unittest.TestCase):
    def test_same_operation_other_phase_cannot_break_target_loss_run(self):
        events = [
            send("target", "INTENT_INITIAL", "RESPONSE", 1, True),
            send("target", "INTENT_REPLAY", "RESPONSE", 1, False),
            send("target", "INTENT_INITIAL", "RESPONSE", 2, True),
            send("target", "INTENT_REPLAY", "RESPONSE", 2, False),
            send("target", "INTENT_INITIAL", "RESPONSE", 3, True),
        ]
        result = audit_phase_direction_loss_scope(
            events, "neg-a", "target", "INTENT_INITIAL", "RESPONSE", 2, PLAN_RAW)
        self.assertEqual(1, result["operationDirectionMaxConsecutiveLoss"])
        self.assertEqual(3, result["phaseDirectionMaxConsecutiveLoss"])
        self.assertFalse(result["phaseDirectionBoundHeldInGivenTrace"])
        self.assertFalse(result["futureLossBoundQualified"])
        self.assertFalse(result["requestResponseCorrelationVerified"])
        self.assertFalse(result["planTrustVerified"])
        self.assertEqual(9, result["registeredMaxAttempts"])

    def test_direction_filter_and_same_attempt_copies_keep_real_send_count(self):
        events = [
            send("target", "COMMIT_INITIAL", "RESPONSE", 1, True),
            send("target", "COMMIT_INITIAL", "REQUEST", 1, False),
            send("target", "COMMIT_INITIAL", "RESPONSE", 1, False),
        ]
        result = audit_phase_direction_loss_scope(
            events, "neg-a", "target", "COMMIT_INITIAL", "RESPONSE", 2, PLAN_RAW)
        self.assertTrue(result["phaseDirectionBoundHeldInGivenTrace"])
        self.assertEqual(2, result["actualSendCount"])
        self.assertEqual(1, result["distinctAttemptCount"])
        self.assertEqual(1, result["additionalSameAttemptSends"])
        self.assertEqual(1, result["deliveredSendCount"])

    def test_phase_direction_scope_requires_exact_valid_send_identity(self):
        valid = send("target", "INTENT_INITIAL", "REQUEST", 1, True)
        for invalid in (dict(valid, extra=True),
                        dict(valid, attemptOrdinal=True),
                        dict(valid, direction="BOTH"),
                        dict(valid, phaseId="UNKNOWN")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(
                    ValueError, "exact negotiation"):
                audit_phase_direction_loss_scope(
                    [invalid], "neg-a", "target", "INTENT_INITIAL", "REQUEST", 2, PLAN_RAW)
        with self.assertRaisesRegex(ValueError, "no eligible sends"):
            audit_phase_direction_loss_scope(
                [valid], "neg-a", "other", "INTENT_INITIAL", "REQUEST", 2, PLAN_RAW)

    def test_negotiation_identity_prevents_cross_negotiation_masking(self):
        events = [
            send("same-operation", "INTENT_INITIAL", "REQUEST", 1, True),
            send("same-operation", "INTENT_INITIAL", "REQUEST", 1, False,
                 negotiation_id="neg-b"),
            send("same-operation", "INTENT_INITIAL", "REQUEST", 2, True),
            send("same-operation", "INTENT_INITIAL", "REQUEST", 2, False,
                 negotiation_id="neg-b"),
            send("same-operation", "INTENT_INITIAL", "REQUEST", 3, True),
        ]
        result = audit_phase_direction_loss_scope(
            events, "neg-a", "same-operation", "INTENT_INITIAL", "REQUEST", 2,
            PLAN_RAW)
        self.assertEqual(1, result["aggregateDirectionMaxConsecutiveLoss"])
        self.assertEqual(3, result["phaseDirectionMaxConsecutiveLoss"])
        self.assertFalse(result["phaseDirectionBoundHeldInGivenTrace"])

    def test_target_plan_digest_mismatch_and_extra_same_attempt_sends_fail(self):
        event = send("target", "INTENT_INITIAL", "REQUEST", 1, True)
        with self.assertRaisesRegex(ValueError, "different phase plan digest"):
            audit_phase_direction_loss_scope(
                [event, dict(event, phasePlanSha256="0" * 64)],
                "neg-a", "target", "INTENT_INITIAL", "REQUEST", 2, PLAN_RAW)
        with self.assertRaisesRegex(ValueError, "actual sends exceed"):
            audit_phase_direction_loss_scope(
                [event] * 10, "neg-a", "target", "INTENT_INITIAL", "REQUEST",
                2, PLAN_RAW)

    def test_other_direction_or_operation_cannot_hide_negotiation_plan_drift(self):
        target = send("intent-op", "INTENT_INITIAL", "REQUEST", 1, False)
        for drift in (
                send("intent-op", "INTENT_INITIAL", "RESPONSE", 1, False,
                     plan_sha256="0" * 64),
                send("commit-op", "COMMIT_INITIAL", "REQUEST", 1, False,
                     plan_sha256="0" * 64)):
            with self.subTest(drift=drift), self.assertRaisesRegex(
                    ValueError, "target negotiation contains"):
                audit_phase_direction_loss_scope(
                    [target, drift], "neg-a", "intent-op", "INTENT_INITIAL",
                    "REQUEST", 2, PLAN_RAW)

    def test_plan_bound_and_per_phase_attempt_budget_fail_closed(self):
        event = send("target", "INTENT_INITIAL", "REQUEST", 1, True)
        with self.assertRaisesRegex(ValueError, "bound differs"):
            audit_phase_direction_loss_scope(
                [event], "neg-a", "target", "INTENT_INITIAL", "REQUEST", 1,
                PLAN_RAW)
        with self.assertRaisesRegex(ValueError, "attempt budget"):
            audit_phase_direction_loss_scope(
                [dict(event, attemptOrdinal=10)], "neg-a", "target",
                "INTENT_INITIAL", "REQUEST", 2, PLAN_RAW)
        with self.assertRaisesRegex(ValueError, "invalid candidate phase plan"):
            audit_phase_direction_loss_scope(
                [event], "neg-a", "target", "INTENT_INITIAL", "REQUEST", 2,
                b'{"duplicate":1,"duplicate":2}')

    def test_global_burst_one_does_not_guarantee_target_operation(self):
        # Bq=0, Br=1 gives A=(0+1)(1+1)=2. Both target requests arrive
        # and each generates a response. An unrelated delivered response
        # separates their losses in the aggregate physical stream.
        result = audit_correlated_loss_scope([
            response("target", True), response("other", False),
            response("target", True)], "target", 1)
        self.assertTrue(result["globalBoundHeld"])
        self.assertFalse(result["eligibleBoundHeld"])
        self.assertEqual(0, result["eligibleDeliveredCount"])
        self.assertEqual(2, result["eligibleMessageCount"])
        self.assertFalse(result["hostQualified"])

    def test_correlated_subsequence_bound_forces_target_delivery(self):
        result = audit_correlated_loss_scope([
            response("target", True), response("other", False),
            response("target", False)], "target", 1)
        self.assertTrue(result["eligibleBoundHeld"])
        self.assertEqual(1, result["eligibleDeliveredCount"])

    def test_request_direction_has_the_same_aggregate_scope_gap(self):
        # Bq=1, Br=0 also gives A=2; no target request arrives despite a
        # global request-loss burst bound of one, due to unrelated traffic.
        result = audit_correlated_loss_scope([
            response("target", True), response("other", False),
            response("target", True)], "target", 1)
        self.assertTrue(result["globalBoundHeld"])
        self.assertFalse(result["eligibleBoundHeld"])
        self.assertEqual(0, result["eligibleDeliveredCount"])

    def test_missing_target_and_ambiguous_event_shape_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "no eligible messages"):
            audit_correlated_loss_scope([response("other", False)], "target", 1)
        with self.assertRaisesRegex(ValueError, "exact operationId"):
            audit_correlated_loss_scope([dict(response("target", True), extra=1)],
                                      "target", 1)
        with self.assertRaisesRegex(ValueError, "exact operationId"):
            audit_correlated_loss_scope([response("target", 1)], "target", 1)


if __name__ == "__main__":
    unittest.main()
