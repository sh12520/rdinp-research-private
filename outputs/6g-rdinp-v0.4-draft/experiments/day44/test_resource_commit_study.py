from __future__ import annotations
import csv,json,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
class ResourceCommitTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  with (HERE/"data"/"resource-commit-results.csv").open(encoding="utf-8",newline="") as f:cls.rows=list(csv.DictReader(f))
  cls.summary=json.loads((HERE/"analysis-output"/"study-summary.json").read_text())
 def g(self,n):return [r for r in self.rows if r["scenario"]==n]
 def test_D44_R01_complete_matrix(self):self.assertEqual(120,len(self.rows));self.assertEqual(10,len({r["scenario"] for r in self.rows}));self.assertEqual(4,len({r["transition"] for r in self.rows}));self.assertEqual(3,len({r["repeat"] for r in self.rows}))
 def test_D44_R02_all_gates_pass(self):self.assertEqual(120,self.summary["passed"]);self.assertTrue(all(r["passed"]=="1" for r in self.rows))
 def test_D44_R03_atomic_decision_resource_correspondence(self):self.assertTrue(all(r["atomicDecisionResource"]=="1" for r in self.rows));self.assertEqual({"COMMIT":84,"ABORT":36},self.summary["decisions"])
 def test_D44_R04_no_capacity_or_binding_violation(self):self.assertTrue(all(r["resourceSafe"]==r["bindingSafe"]=="1" for r in self.rows))
 def test_D44_R05_predecision_crashes_abort(self):self.assertTrue(all(r["coordinatorDecision"]=="ABORT" and r["radioState"]==r["bufferState"]=="ABORTED" for r in self.g("P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE")+self.g("P04_COORDINATOR_CRASH_ALL_PREPARED")))
 def test_D44_R06_postdecision_crashes_replay_commit(self):self.assertTrue(all(r["coordinatorDecision"]=="COMMIT" and r["radioState"]==r["bufferState"]=="COMMITTED" for r in self.g("P05_COORDINATOR_CRASH_AFTER_DECISION_LOG")+self.g("P06_COORDINATOR_CRASH_MID_BROADCAST")))
 def test_D44_R07_resource_crashes_recover(self):self.assertTrue(all(r["resourceCrashObserved"]=="1" and r["recoveryUsed"]=="1" for r in self.g("P07_RESOURCE_CRASH_AFTER_PREPARE")+self.g("P08_RESOURCE_CRASH_AFTER_COMMIT")))
 def test_D44_R08_early_decision_is_rejected(self):self.assertTrue(all(r["earlyDecisionRejected"]=="1" and r["coordinatorDecision"]=="COMMIT" for r in self.g("P09_DECISION_BEFORE_PREPARE")))
 def test_D44_R09_tamper_rejected_then_original_replayed(self):self.assertTrue(all(r["tamperRejected"]=="1" and r["radioState"]==r["bufferState"]=="COMMITTED" for r in self.g("P10_TAMPERED_CERTIFICATE_REPLAY")))
 def test_D44_R10_wall_clock_is_diagnostic_only(self):self.assertEqual("diagnostic only",json.loads((HERE/"data"/"study-definition.json").read_text())["wallClockPolicy"]);self.assertTrue(all(float(r["wallElapsedMs"])>0 for r in self.rows))
if __name__=="__main__":unittest.main()
