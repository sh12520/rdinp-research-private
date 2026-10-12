import json,sys,unittest
from pathlib import Path


ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"reference"))
from feedback_aware_selector import compare_legacy_and_corrected,select_feedback_aware_transport  # noqa: E402
from transport_mechanisms import select_transport_mechanism  # noqa: E402


class FeedbackAwareSelectionConformanceTests(unittest.TestCase):
 def setUp(self):self.request=json.loads((ROOT/"experiments"/"day40"/"data"/"representative-request.json").read_text(encoding="utf-8"))
 def test_zero_feedback_matches_legacy(self):
  request={**self.request,"controlAckLossBound":0};self.assertEqual(select_transport_mechanism(request)["selectedMode"],select_feedback_aware_transport(request)["selectedMode"])
 def test_feedback_can_force_positive_cost_mode_switch(self):
  comparison=compare_legacy_and_corrected(self.request);self.assertEqual("MODE_SWITCH",comparison["classification"]);self.assertGreater(comparison["nominalWireDeltaBytes"],0)
 def test_no_corrected_feasible_mode_fails_closed(self):
  result=select_feedback_aware_transport({**self.request,"deadlineMs":1});self.assertEqual("REJECTED",result["status"]);self.assertIsNone(result["selectedMode"]);self.assertEqual("NO_TRANSPORT_MECHANISM_FEASIBLE",result["errorCode"])
