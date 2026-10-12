import csv
import json
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


class ReplicatedResourceEventStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (HERE / "data" / "event-accounting.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.rep = json.loads((HERE / "data" / "representative-scenarios.json").read_text(encoding="utf-8"))
        cls.definition = json.loads((HERE / "data" / "study-definition.json").read_text(encoding="utf-8"))
        cls.ledger = json.loads((HERE / "data" / "component-ledger.json").read_text(encoding="utf-8"))

    def scenario(self, name):
        return [r for r in self.rows if r["scenario"] == name]

    def test_D47_R01_complete_unique_grid(self):
        self.assertEqual(len(self.rows), 5760)
        self.assertEqual(len({r["traceId"] for r in self.rows}), 5760)

    def test_D47_R02_all_event_oracles_pass(self):
        self.assertTrue(all(r["passed"] == "1" for r in self.rows))

    def test_D47_R03_normal_boundary_reaches_path_bound_exactly(self):
        rows = self.scenario("E02_NORMAL_BOUNDARY_LOSS")
        self.assertTrue(all(r["terminalAtMs"] == r["pathBoundMs"] for r in rows))

    def test_D47_R04_coordinator_recovery_boundary_reaches_path_bound(self):
        rows = self.scenario("E04_COORDINATOR_RECOVERY_BOUNDARY")
        self.assertTrue(all(r["messageLegs"] == "11" and r["proofDeliveries"] == "1" for r in rows))
        self.assertTrue(all(r["terminalAtMs"] == r["pathBoundMs"] for r in rows))

    def test_D47_R05_resource_recovery_closes_certified_deadline(self):
        rows = self.scenario("E10_CLOSED_DEADLINE_RESOURCE_RECOVERY")
        self.assertTrue(all(r["messageLegs"] == "8" and r["proofDeliveries"] == "2" for r in rows))
        self.assertTrue(all(r["terminalAtMs"] == r["pathBoundMs"] == r["certifiedDeadlineMs"] for r in rows))

    def test_D47_R06_zero_loss_has_nonnegative_slack(self):
        names = {"E01_NORMAL_ZERO_LOSS", "E03_COORDINATOR_RECOVERY_ZERO_LOSS", "E05_RESOURCE_RECOVERY_ZERO_LOSS"}
        rows = [r for r in self.rows if r["scenario"] in names]
        self.assertTrue(all(int(r["slackToPathBoundMs"]) >= 0 for r in rows))

    def test_D47_R07_ack_and_mixed_loss_are_budget_equivalent(self):
        ack = {(r["profileId"], r["sourceProfileId"]): r for r in self.scenario("E07_PROOF_ACK_LOSS_BOUNDARY")}
        mixed = {(r["profileId"], r["sourceProfileId"]): r for r in self.scenario("E08_PROOF_MIXED_LOSS_BOUNDARY")}
        self.assertTrue(all(ack[key]["terminalAtMs"] == mixed[key]["terminalAtMs"] for key in ack))
        self.assertTrue(all(int(r["ackLosses"]) > 0 or r["boundedConsecutiveLosses"] == "0" for r in ack.values()))

    def test_D47_R08_b_plus_one_is_reported_without_completion(self):
        rows = self.scenario("E09_PROOF_B_PLUS_ONE_BREACH")
        self.assertTrue(all(r["status"] == "ASSUMPTION_BOUND_EXCEEDED" and r["inContract"] == "0" for r in rows))
        self.assertTrue(all(r["radioState"] == r["bufferState"] == "PREPARED" for r in rows))
        self.assertTrue(all(r["withinCertifiedDeadline"] == "1" and r["noFalseCompletion"] == "1" for r in rows))

    def test_D47_R09_representative_events_are_contiguous_and_accounted(self):
        for trace in self.rep.values():
            events = trace["events"]
            self.assertEqual(sum(e["durationMs"] for e in events), trace["terminalAtMs"])
            self.assertTrue(all(e["sequence"] == i + 1 for i, e in enumerate(events)))
            self.assertTrue(all(i == 0 or e["startAtMs"] == events[i - 1]["atMs"] for i, e in enumerate(events)))

    def test_D47_R10_formula_terms_have_event_coverage_without_wall_clock(self):
        self.assertEqual(self.ledger["resourceRecovery"]["hopInstances"], 8)
        self.assertEqual(self.ledger["resourceRecovery"]["proofInstances"], 2)
        self.assertIn("no radio probability", self.definition["claimBoundary"])
        self.assertTrue(all("wall" not in key.lower() for key in self.rows[0]))


if __name__ == "__main__":
    unittest.main()
