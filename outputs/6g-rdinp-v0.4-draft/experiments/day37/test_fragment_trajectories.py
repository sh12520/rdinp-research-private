from __future__ import annotations

import csv
import json
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from fragment_network import simulate_fragment_transport  # noqa: E402


class FragmentTrajectoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((HERE / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        with (HERE / "data" / "trajectory-results.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_D37_R01_cartesian_domain_is_complete(self):
        self.assertEqual(1512, len(self.rows)); self.assertEqual(216, len({r["profileId"] for r in self.rows}))

    def test_D37_R02_trajectory_ids_are_unique(self):
        self.assertEqual(1512, len({r["trajectoryId"] for r in self.rows}))

    def test_D37_R03_all_in_contract_runs_learn_by_bound(self):
        self.assertEqual(1296, self.summary["inContract"]["learnedByCalculatedBound"])

    def test_D37_R04_all_in_contract_runs_reassemble_and_write_once(self):
        self.assertEqual(1296, self.summary["inContract"]["completeReassembly"])
        self.assertEqual(1296, self.summary["inContract"]["singleLearnWrite"])

    def test_D37_R05_b_plus_one_fails_closed_by_deadline(self):
        self.assertEqual(216, self.summary["outOfContract"]["failClosedByDeadline"])

    def test_D37_R06_timeout_never_infers_commit_or_abort(self):
        self.assertEqual(216, self.summary["outOfContract"]["noDecisionInference"])

    def test_D37_R07_ack_loss_exercises_duplicate_suppression(self):
        coverage = self.summary["duplicateAndReorderCoverage"]
        self.assertEqual(coverage["ackLossExecutionsWithBPositive"], coverage["ackLossExecutionsWithDuplicatesWhenBPositive"])

    def test_D37_R08_late_duplicate_exercises_stale_arrival(self):
        coverage = self.summary["duplicateAndReorderCoverage"]
        self.assertEqual(coverage["lateDuplicateExecutionsWithMultiFragment"], coverage["lateDuplicateExecutionsWithReorderWhenMultiFragment"])

    def test_D37_R09_equality_completion_wins_over_deadline_guard(self):
        equality = [r for r in self.rows if r["pattern"] == "data_loss_max"]
        self.assertTrue(all(r["status"] == "LEARNED" and r["terminalAtMs"] == r["deadlineMs"] for r in equality))

    def test_D37_R10_public_vector_is_reproducible(self):
        contract = json.loads((HERE / "data" / "representative-contract.json").read_text(encoding="utf-8"))
        expected = json.loads((HERE / "data" / "representative-trace.json").read_text(encoding="utf-8"))
        self.assertEqual(expected, simulate_fragment_transport(contract, "ack_loss_max"))


if __name__ == "__main__":
    unittest.main()
