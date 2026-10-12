import csv
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


class TimingAblationStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (HERE / "data" / "ablation-results.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.witnesses = json.loads((HERE / "data" / "minimal-counterexamples.json").read_text(encoding="utf-8"))
        cls.definition = json.loads((HERE / "data" / "study-definition.json").read_text(encoding="utf-8"))

    def rows_for(self, ablation):
        return [r for r in self.rows if r["ablationId"] == ablation]

    def test_D48_R01_complete_unique_grid(self):
        self.assertEqual(len(self.rows), 3456)
        self.assertEqual(len({(r["profileId"], r["sourceProfileId"], r["ablationId"]) for r in self.rows}), 3456)

    def test_D48_R02_exact_counterexample_counts(self):
        counts = Counter(r["ablationId"] for r in self.rows if r["counterexampleFound"] == "1")
        self.assertEqual(counts, {
            "A01_NORMAL_ONLY_ADMISSION": 576,
            "A02_DROP_SECOND_PROOF_REPLAY": 576,
            "A03_DROP_TERMINAL_ACK": 576,
            "A04_DROP_CLOCK_MARGIN": 288,
            "A05_OPEN_DEADLINE_BOUNDARY": 576,
            "A06_SPLIT_DATA_ACK_LOSS_BUDGET": 384,
        })

    def test_D48_R03_one_deterministic_minimal_witness_per_ablation(self):
        self.assertEqual(set(self.witnesses), set(self.definition["ablationIds"]))
        self.assertEqual(sum(r["minimalWitness"] == "1" for r in self.rows), 6)
        for ablation in self.witnesses:
            candidates = [r for r in self.rows_for(ablation) if r["counterexampleFound"] == "1"]
            expected = min(candidates, key=lambda r: (
                int(r["failureMarginMs"]), int(r["correctActualMs"]), r["profileId"], r["sourceProfileId"]
            ))
            self.assertEqual(expected["minimalWitness"], "1")

    def test_D48_R04_normal_only_always_underbudgets_fault_profile(self):
        rows = self.rows_for("A01_NORMAL_ONLY_ADMISSION")
        self.assertTrue(all(int(r["correctActualMs"]) > int(r["flawedDeadlineMs"]) for r in rows))

    def test_D48_R05_second_proof_replay_has_strict_positive_cost(self):
        rows = self.rows_for("A02_DROP_SECOND_PROOF_REPLAY")
        self.assertTrue(all(int(r["failureMarginMs"]) > 0 for r in rows))
        self.assertTrue(all(r["violatedInvariant"] == "withinCertifiedDeadline" for r in rows))

    def test_D48_R06_terminal_ack_cannot_be_replaced_by_persistence(self):
        rows = self.rows_for("A03_DROP_TERMINAL_ACK")
        self.assertTrue(all(int(r["failureMarginMs"]) > 0 and r["flawedOutcome"] == "DEADLINE_MISS" for r in rows))

    def test_D48_R07_clock_ablation_activates_iff_epsilon_positive(self):
        rows = self.rows_for("A04_DROP_CLOCK_MARGIN")
        self.assertTrue(all((r["counterexampleFound"] == "1") == (int(r["clockErrorMs"]) > 0) for r in rows))

    def test_D48_R08_open_boundary_is_zero_ms_semantic_counterexample(self):
        rows = self.rows_for("A05_OPEN_DEADLINE_BOUNDARY")
        self.assertTrue(all(r["counterexampleFound"] == "1" and r["failureMarginMs"] == "0" for r in rows))
        self.assertTrue(all(r["expectedOutcome"] == "COMMIT_AT_CLOSED_BOUNDARY" and r["flawedOutcome"] == "REJECTED_AT_EQUALITY" for r in rows))

    def test_D48_R09_split_loss_budget_activates_iff_b_positive(self):
        rows = self.rows_for("A06_SPLIT_DATA_ACK_LOSS_BUDGET")
        for r in rows:
            b, retry, fragments = int(r["boundedConsecutiveLosses"]), int(r["retryIntervalMs"]), int(r["proofFragments"])
            self.assertEqual(r["counterexampleFound"] == "1", b > 0)
            self.assertEqual(int(r["failureMarginMs"]), (8 + 2 * fragments) * b * retry)

    def test_D48_R10_witness_trace_is_real_but_not_public_protocol_endpoint(self):
        for item in self.witnesses.values():
            trace = item["supportingCorrectTrace"]
            self.assertEqual(sum(e["durationMs"] for e in trace["events"]), trace["terminalAtMs"])
        openapi = (ROOT / "replicated-resource-timing.openapi.yaml").read_text(encoding="utf-8")
        self.assertNotIn("TIMING_ABLATION_COUNTEREXAMPLE", openapi)


if __name__ == "__main__":
    unittest.main()
