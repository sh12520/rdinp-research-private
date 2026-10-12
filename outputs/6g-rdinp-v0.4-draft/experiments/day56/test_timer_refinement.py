import csv
import hashlib
import json
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


class TimerRefinementTests(unittest.TestCase):
    def test_D56_R01_all_model_oracles_match(self):
        rows = json.loads((DATA / "model-check-results.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 7)
        self.assertEqual(sum(row["classification"] == "POSITIVE_MODEL" for row in rows), 4)
        self.assertEqual(sum(row["classification"] == "NEGATIVE_CONTROL" for row in rows), 3)
        self.assertTrue(all(row["passed"] for row in rows))

    def test_D56_R02_positive_state_spaces_are_complete(self):
        rows = json.loads((DATA / "model-check-results.json").read_text(encoding="utf-8"))
        positive = [row for row in rows if row["classification"] == "POSITIVE_MODEL"]
        self.assertEqual(sum(row["generatedStates"] for row in positive), 1192)
        self.assertEqual(sum(row["distinctStates"] for row in positive), 650)
        for row in positive:
            log = (DATA / row["log"]).read_text(encoding="utf-8")
            self.assertIn("No error has been found", log)

    def test_D56_R03_three_mutations_have_targeted_counterexamples(self):
        items = json.loads((DATA / "minimal-counterexamples.json").read_text(encoding="utf-8"))
        self.assertEqual([item["violatedInvariant"] for item in items], ["NoPrematureBreachReject", "AtMostOneAcceptance", "ClosedBoundaryAccepted"])
        self.assertEqual([item["traceStates"] for item in items], [6, 7, 7])

    def test_D56_R04_formula_boundary_grid_is_closed(self):
        rows = json.loads((DATA / "refinement-boundary-vectors.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 432)
        self.assertTrue(all(row["passed"] for row in rows))
        self.assertEqual(sum(row["boundary"] == "EQUALITY" and row["admitted"] for row in rows), 216)
        self.assertEqual(sum(row["boundary"] == "DEADLINE_MINUS_ONE" and not row["admitted"] for row in rows), 216)

    def test_D56_R05_each_local_term_has_necessity_witnesses(self):
        with (DATA / "formula-ablation-summary.csv").open(encoding="utf-8") as handle:
            values = {row["term"]: int(row["profilesInvalidated"]) for row in csv.DictReader(handle)}
        self.assertEqual(values, {"JSend": 144, "JRecv": 144, "JGuard": 108, "all-local-terms": 204})

    def test_D56_R06_model_pins_formula_and_same_time_priority(self):
        source = (HERE / "RDINP_AbsoluteTimer.tla").read_text(encoding="utf-8")
        self.assertIn("CertifiedGuard == B * R + JSend + S + JRecv", source)
        self.assertIn("CertifiedDeadline == CertifiedGuard + JGuard", source)
        self.assertIn("(~ReceiveReady /\\ ~NetworkReady)", source)
        self.assertIn("AtMostOneAcceptance", source)

    def test_D56_R07_implementation_refinement_is_complete(self):
        with (DATA / "implementation-refinement-matrix.csv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 9)
        self.assertEqual({row["formulaTerm"] for row in rows}, {"JSend", "B", "S", "JRecv", "JGuard", "JSend/JRecv/JGuard"})

    def test_D56_R08_research_contract_is_not_in_production_registry(self):
        registry = (HERE.parents[1] / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8")
        openapi = "\n".join(path.read_text(encoding="utf-8") for path in HERE.parents[1].glob("*openapi.yaml"))
        self.assertNotIn("TIMER_EXECUTION_CONTRACT", registry)
        self.assertNotIn("timer-execution-contract.schema.json", openapi)

    def test_D56_R09_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        bad = [item["path"] for item in manifest["files"] if hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest() != item["sha256"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
