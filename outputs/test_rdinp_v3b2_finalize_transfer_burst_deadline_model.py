#!/usr/bin/env python3
"""Tests for v3b2 contiguous B=2 replication and exact-vector size budgeting."""
from __future__ import print_function

import unittest

from analyze_rdinp_v3b2_finalize_transfer_burst_deadline_model import (
    BURST_BOUND,
    COPY_COUNT,
    MAX_CERTIFICATE_CHUNKS,
    PHASE_DEADLINES_NS,
    build_report,
    legal_loss_words,
    verify_contiguous_burst_loss_bound,
)


class LossBurstProofTests(unittest.TestCase):
    def test_all_legal_single_direction_length_three_loss_words_deliver(self):
        words = legal_loss_words(COPY_COUNT, BURST_BOUND)
        self.assertEqual(len(words), 7)
        self.assertTrue(all("D" in word for word in words))

    def test_all_request_response_loss_word_pairs_deliver_one_copy_each(self):
        report = verify_contiguous_burst_loss_bound()
        self.assertEqual(report["requestAndResponseLossWordPairsChecked"], 49)
        self.assertTrue(report["everyLogicalRequestHasAtLeastOneDeliveredCopy"])
        self.assertTrue(report["everyLogicalResponseHasAtLeastOneDeliveredCopy"])

    def test_composed_batch_groups_remain_contiguous(self):
        # This worst-legal pattern repeated over 25 operations has a delivery
        # in every group and never exceeds two consecutive losses at boundaries.
        groups = ["LLD"] * 25
        stream = "".join(groups)
        self.assertLessEqual(max(map(len, stream.split("D"))), BURST_BOUND)
        for offset in range(0, len(stream), COPY_COUNT):
            self.assertIn("D", stream[offset:offset + COPY_COUNT])


class DeadlineAndResourceBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_all_four_phase_completions_are_strictly_before_phase_deadline(self):
        self.assertEqual(len(self.report["phaseBounds"]), 4)
        self.assertTrue(all(row["strictlyBeforePhaseDeadline"]
                            for row in self.report["phaseBounds"]))
        self.assertTrue(all(row["conditionalCompletionBoundNs"] < row["phaseDeadlineNs"]
                            for row in self.report["phaseBounds"]))
        self.assertEqual({row["phase"]: row["phaseDeadlineNs"] for row in self.report["phaseBounds"]},
                         PHASE_DEADLINES_NS)
        certificate_get = self.report["phaseBounds"][-1]
        self.assertEqual(certificate_get["logicalPairs"], MAX_CERTIFICATE_CHUNKS)
        self.assertEqual(certificate_get["logicalPairs"], 171)
        self.assertEqual(certificate_get["conditionalCompletionBoundNs"], 906_433_600)
        self.assertEqual(certificate_get["remainingPhaseMarginNs"], 93_566_400)
        self.assertTrue(all(row["exchangeMode"] == "BATCHED_PIPELINED_ONE_PHASE_RTT"
                            and row["perOperationStopAndWait"] is False
                            for row in self.report["phaseBounds"]))
        self.assertFalse(self.report["frozenCandidateTimingParameters"]["batchPhasesUsePerOperationStopAndWait"])
        self.assertIn("not one RTT per logical operation",
                      self.report["model"]["phaseExecution"]["pathDelayAccounting"])

    def test_conservative_trial_and_abort_projection_fit_work_deadline(self):
        projection = self.report["observedAttempt3TimingProjection"]
        self.assertLess(projection["candidateFailureWorstPlusAbortReserveNs"],
                        self.report["frozenCandidateTimingParameters"]["workDeadlineNs"])
        self.assertGreater(projection["workDeadlineSlackNs"], 0)

    def test_fifteen_trial_and_server_session_deadlines_are_ordered(self):
        projection = self.report["observedAttempt3TimingProjection"]
        params = self.report["frozenCandidateTimingParameters"]
        self.assertEqual(params["qualificationTrialCount"], 15)
        self.assertLess(projection["preregisteredMatrixHardDeadlineProjectionNs"],
                        params["matrixDeadlineNs"])
        self.assertEqual(projection["preregisteredMatrixHardDeadlineProjectionNs"],
                         15 * params["hardPerCertificateTerminalDeadlineNs"])
        self.assertEqual(projection["matrixDeadlineSlackNs"],
                         params["matrixDeadlineNs"] - projection["preregisteredMatrixHardDeadlineProjectionNs"])
        self.assertLess(params["matrixDeadlineNs"], params["serverSessionTimeoutNs"])
        self.assertTrue(self.report["checks"]["preregistered_15_trial_hard_deadline_projection_below_300s"])

    def test_triplicate_wire_budget_is_bounded(self):
        self.assertEqual(self.report["transferDatagramCountPerTrial"], 1188)
        self.assertEqual(self.report["wireByteUpperBoundPerTrial"]["applicationBytes"]["requestBytes"], 285975)
        self.assertEqual(self.report["wireByteUpperBoundPerTrial"]["applicationBytes"]["responseBytes"], 548169)
        self.assertEqual(self.report["wireByteUpperBoundPerTrial"]["applicationBytes"]["totalBytes"], 834144)
        self.assertEqual(self.report["wireByteUpperBoundPerTrial"]["ipBytesAt48ByteHeadersOnly"]["totalBytes"], 891168)
        self.assertEqual(self.report["wireVectorLedger"]["maximumPayloadBytes"], 1000)
        self.assertEqual(self.report["wireVectorLedger"]["perMessageMaximumCanonicalUtf8Bytes"]["sampleRequest"], 916)
        self.assertEqual(self.report["wireVectorLedger"]["perMessageMaximumCanonicalUtf8Bytes"]["certificateChunk"], 1000)
        self.assertEqual(self.report["wireByteUpperBoundPerTrial"]["failedTrialAbortApplicationBytesUpperBound"], 2946)


if __name__ == "__main__":
    unittest.main(verbosity=2)

