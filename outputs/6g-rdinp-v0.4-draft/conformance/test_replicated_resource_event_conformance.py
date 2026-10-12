import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day47" / "data"
REP = json.loads((DAY / "representative-scenarios.json").read_text(encoding="utf-8"))


class ReplicatedResourceEventConformanceTests(unittest.TestCase):
    def test_D47_C01_event_ledger_is_contiguous_and_exact(self):
        for trace in REP.values():
            events = trace["events"]
            self.assertEqual(sum(e["durationMs"] for e in events), trace["terminalAtMs"])
            self.assertTrue(all(e["sequence"] == i + 1 for i, e in enumerate(events)))
            self.assertTrue(all(i == 0 or e["startAtMs"] == events[i - 1]["atMs"] for i, e in enumerate(events)))

    def test_D47_C02_closed_resource_recovery_has_declared_components(self):
        trace = REP["E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"]
        self.assertEqual(trace["messageLegs"], 8)
        self.assertEqual(trace["proofDeliveries"], 2)
        self.assertEqual(trace["terminalAtMs"], trace["pathBoundMs"])
        self.assertEqual(trace["terminalAtMs"], trace["certifiedDeadlineMs"])
        self.assertEqual(set(trace["resourceStates"].values()), {"COMMITTED"})

    def test_D47_C03_breach_trace_has_no_false_terminal(self):
        trace = REP["E09_PROOF_B_PLUS_ONE_BREACH"]
        self.assertFalse(trace["inContract"])
        self.assertEqual(trace["status"], "ASSUMPTION_BOUND_EXCEEDED")
        self.assertEqual(set(trace["resourceStates"].values()), {"PREPARED"})
        self.assertTrue(trace["invariants"]["noFalseCompletion"])


if __name__ == "__main__":
    unittest.main()
