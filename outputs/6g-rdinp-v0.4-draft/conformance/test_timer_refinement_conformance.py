import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day56"
DATA = DAY / "data"


class TimerRefinementConformanceTests(unittest.TestCase):
    def test_D56_C01_positive_models_exhaust_and_negative_models_fail_targeted(self):
        rows = json.loads((DATA / "model-check-results.json").read_text(encoding="utf-8"))
        positive = [row for row in rows if row["classification"] == "POSITIVE_MODEL"]
        negative = [row for row in rows if row["classification"] == "NEGATIVE_CONTROL"]
        self.assertEqual((len(positive), len(negative)), (4, 3))
        self.assertTrue(all(row["passed"] for row in rows))
        self.assertEqual([row["actualInvariant"] for row in negative], ["NoPrematureBreachReject", "AtMostOneAcceptance", "ClosedBoundaryAccepted"])

    def test_D56_C02_refined_formula_has_closed_equality_and_minus_one_rejection(self):
        vectors = json.loads((DATA / "refinement-boundary-vectors.json").read_text(encoding="utf-8"))
        summary = json.loads((DAY / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["formula"], "B*R + JSend + S + JRecv + JGuard")
        self.assertEqual(len(vectors), 432)
        self.assertTrue(all(item["passed"] for item in vectors))
        self.assertEqual(summary["formalGate"], "PASS_FINITE_MODEL")
        self.assertEqual(summary["operationalDeterminismGate"], "BLOCKED_WCET_AND_KERNEL_NETWORK_EVIDENCE")

    def test_D56_C03_signed_research_contract_is_versioned_and_isolated(self):
        candidate = json.loads((DATA / "candidate-execution-contract.json").read_text(encoding="utf-8"))
        registry = (ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8")
        openapi = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*openapi.yaml"))
        self.assertEqual(candidate["version"], "0.5-research")
        self.assertEqual(candidate["signature"]["scope"], "TIMER_EXECUTION_CONTRACT")
        self.assertNotIn("TIMER_EXECUTION_CONTRACT", registry)
        self.assertNotIn("timer-execution-contract.schema.json", openapi)


if __name__ == "__main__":
    unittest.main()
