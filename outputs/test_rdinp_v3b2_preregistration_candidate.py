#!/usr/bin/env python3
"""Arithmetic and identity checks for the unfrozen v3b2 preregistration."""
import hashlib
import unittest

from build_rdinp_v3b2_preregistration_candidate import (
    WIRE_LEDGER_PATH,
    build_plan,
    canonical_bytes,
)


class PreregistrationCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build_plan()

    def test_plan_digest_is_canonical_and_self_consistent(self):
        plan = dict(self.plan)
        declared = plan.pop("planSha256")
        self.assertEqual(declared, hashlib.sha256(canonical_bytes(plan)).hexdigest())
        self.assertEqual(self.plan["planStatus"], "UNFROZEN_LOCAL_PREREGISTRATION_CANDIDATE")

    def test_exact_five_scenarios_three_repetitions_and_unique_trial_ids(self):
        trials = self.plan["matrix"]["trials"]
        self.assertEqual(len(trials), 15)
        self.assertEqual(len(set(item["trialId"] for item in trials)), 15)
        self.assertEqual(self.plan["matrix"]["scenarioCount"], 5)
        self.assertEqual(self.plan["matrix"]["repetitionsPerScenario"], 3)
        self.assertEqual(self.plan["attemptPolicy"]["maximumFreshRunAttempts"], 1)

    def test_composed_probe_failure_reaches_attempt_nine(self):
        rows = [item for item in self.plan["matrix"]["trials"]
                if item["scenario"] == "COMPOSED_B2"]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row["probe"]["expectedSuccessfulTargetAttempt"], 9)
            self.assertEqual(row["probe"]["requestDropAttempts"], [1, 2, 4, 5, 7, 8])
            self.assertEqual(row["probe"]["responseDropAttempts"], [3, 6])

    def test_exact_transfer_loss_and_capture_aggregate(self):
        expected = self.plan["expectedAggregate"]
        self.assertEqual(expected["finalizeLogicalOperationsMaximum"], 2382)
        self.assertEqual(expected["finalizeTransferDatagramsAttemptedFormula"],
                         "sum(162 + 6*C_i for each COMMITTED trial) + 12 per ABORTED trial")
        self.assertEqual(expected["finalizeTransferDatagramsAttemptedMinimum"], 2052)
        self.assertEqual(expected["finalizeTransferDatagramsAttemptedMaximum"], 14292)
        self.assertEqual(expected["finalizeRequestDatagramsIngressMaximum"], 7146)
        self.assertEqual(expected["finalizeRequestDatagramsDroppedMaximum"], 2382)
        self.assertEqual(expected["finalizeRequestDatagramsForwardedMaximum"], 4764)
        self.assertEqual(expected["finalizeResponseDatagramsIngressMaximum"], 7146)
        self.assertEqual(expected["finalizeResponseDatagramsDroppedMaximum"], 2382)
        self.assertEqual(expected["finalizeResponseDatagramsForwardedMaximum"], 4764)
        self.assertEqual(expected["probeRequestDatagramsIngress"], 405)
        self.assertEqual(expected["probeRequestDatagramsDropped"], 18)
        self.assertEqual(expected["probeRequestDatagramsForwarded"], 387)
        self.assertEqual(expected["probeResponseDatagramsIngress"], 387)
        self.assertEqual(expected["probeResponseDatagramsDropped"], 12)
        self.assertEqual(expected["probeResponseDatagramsForwarded"], 375)
        self.assertEqual(expected["relayDatagramsIngressTotalMaximum"], 15084)
        self.assertEqual(expected["relayDatagramsDroppedTotalMaximum"], 4794)
        self.assertEqual(expected["relayDatagramsForwardedTotalMaximum"], 10290)
        capture = expected["pcapRecordsAtExternalPortCapture"]
        self.assertEqual(capture["clientRequestIngressMinimum"], 1431)
        self.assertEqual(capture["clientRequestIngressMaximum"], 7551)
        self.assertEqual(capture["forwardedServerResponseEgressMinimum"], 1059)
        self.assertEqual(capture["forwardedServerResponseEgressMaximum"], 5139)
        self.assertEqual(capture["expectedAggregateRecordsFormula"],
                         "sum per-trial formula bound to each accepted COMMIT_ACK chunkCount; aggregate min/max are bounds, not a fixed count")
        self.assertEqual(capture["minimumAggregateRecords"], 2490)
        self.assertEqual(capture["maximumAggregateRecords"], 12690)

    def test_probe_aggregates_are_sums_of_the_frozen_trial_attempt_vectors(self):
        trials = self.plan["matrix"]["trials"]
        expected = self.plan["expectedAggregate"]
        client_sends = sum(row["probe"]["expectedClientSends"] for row in trials)
        request_drops = sum(len(row["probe"]["requestDropAttempts"]) for row in trials)
        server_sends = sum(row["probe"]["expectedServerResponses"] for row in trials)
        response_drops = sum(len(row["probe"]["responseDropAttempts"]) for row in trials)
        client_receives = sum(row["probe"]["expectedClientResponses"] for row in trials)
        self.assertEqual((client_sends, request_drops, client_sends-request_drops), (405, 18, 387))
        self.assertEqual((server_sends, response_drops, server_sends-response_drops), (387, 12, 375))
        self.assertEqual(expected["probeRequestDatagramsIngress"], client_sends)
        self.assertEqual(expected["probeRequestDatagramsDropped"], request_drops)
        self.assertEqual(expected["probeRequestDatagramsForwarded"], client_sends-request_drops)
        self.assertEqual(expected["probeResponseDatagramsIngress"], server_sends)
        self.assertEqual(expected["probeResponseDatagramsDropped"], response_drops)
        self.assertEqual(expected["probeResponseDatagramsForwarded"], client_receives)

    def test_certificate_chunk_count_drives_exact_preregistered_transfer_formula(self):
        rows = [item for item in self.plan["matrix"]["trials"]
                if item["expectsCandidateCertificate"]]
        self.assertEqual(len(rows), 12)
        for row in rows:
            transfer = row["finalizeTransfer"]
            self.assertEqual(transfer["certificateChunkCountRule"], {
                "formula": "ceil(certificatePayloadBytes / 384)",
                "minimum": 1,
                "maximum": 171,
                "source": "accepted, transfer-identity-bound B0_FINALIZE_COMMIT_ACK",
            })
            self.assertEqual(transfer["expectedTransferDatagramsFormula"],
                             "162 + 6 * certificateChunkCount")
            self.assertEqual(transfer["expectedTransferDatagramsMaximum"], 1188)
            self.assertEqual(transfer["expectedClientRequestDatagramsFormula"],
                             "81 + 3 * certificateChunkCount")
            self.assertIsNone(transfer["expectedTransferDatagrams"])
        for chunks in (1, 7, 171):
            self.assertEqual(162 + 6 * chunks, {1: 168, 7: 204, 171: 1188}[chunks])

    def test_terminal_and_certificate_counts(self):
        matrix = self.plan["matrix"]
        self.assertEqual(matrix["successCertificatesExpected"], 12)
        self.assertEqual(matrix["sharedAbortTerminalsExpected"], 3)
        self.assertEqual(self.plan["expectedAggregate"]["terminalDistribution"],
                         {"COMMITTED": 12, "ABORTED": 3})
        self.assertEqual(self.plan["expectedAggregate"]["lifecycleObservations"], 48)

    def test_matrix_deadline_covers_all_trials_with_fixed_margin(self):
        runtime = self.plan["runtimeProfile"]
        total = runtime["perTrialTerminalDeadlineMs"] * self.plan["matrix"]["expectedTrials"]
        self.assertEqual(total, 285000)
        self.assertLess(total, runtime["matrixDeadlineMs"])
        self.assertEqual(runtime["matrixDeadlineMs"] - total, 15000)
        self.assertLess(runtime["matrixDeadlineMs"], runtime["serverSessionTimeoutMs"])

    def test_plan_binds_exact_local_wire_vector_sizes_and_aggregate_bytes(self):
        contract = self.plan["wireSizeContract"]
        self.assertEqual(contract["maximumUdpPayloadBytes"], 1000)
        self.assertEqual(contract["maximumCanonicalUtf8BytesByMessageType"]["sampleRequest"], 916)
        self.assertEqual(contract["maximumCanonicalUtf8BytesByMessageType"]["certificateChunk"], 1000)
        success = contract["successfulTransferApplicationBytesUpperBound"]
        self.assertEqual(success, {"request": 285975, "response": 548169, "total": 834144})
        aggregate = self.plan["expectedAggregate"]
        self.assertEqual(aggregate["finalizeRequestApplicationBytesAttemptedMaximum"], 3442167)
        self.assertEqual(aggregate["finalizeResponseApplicationBytesAttemptedMaximum"], 6586461)
        self.assertEqual(aggregate["finalizeApplicationBytesAttemptedMaximum"], 10028628)
        runtime = self.plan["runtimeProfile"]
        self.assertEqual(runtime["transferPhaseDeadlinesMs"], {
            "BEGIN": 800, "SAMPLE_BATCH": 800, "COMMIT": 800, "CERTIFICATE_GET": 1000,
        })
        self.assertEqual(runtime["normalTransferPhaseDeadlineBudgetMs"], 3400)
        self.assertEqual(runtime["transferLeaseSlackAfterPhaseAndAbortMs"], 800)
        self.assertEqual(runtime["maximumCertificateChunks"], 171)
        self.assertEqual(runtime["phaseExecutionMode"], "BATCHED_PIPELINED_ONE_PHASE_RTT")
        self.assertFalse(runtime["perOperationStopAndWait"])
        self.assertIn("sampleIndex 1..25", runtime["sampleGroupOrder"])
        self.assertEqual(self.plan["runtimeProfile"]["wireVectorLedgerSha256"],
                         hashlib.sha256(WIRE_LEDGER_PATH.read_bytes()).hexdigest())
        self.assertEqual(self.plan["runtimeProfile"]["schemaSha256"],
                         self.plan["wireSizeContract"]["schemaSha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
