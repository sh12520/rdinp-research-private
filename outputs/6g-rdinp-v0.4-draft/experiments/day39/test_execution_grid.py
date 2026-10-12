from __future__ import annotations

import csv
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path


HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent
sys.path.insert(0,str(ROOT/"reference"))
from multi_mechanism_network import calculate_execution_bound,simulate_mechanism_execution  # noqa: E402


class ExecutionGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary=json.loads((HERE/"analysis-output"/"study-summary.json").read_text(encoding="utf-8"))
        with (HERE/"data"/"execution-grid.csv").open(encoding="utf-8",newline="") as h:cls.rows=list(csv.DictReader(h))

    def test_D39_R01_execution_domain_and_ids_are_complete(self):
        self.assertEqual(19008,len(self.rows));self.assertEqual(19008,len({r["executionId"] for r in self.rows}))

    def test_D39_R02_all_in_contract_runs_learn_by_corrected_bound(self):
        self.assertEqual(13824,self.summary["inContract"]["learnedByCorrectedBound"]);self.assertEqual(13824,self.summary["inContract"]["singleLearnWrite"])

    def test_D39_R03_e_plus_one_always_fails_closed(self):
        self.assertEqual(3456,self.summary["ePlusOne"]["failClosedByDeadline"]);self.assertEqual(3456,self.summary["ePlusOne"]["noDecisionInference"])

    def test_D39_R04_fec_decode_failure_has_no_learn(self):
        self.assertEqual(1728,self.summary["fecDecodeFailure"]["failClosed"])

    def test_D39_R05_positive_feedback_loss_exposes_day38_gap(self):
        gap=self.summary["feedbackGap"];self.assertEqual(2304,gap["positiveFeedbackExecutions"]);self.assertEqual(2304,gap["day38BaseBoundViolated"])

    def test_D39_R06_corrected_feedback_bound_is_exact_and_closed(self):
        self.assertEqual(3456,self.summary["feedbackGap"]["correctedEquality"])
        self.assertEqual(4,self.summary["feedbackGap"]["byControlLossBound"]["1"]["maxGapMs"]);self.assertEqual(8,self.summary["feedbackGap"]["byControlLossBound"]["2"]["maxGapMs"])

    def test_D39_R07_erasure_position_does_not_change_declared_bound(self):
        grouped=defaultdict(dict)
        for r in self.rows:
            if r["pattern"] in {"erasures_front","erasures_spread"}:grouped[(r["profileId"],r["mode"])][r["pattern"]]=r
        self.assertEqual(3456,len(grouped))
        self.assertTrue(all(v["erasures_front"]["terminalAtMs"]==v["erasures_spread"]["terminalAtMs"] for v in grouped.values()))

    def test_D39_R08_every_failure_preserves_no_decision_inference(self):
        failures=[r for r in self.rows if r["status"]!="LEARNED"]
        self.assertEqual(5184,len(failures));self.assertTrue(all(r["decisionSemantics"]=="NO_DECISION_INFERRED" and r["learnWrites"]=="0" for r in failures))

    def test_D39_R09_feedback_formula_is_additive(self):
        profile=json.loads((HERE/"data"/"representative-profile.json").read_text(encoding="utf-8"));bound=calculate_execution_bound(profile)
        self.assertEqual(bound["baseMechanismBoundMs"]+profile["controlAckLossBound"]*profile["controlRetryIntervalMs"],bound["correctedExecutionBoundMs"])

    def test_D39_R10_public_trace_is_reproducible(self):
        profile=json.loads((HERE/"data"/"representative-profile.json").read_text(encoding="utf-8"));expected=json.loads((HERE/"data"/"representative-trace.json").read_text(encoding="utf-8"))
        self.assertEqual(expected,simulate_mechanism_execution(profile,"feedback_loss_max"))


if __name__=="__main__":unittest.main()
