from __future__ import annotations

import csv,json,unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent
class AgentFaultStudyTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  with (HERE/"data"/"agent-fault-results.csv").open(encoding="utf-8",newline="") as f:cls.rows=list(csv.DictReader(f))
  cls.summary=json.loads((HERE/"analysis-output"/"study-summary.json").read_text(encoding="utf-8"))
 def group(self,name):return [r for r in self.rows if r["scenario"]==name]
 def test_D43_R01_complete_matrix(self):self.assertEqual(120,len(self.rows));self.assertEqual(10,len({r["scenario"] for r in self.rows}));self.assertEqual(4,len({r["transition"] for r in self.rows}));self.assertEqual(3,len({r["repeat"] for r in self.rows}))
 def test_D43_R02_all_registered_gates_pass(self):self.assertEqual(120,self.summary["passed"]);self.assertTrue(all(r["passed"]=="1" for r in self.rows))
 def test_D43_R03_resource_and_agreement_safety(self):self.assertTrue(all(r["resourceSafe"]==r["agreementSafe"]=="1" for r in self.rows));self.assertEqual({"COMMIT":96,"NONE":24},self.summary["decisions"])
 def test_D43_R04_crash_recovery_is_durable(self):self.assertTrue(all(r["responderRecovery"]=="1" for r in self.group("P04_RESPONDER_CRASH_AFTER_OFFER")+self.group("P05_RESPONDER_CRASH_AFTER_COMMIT")));self.assertTrue(all(r["initiatorRecovery"]=="1" for r in self.group("P06_INITIATOR_CRASH_AFTER_OFFER")))
 def test_D43_R05_duplicates_are_persistently_deduplicated(self):self.assertTrue(all(r["duplicateDeduplicated"]=="1" for r in self.group("P02_DUPLICATE_MESSAGES")))
 def test_D43_R06_reordered_commit_has_no_premature_decision(self):self.assertTrue(all(r["reorderRejected"]=="1" and r["initiatorDecision"]==r["responderDecision"]=="COMMIT" for r in self.group("P03_REORDERED_COMMIT")))
 def test_D43_R07_clock_boundary_and_plus_one_split(self):self.assertTrue(all(r["expectedDecision"]=="COMMIT" for r in self.group("P07_CLOCK_SKEW_BOUNDARY")));self.assertTrue(all(r["clockGuardObserved"]=="1" and r["expectedDecision"]=="NONE" for r in self.group("P08_CLOCK_SKEW_PLUS_ONE")))
 def test_D43_R08_unavailable_responder_fails_closed(self):self.assertTrue(all(r["unavailableObserved"]=="1" and r["initiatorDecision"]==r["responderDecision"]=="NONE" for r in self.group("P09_RESPONDER_UNAVAILABLE")))
 def test_D43_R09_profile_update_fences_old_commit(self):self.assertTrue(all(r["oldFenceRejected"]=="1" and r["initiatorDecision"]==r["responderDecision"]=="COMMIT" for r in self.group("P10_PROFILE_UPDATE_FENCES_OLD_COMMIT")))
 def test_D43_R10_wall_clock_is_diagnostic_only(self):self.assertEqual("diagnostic only; logical deadline guards drive deterministic claims",json.loads((HERE/"data"/"study-definition.json").read_text(encoding="utf-8"))["wallClockPolicy"]);self.assertTrue(all(float(r["wallElapsedMs"])>0 and r["terminatedByDeadline"]=="1" for r in self.rows))

if __name__=="__main__":unittest.main()
