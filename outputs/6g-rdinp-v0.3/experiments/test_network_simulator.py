from __future__ import annotations

import json
import unittest
from pathlib import Path

from network_simulator import run_scenario


HERE = Path(__file__).resolve().parent


class NetworkSimulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scenarios = {
            row["name"]: row
            for row in json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))
        }

    def run_named(self, name: str):
        return run_scenario(self.scenarios[name])

    def test_all_expected_outcomes(self):
        for name, scenario in self.scenarios.items():
            with self.subTest(name=name):
                result = run_scenario(scenario)
                self.assertEqual(scenario["expectedOutcome"], result["metrics"]["actualOutcome"])
                self.assertTrue(result["metrics"]["passed"])
                self.assertFalse(result["metrics"]["oversold"])

    def test_worst_case_uses_exact_directional_budget(self):
        metrics = self.run_named("worst_case_loss_at_bound")["metrics"]
        self.assertEqual(6, metrics["physicalTxIR"])
        self.assertEqual(4, metrics["physicalTxRI"])
        self.assertEqual(10, metrics["physicalTxTotal"])
        self.assertTrue(metrics["deadlineMet"])
        self.assertFalse(metrics["assumptionViolated"])

    def test_retries_are_byte_equivalent_logical_messages(self):
        trace = self.run_named("worst_case_loss_at_bound")["trace"]
        attempts = [row for row in trace if row["event"] == "TRANSMIT_ATTEMPT"]
        by_message = {}
        for row in attempts:
            by_message.setdefault(row["messageId"], []).append(row)
        self.assertTrue(any(len(rows) > 1 for rows in by_message.values()))
        for rows in by_message.values():
            self.assertEqual(1, len({row["payloadDigest"] for row in rows}))
            self.assertEqual(1, len({row["logicalDigest"] for row in rows}))
            self.assertEqual(1, len({row["bytes"] for row in rows}))

    def test_duplicates_do_not_double_commit(self):
        result = self.run_named("ack_loss_and_duplicates")
        resource = result["snapshot"]["resources"][0]
        self.assertEqual(10.0, resource["committed"])
        self.assertEqual(0.0, resource["tentative"])
        self.assertEqual(3, result["metrics"]["duplicateDeliveries"])

    def test_exceeded_loss_bound_enters_recovery(self):
        metrics = self.run_named("loss_bound_exceeded")["metrics"]
        self.assertEqual("RECOVERY_REQUIRED", metrics["iState"])
        self.assertEqual("NO_RECORD", metrics["rState"])
        self.assertTrue(metrics["assumptionViolated"])
        self.assertFalse(metrics["deadlineMet"])

    def test_resource_drop_is_fail_safe(self):
        before = self.run_named("resource_drop_before_offer")
        self.assertEqual("REJECTED", before["metrics"]["rState"])
        after = self.run_named("resource_drop_after_reservation")
        self.assertEqual("RECOVERY_REQUIRED", after["metrics"]["rState"])
        self.assertFalse(after["metrics"]["oversold"])

    def test_security_and_stale_frames_are_dropped(self):
        metrics = self.run_named("stale_reorder_and_unauthenticated")["metrics"]
        self.assertEqual(1, metrics["authenticationDrops"])
        self.assertEqual(1, metrics["staleReplays"])
        self.assertEqual("CONFIRMED", metrics["actualOutcome"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

