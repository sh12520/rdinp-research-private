from __future__ import annotations

import csv,json,unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent
class TimelineGridTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  with (HERE/"data"/"timeline-results.csv").open(encoding="utf-8",newline="") as h:cls.rows=list(csv.DictReader(h))
  cls.summary=json.loads((HERE/"analysis-output"/"study-summary.json").read_text(encoding="utf-8"))
 def group(self,name):return [r for r in self.rows if r["scenario"]==name]
 def test_D42_R01_complete_cross_product(self):self.assertEqual(30432,len(self.rows));self.assertEqual(317,len({r["sourceProfileId"] for r in self.rows}));self.assertEqual(12,len({r["timingContractId"] for r in self.rows}));self.assertEqual(30432,len({r["caseId"] for r in self.rows}))
 def test_D42_R02_all_registered_verdicts_pass(self):self.assertEqual(30432,self.summary["passed"]);self.assertTrue(all(r["passed"]=="True" for r in self.rows))
 def test_D42_R03_resource_safety_is_universal(self):self.assertTrue(all(r["resourceSafe"]=="True" and int(r["activeTentative"])+int(r["activeCommitted"])<=1 for r in self.rows))
 def test_D42_R04_agreement_is_universal(self):self.assertTrue(all(r["agreementSafe"]=="True" for r in self.rows));self.assertEqual({"COMMIT":19020,"NONE":11412},self.summary["decisionCounts"])
 def test_D42_R05_termination_is_by_deadline(self):self.assertTrue(all(r["terminatedByDeadline"]=="True" and int(r["terminalTimeMs"])<=int(r["deadlineMs"]) for r in self.rows))
 def test_D42_R06_boundary_loss_completes_on_closed_deadline(self):self.assertTrue(all(r["terminalStatus"]=="CONFIRMED" and r["deadlineSlackMs"]=="0" for r in self.group("BOUNDARY_LOSS_COMMIT")))
 def test_D42_R07_reselection_adds_exactly_one_round_trip(self):self.assertTrue(all(int(r["requiredBoundMs"])==3*int(r["cycleMs"]) for r in self.group("FEASIBLE_PROFILE_UPDATE")))
 def test_D42_R08_infeasible_update_releases_and_has_no_decision(self):self.assertTrue(all(r["terminalStatus"]=="REJECTED_RESOURCE_INFEASIBLE" and r["decision"]=="NONE" and r["releasedProfileUpdate"]=="1" and r["activeCommitted"]=="0" for r in self.group("INFEASIBLE_PROFILE_UPDATE")))
 def test_D42_R09_B_plus_one_expires_without_decision(self):self.assertTrue(all(r["resultCode"]=="ASSUMPTION_BOUND_EXCEEDED" and r["decision"]=="NONE" and r["releasedDeadline"]=="1" and r["deadlineSlackMs"]=="0" for r in self.group("COMMIT_LOSS_B_PLUS_ONE")))
 def test_D42_R10_H_minus_one_rejects_before_send(self):self.assertTrue(all(int(r["deadlineMs"])==int(r["requiredBoundMs"])-1 and r["terminalStatus"]=="REJECTED_TIME_BUDGET" and r["activeTentative"]=="0" for r in self.group("DEADLINE_SHORT_BY_ONE")))

if __name__=="__main__":unittest.main()
