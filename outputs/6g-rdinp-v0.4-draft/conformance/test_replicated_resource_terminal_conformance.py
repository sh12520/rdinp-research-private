import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REP = json.loads((ROOT / "experiments" / "day45" / "data" / "representative-scenarios.json").read_text(encoding="utf-8"))


class ReplicatedResourceTerminalConformanceTests(unittest.TestCase):
    def states(self, name):
        return {value["transaction"]["state"] if value["transaction"] else "NONE"
                for value in REP[name]["resources"].values()}

    def test_D45_C01_no_quorum_precedes_resource_prepare(self):
        item = REP["Q03_NO_QUORUM_PRE_ADMISSION"]
        self.assertEqual(item["row"]["actualOutcome"], "REJECTED_NO_QUORUM")
        self.assertEqual(self.states("Q03_NO_QUORUM_PRE_ADMISSION"), {"NONE"})

    def test_D45_C02_quorum_intersection_controls_recovery_value(self):
        inherited = REP["Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS"]
        abandoned = REP["Q05_CRASH_AFTER_ONE_ACCEPT_LOST"]
        self.assertEqual(inherited["result"]["decision"], "COMMIT")
        self.assertEqual(abandoned["result"]["decision"], "ABORT")
        self.assertEqual(self.states("Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS"), {"COMMITTED"})
        self.assertEqual(self.states("Q05_CRASH_AFTER_ONE_ACCEPT_LOST"), {"ABORTED"})

    def test_D45_C03_offline_proof_and_invalid_receipt_guards(self):
        offline = REP["Q07_SIGNERS_OFFLINE_PROOF_DELIVERY"]
        self.assertEqual(offline["row"]["offlineProofAccepted"], 1)
        self.assertEqual(len(offline["result"]["quorumProof"]["acceptReceipts"]), 2)
        self.assertEqual(REP["Q09_DUPLICATE_RECEIPT_PROOF"]["row"]["duplicateProofRejected"], 1)
        self.assertEqual(REP["Q10_TAMPERED_RECEIPT_PROOF"]["row"]["tamperProofRejected"], 1)


if __name__ == "__main__":
    unittest.main()
