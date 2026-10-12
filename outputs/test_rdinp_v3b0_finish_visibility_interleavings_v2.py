import unittest

from analyze_rdinp_v3b0_finish_visibility_interleavings_v2 import analyze


class TwoProbeFinishVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.result = analyze()
        self.cases = {(row["responseOrdering"], row["finishVisibility"]): row
                      for row in self.result["cases"]}

    def test_send_before_commit_can_leave_acknowledged_samples_missing(self):
        row = self.cases[("SEND_BEFORE_COMMIT", "LINEARIZABLE")]
        self.assertGreater(row["acknowledgedButIncompleteAtFinishReadSchedules"], 0)
        self.assertEqual(row["acceptedAtReadWithoutAllExpectedSamples"], 0)

    def test_commit_before_send_and_linearizable_read_sees_both_samples(self):
        row = self.cases[("COMMIT_BEFORE_SEND", "LINEARIZABLE")]
        self.assertEqual(row["visibleProbeCountAtFinishReadHistogram"],
                         {"0": 0, "1": 0, "2": row["legalScheduleCount"]})
        self.assertGreater(row["legalScheduleCount"], 0)
        self.assertEqual(row["acknowledgedButIncompleteAtFinishReadSchedules"], 0)

    def test_eventual_replica_can_see_only_a_subset_of_acknowledged_probes(self):
        row = self.cases[("COMMIT_BEFORE_SEND", "EVENTUAL_REPLICA")]
        histogram = row["visibleProbeCountAtFinishReadHistogram"]
        self.assertGreater(histogram["0"] + histogram["1"], 0)
        self.assertEqual(row["acknowledgedButIncompleteAtFinishReadSchedules"],
                         histogram["0"] + histogram["1"])

    def test_read_and_terminal_latch_are_not_assumed_atomic(self):
        row = self.cases[("COMMIT_BEFORE_SEND", "EVENTUAL_REPLICA")]
        self.assertGreater(row["readToLatchVisibilityChangeSchedules"], 0)
        self.assertTrue(self.result["conclusion"]["terminalSnapshotSerializationStillUnproven"])


if __name__ == "__main__":
    unittest.main()
