from __future__ import annotations

import csv,json,sys,unittest
from pathlib import Path


HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent;sys.path.insert(0,str(ROOT/"reference"))
from feedback_aware_selector import compare_legacy_and_corrected,select_feedback_aware_transport  # noqa: E402


class CorrectedSelectionGridTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.summary=json.loads((HERE/"analysis-output"/"study-summary.json").read_text(encoding="utf-8"))
  with (HERE/"data"/"legacy-corrected-audit.csv").open(encoding="utf-8",newline="") as h:cls.audit=list(csv.DictReader(h))
  with (HERE/"data"/"corrected-candidate-grid.csv").open(encoding="utf-8",newline="") as h:cls.candidates=list(csv.DictReader(h))

 def test_D40_R01_complete_paired_domain(self):self.assertEqual(7776,len(self.audit));self.assertEqual(31104,len(self.candidates));self.assertEqual(7776,len({r["profileId"] for r in self.audit}))
 def test_D40_R02_classification_counts_are_exact(self):self.assertEqual({"SAME_SAFE":7309,"MODE_SWITCH":317,"HARD_MISADMISSION":102,"OLD_REJECTED":48},self.summary["classificationCounts"])
 def test_D40_R03_unsafe_old_admission_partition(self):self.assertEqual(419,self.summary["unsafeOldAdmissions"]["count"]);self.assertEqual(419,self.summary["modeSwitches"]["count"]+self.summary["hardMisadmissions"]["count"])
 def test_D40_R04_zero_feedback_is_identical_to_legacy(self):self.assertEqual(self.summary["guards"]["zeroFeedbackProfiles"],self.summary["guards"]["zeroFeedbackMatchesLegacy"])
 def test_D40_R05_correction_never_reopens_old_rejection(self):self.assertEqual(self.summary["guards"]["oldRejected"],self.summary["guards"]["oldRejectedNeverBecomesSelected"])
 def test_D40_R06_corrected_selection_counts(self):self.assertEqual(7626,self.summary["correctedSelection"]["selected"]);self.assertEqual(150,self.summary["correctedSelection"]["rejected"])
 def test_D40_R07_every_selected_candidate_is_feasible_and_pareto(self):
  selected=[r for r in self.candidates if r["selected"]=="True"];self.assertEqual(7626,len(selected));self.assertTrue(all(r["deadlineFeasible"]=="True" and r["paretoOptimal"]=="True" for r in selected))
 def test_D40_R08_every_mode_switch_has_positive_wire_cost(self):self.assertEqual(317,self.summary["modeSwitches"]["nominalWireDeltaBytes"]["positive"]);self.assertEqual(0,self.summary["modeSwitches"]["nominalWireDeltaBytes"]["zero"])
 def test_D40_R09_feedback_term_is_added_to_every_mode(self):
  request=json.loads((HERE/"data"/"representative-request.json").read_text(encoding="utf-8"));result=select_feedback_aware_transport(request);expected=request["controlAckLossBound"]*request["controlRetryIntervalMs"]
  self.assertTrue(all(a["correctedWorstLatencyMs"]==a["baseWorstLatencyMs"]+expected for a in result["alternatives"]))
 def test_D40_R10_public_mode_switch_is_reproducible(self):
  request=json.loads((HERE/"data"/"representative-request.json").read_text(encoding="utf-8"));expected=json.loads((HERE/"data"/"representative-result.json").read_text(encoding="utf-8"));comparison=compare_legacy_and_corrected(request)
  self.assertEqual(expected,comparison["correctedResult"]);self.assertEqual("MODE_SWITCH",comparison["classification"])


if __name__=="__main__":unittest.main()
