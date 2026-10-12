import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day55"
DATA = DAY / "data"


def rows():
    return [json.loads(line) for line in (DATA / "absolute-scheduler-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class AbsoluteSchedulerConformanceTests(unittest.TestCase):
    def test_D55_C01_absolute_schedule_is_bounded_and_state_safe(self):
        values = rows()
        self.assertEqual(len(values), 176)
        self.assertTrue(all(item["absoluteSchedule"] and item["noUnprofiledWait"] for item in values))
        self.assertTrue(all(item["stateSafe"] and item["attemptsSent"] <= item["B"] + 1 for item in values))
        self.assertFalse(any(event["event"] == "SEND" and event["actualAtMs"] > item["plannedGuardMs"] for item in values for event in item["events"]))

    def test_D55_C02_local_scheduler_gap_blocks_deterministic_claim(self):
        summary = json.loads((DAY / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["safetyPassed"], 176)
        self.assertLess(summary["expectedOutcomePassed"], 176)
        self.assertGreater(summary["maxObservedSendJitterMs"], 20)
        self.assertGreater(summary["maxObservedGuardDispatchJitterMs"], 20)
        self.assertEqual(summary["deterministicTimingGate"], "BLOCKED_LOCAL_SCHEDULER_BOUND")

    def test_D55_C03_candidate_is_not_promoted_to_production_contract(self):
        summary = json.loads((DAY / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        registry = (ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8")
        openapi = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*openapi.yaml"))
        self.assertFalse(summary["productionSchemaChanged"])
        self.assertNotIn("loss-detection-contract.schema.json", registry)
        self.assertNotIn("loss-detection-contract.schema.json", openapi)


if __name__ == "__main__":
    unittest.main()
