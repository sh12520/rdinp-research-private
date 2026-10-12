import csv
import json
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


class ReplicatedResourceStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (HERE / "data" / "replicated-resource-results.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.summary = json.loads((HERE / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        cls.representatives = json.loads((HERE / "data" / "representative-scenarios.json").read_text(encoding="utf-8"))

    def scenario(self, name):
        return [row for row in self.rows if row["scenario"] == name]

    def test_D45_R01_complete_matrix(self):
        self.assertEqual(len(self.rows), 120)
        self.assertEqual(len({(r["scenario"], r["repeat"], r["sourceProfileId"]) for r in self.rows}), 120)

    def test_D45_R02_all_gates_pass(self):
        self.assertTrue(all(row["passed"] == "1" and row["faultGatePassed"] == "1" for row in self.rows))

    def test_D45_R03_atomic_resource_and_single_replica_decision(self):
        for field in ("terminalAtomic", "resourceSafe", "bindingSafe", "quorumProofSafe", "replicaSingleDecision"):
            self.assertTrue(all(row[field] == "1" for row in self.rows), field)

    def test_D45_R04_no_quorum_rejects_before_prepare(self):
        rows = self.scenario("Q03_NO_QUORUM_PRE_ADMISSION")
        self.assertTrue(all(r["actualOutcome"] == "REJECTED_NO_QUORUM" for r in rows))
        self.assertTrue(all(r["radioState"] == r["bufferState"] == "NONE" for r in rows))

    def test_D45_R05_single_accept_intersection_changes_recovery(self):
        inherited = self.scenario("Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS")
        lost = self.scenario("Q05_CRASH_AFTER_ONE_ACCEPT_LOST")
        self.assertTrue(all(r["actualOutcome"] == "COMMIT" for r in inherited))
        self.assertTrue(all(r["actualOutcome"] == "ABORT" for r in lost))

    def test_D45_R06_accept_quorum_survives_coordinator_crash(self):
        rows = self.scenario("Q06_CRASH_AFTER_ACCEPT_QUORUM")
        self.assertTrue(all(r["coordinatorCrashObserved"] == "1" and r["actualOutcome"] == "COMMIT" for r in rows))

    def test_D45_R07_signers_can_be_offline_during_delivery(self):
        rows = self.scenario("Q07_SIGNERS_OFFLINE_PROOF_DELIVERY")
        self.assertTrue(all(r["offlineProofAccepted"] == "1" and r["actualOutcome"] == "COMMIT" for r in rows))

    def test_D45_R08_resource_commit_is_durable(self):
        rows = self.scenario("Q08_RESOURCE_CRASH_AFTER_COMMIT")
        self.assertTrue(all(r["resourceCrashObserved"] == "1" and r["actualOutcome"] == "COMMIT" for r in rows))

    def test_D45_R09_duplicate_and_tampered_receipts_are_rejected(self):
        self.assertTrue(all(r["duplicateProofRejected"] == "1" for r in self.scenario("Q09_DUPLICATE_RECEIPT_PROOF")))
        self.assertTrue(all(r["tamperProofRejected"] == "1" for r in self.scenario("Q10_TAMPERED_RECEIPT_PROOF")))

    def test_D45_R10_wall_clock_is_diagnostic_only(self):
        self.assertIn("not Byzantine", self.summary["claimBoundary"])
        self.assertTrue(all(float(row["wallElapsedMs"]) > 0 for row in self.rows))


if __name__ == "__main__":
    unittest.main()
