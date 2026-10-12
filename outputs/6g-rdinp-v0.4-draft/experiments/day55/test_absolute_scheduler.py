import hashlib
import json
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


def load_rows():
    return [json.loads(line) for line in (DATA / "absolute-scheduler-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class AbsoluteSchedulerTests(unittest.TestCase):
    def test_D55_R01_execution_set_is_complete(self):
        rows = load_rows()
        self.assertEqual(len(rows), 176)
        self.assertEqual(sum(row["scenario"] in {"IN_BOUND", "B_PLUS_ONE"} for row in rows), 144)
        self.assertEqual(sum(row["scenario"] == "EARLY_RESPONSE_CANCELS" for row in rows), 20)
        self.assertEqual(sum(row["scenario"] == "DEADLINE_MINUS_ONE" for row in rows), 12)

    def test_D55_R02_absolute_schedule_has_no_hidden_wait(self):
        rows = load_rows()
        self.assertTrue(all(row["absoluteSchedule"] for row in rows))
        self.assertTrue(all(row["noUnprofiledWait"] for row in rows))
        for row in rows:
            for event in (item for item in row["events"] if item["event"] == "SEND"):
                self.assertEqual(event["plannedAtMs"], (event["attempt"] - 1) * row["R"])

    def test_D55_R03_every_execution_is_state_safe_and_bounded(self):
        rows = load_rows()
        self.assertTrue(all(row["stateSafe"] for row in rows))
        self.assertTrue(all(row["attemptsSent"] <= row["B"] + 1 for row in rows))
        self.assertFalse(any(event["event"] == "SEND" and event["actualAtMs"] > row["plannedGuardMs"] for row in rows for event in row["events"]))

    def test_D55_R04_pre_admission_rejects_without_send(self):
        rows = [row for row in load_rows() if row["scenario"] == "DEADLINE_MINUS_ONE"]
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(row["outcome"] == "REJECTED_TIME_BUDGET" and row["attemptsSent"] == 0 for row in rows))

    def test_D55_R05_early_response_cancels_future_retry(self):
        rows = [row for row in load_rows() if row["scenario"] == "EARLY_RESPONSE_CANCELS"]
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(row["outcome"] == "RESPONSE_ACCEPTED" and row["acceptedResponseAttempt"] == 1 for row in rows))
        self.assertTrue(all(row["cancelledRetries"] >= 1 for row in rows))

    def test_D55_R06_negative_timing_result_is_not_hidden(self):
        summary = json.loads((HERE / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        self.assertLess(summary["expectedOutcomePassed"], summary["executions"])
        self.assertEqual(summary["deterministicTimingGate"], "BLOCKED_LOCAL_SCHEDULER_BOUND")
        self.assertGreater(summary["maxObservedSendJitterMs"], 20)
        self.assertGreater(summary["maxObservedGuardDispatchJitterMs"], 20)

    def test_D55_R07_one_persistent_socket_and_no_per_attempt_timeout(self):
        source = (HERE / "absolute_retry_client.mjs").read_text(encoding="utf-8")
        self.assertEqual(source.count("dgram.createSocket"), 1)
        self.assertNotIn("socket.setTimeout", source)
        self.assertNotIn("await sleep", source)
        self.assertIn("LOCAL_SCHEDULER_OVERRUN", source)

    def test_D55_R08_portability_failure_is_audited(self):
        audit = json.loads((DATA / "initial-run-remediation.json").read_text(encoding="utf-8"))
        self.assertEqual(audit["passed"], 157)
        self.assertEqual(audit["classification"], "HARNESS_PORTABILITY_DEFECT")
        self.assertFalse(audit["protocolFindingInvalidated"])

    def test_D55_R09_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        bad = [item["path"] for item in manifest["files"] if hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest() != item["sha256"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
