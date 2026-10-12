import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPRESENTATIVES = json.loads(
    (ROOT / "experiments" / "day44" / "data" / "representative-scenarios.json").read_text(encoding="utf-8")
)


class MultiResourceTerminalConformanceTests(unittest.TestCase):
    def states(self, scenario):
        evidence = REPRESENTATIVES[scenario]
        return {item["transaction"]["state"] for item in evidence["resources"].values()}

    def test_D44_C01_durable_commit_is_replayed_to_both_resources(self):
        evidence = REPRESENTATIVES["P05_COORDINATOR_CRASH_AFTER_DECISION_LOG"]
        self.assertEqual(evidence["coordinator"]["decision"], "COMMIT")
        self.assertEqual(self.states("P05_COORDINATOR_CRASH_AFTER_DECISION_LOG"), {"COMMITTED"})
        digests = {item["transaction"]["decision_digest"] for item in evidence["resources"].values()}
        self.assertEqual(digests, {json.loads(evidence["coordinator"]["certificate_json"])["certificateDigest"]})

    def test_D44_C02_crash_stage_determines_abort_or_same_commit(self):
        for scenario in ("P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE", "P04_COORDINATOR_CRASH_ALL_PREPARED"):
            self.assertEqual(REPRESENTATIVES[scenario]["coordinator"]["decision"], "ABORT")
            self.assertEqual(self.states(scenario), {"ABORTED"})
        partial = "P06_COORDINATOR_CRASH_MID_BROADCAST"
        self.assertEqual(REPRESENTATIVES[partial]["coordinator"]["decision"], "COMMIT")
        self.assertEqual(self.states(partial), {"COMMITTED"})

    def test_D44_C03_invalid_decisions_fail_closed_then_recover(self):
        early = REPRESENTATIVES["P09_DECISION_BEFORE_PREPARE"]
        tampered = REPRESENTATIVES["P10_TAMPERED_CERTIFICATE_REPLAY"]
        self.assertEqual(early["row"]["earlyDecisionRejected"], 1)
        self.assertEqual(tampered["row"]["tamperRejected"], 1)
        self.assertEqual(self.states("P09_DECISION_BEFORE_PREPARE"), {"COMMITTED"})
        self.assertEqual(self.states("P10_TAMPERED_CERTIFICATE_REPLAY"), {"COMMITTED"})


if __name__ == "__main__":
    unittest.main()
