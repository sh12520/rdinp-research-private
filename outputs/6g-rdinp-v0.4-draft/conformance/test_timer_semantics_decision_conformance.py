import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day54"
DATA = DAY / "data"


class TimerSemanticsDecisionConformanceTests(unittest.TestCase):
    def test_D54_C01_unique_candidate_and_complete_boundaries(self):
        with (DATA / "option-comparison.csv").open(encoding="utf-8") as handle:
            options = list(csv.DictReader(handle))
        selected = [row for row in options if row["decision"] == "SELECTED"]
        vectors = json.loads((DATA / "boundary-vectors.json").read_text(encoding="utf-8"))
        self.assertEqual([(row["option"], int(row["totalScore"])) for row in selected], [("ABSOLUTE_RETRY_SCHEDULE", 28)])
        self.assertEqual(len(vectors), 12)
        self.assertTrue(all(item["passed"] for item in vectors))

    def test_D54_C02_closed_time_and_counterexamples_are_pinned(self):
        vectors = json.loads((DATA / "boundary-vectors.json").read_text(encoding="utf-8"))
        self.assertTrue(all(item["actualOutcome"] == "RESPONSE_ACCEPTED" for item in vectors if item["scenario"] == "RESPONSE_AT_GUARD"))
        self.assertTrue(all(item["actualOutcome"] == "REJECTED_TIME_BUDGET" for item in vectors if item["scenario"] == "DEADLINE_MINUS_ONE"))
        counterexamples = json.loads((DATA / "minimal-counterexamples.json").read_text(encoding="utf-8"))
        self.assertEqual([item["missingMs"] for item in counterexamples if "missingMs" in item], [80, 160])

    def test_D54_C03_candidate_remains_outside_production_registry(self):
        all_openapi = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*openapi.yaml"))
        registry = (ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8")
        self.assertNotIn("loss-detection-contract.schema.json", all_openapi)
        self.assertNotIn("loss-detection-contract.schema.json", registry)
        summary = json.loads((DATA / "decision-summary.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["productionSchemaChanged"])


if __name__ == "__main__":
    unittest.main()
