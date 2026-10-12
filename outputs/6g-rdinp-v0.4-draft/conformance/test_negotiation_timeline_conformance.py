import json,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
class NegotiationTimelineConformanceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.traces=json.loads((ROOT/"experiments"/"day42"/"data"/"representative-scenarios.json").read_text(encoding="utf-8"))
 def test_composed_bounds_and_closed_deadline(self):
  ordinary=self.traces["BOUNDARY_LOSS_COMMIT"];updated=self.traces["FEASIBLE_PROFILE_UPDATE"];cycle=ordinary["timingContract"]["hIRMs"]+ordinary["timingContract"]["hRIMs"];self.assertEqual(2*cycle,ordinary["requiredBoundMs"]);self.assertEqual(ordinary["deadlineMs"],ordinary["terminalTimeMs"]);self.assertEqual(3*cycle,updated["requiredBoundMs"])
 def test_every_terminal_trace_exposes_three_true_invariants(self):
  for trace in self.traces.values():self.assertEqual({"resourceSafe":True,"agreementSafe":True,"terminatedByDeadline":True},trace["invariants"]);self.assertLessEqual(trace["resourceState"]["activeTentative"]+trace["resourceState"]["activeCommitted"],1)
 def test_breach_has_no_decision_and_causal_commit_is_frozen(self):
  breach=self.traces["COMMIT_LOSS_B_PLUS_ONE"];self.assertEqual("NONE",breach["decision"]);self.assertEqual("ASSUMPTION_BOUND_EXCEEDED",breach["resultCode"]);self.assertEqual(1,breach["resourceState"]["releasedDeadline"])
  race=self.traces["COMMIT_CAUSALLY_FIRST"];self.assertEqual("COMMIT",race["decision"]);self.assertEqual("TERMINAL_TRANSPORT_MODE_CONFLICT",race["resultCode"]);self.assertEqual(1,race["resourceState"]["activeCommitted"])
  update=self.traces["FEASIBLE_PROFILE_UPDATE"];self.assertIn({"atMs":update["timingContract"]["hIRMs"]*2+update["timingContract"]["hRIMs"],"type":"OLD_COMMIT_REJECTED","detail":"TRANSPORT_RESERVATION_FENCED"},update["events"])

if __name__=="__main__":unittest.main()
