import unittest

from analyze_rdinp_v3b0_finish_visibility_interleavings import analyze


class FinishVisibilityInterleavingTests(unittest.TestCase):
    def setUp(self):
        self.result = analyze()
        self.scenarios = dict((row["scenarioId"], row)
                              for row in self.result["scenarios"])

    def test_unsafe_send_before_commit_has_false_reject_schedules(self):
        row = self.scenarios["unsafe_send_then_commit_linearizable"]
        self.assertGreater(row["acknowledgedProbeMissingAtFinishReadSchedules"], 0)
        self.assertEqual(row["acceptedWithoutVisibleProbeCommitSchedules"], 0)

    def test_commit_before_send_and_linearizable_finish_read_is_causally_safe(self):
        row = self.scenarios["commit_before_send_linearizable"]
        self.assertGreater(row["legalScheduleCount"], 0)
        self.assertEqual(row["acknowledgedProbeMissingAtFinishReadSchedules"], 0)
        self.assertEqual(row["acceptedWithoutVisibleProbeCommitSchedules"], 0)

    def test_eventual_replica_can_miss_a_committed_acknowledged_probe(self):
        row = self.scenarios["commit_before_send_eventual_replica"]
        self.assertGreater(row["acknowledgedProbeMissingAtFinishReadSchedules"], 0)
        self.assertEqual(row["acceptedWithoutVisibleProbeCommitSchedules"], 0)

    def test_conclusion_keeps_storage_contract_open(self):
        conclusion = self.result["conclusion"]
        self.assertTrue(conclusion["commitBeforeResponseSendEliminatesSendBeforeCommitFalseReject"])
        self.assertTrue(conclusion["eventualReplicaCanStillReadStaleState"])
        self.assertEqual(conclusion["researchDecision"], "OPEN_D11_AND_SERVER_STORAGE_CONTRACT")


if __name__ == "__main__":
    unittest.main()
