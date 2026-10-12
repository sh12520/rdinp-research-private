from __future__ import annotations

import csv,json,sys,unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent;sys.path.insert(0,str(ROOT/"reference"))
from selection_reservation import SelectionReservationLedger,selection_result_digest  # noqa: E402

class ReservationScenarioTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  with (HERE/"data"/"reservation-scenarios.csv").open(encoding="utf-8",newline="") as h:cls.rows=list(csv.DictReader(h))
  cls.summary=json.loads((HERE/"analysis-output"/"study-summary.json").read_text(encoding="utf-8"))
 def group(self,name):return [r for r in self.rows if r["scenario"]==name]
 def test_D41_R01_complete_domain(self):self.assertEqual(1902,len(self.rows));self.assertEqual(317,len({r["sourceProfileId"] for r in self.rows}));self.assertEqual(1902,len({r["caseId"] for r in self.rows}))
 def test_D41_R02_all_scenarios_pass(self):self.assertEqual(1902,self.summary["passed"]);self.assertTrue(all(r["passed"]=="True" for r in self.rows))
 def test_D41_R03_feasible_update_atomically_replaces(self):self.assertTrue(all(r["finalMode"]==r["newMode"] and r["activeTentative"]=="1" and r["released"]=="1" for r in self.group("FEASIBLE_RESELECT")))
 def test_D41_R04_infeasible_update_fails_closed(self):self.assertTrue(all(r["resultCode"]=="REJECTED_RESOURCE_INFEASIBLE" and r["finalMode"]=="NONE" and float(r["tentativeAllocated"])==0 for r in self.group("INFEASIBLE_RESELECT")))
 def test_D41_R05_duplicate_has_no_double_allocation(self):self.assertTrue(all(r["idempotentSameReceipt"]=="True" and r["reservationCount"]=="2" and float(r["tentativeAllocated"])==int(r["newWireBytes"]) for r in self.group("IDEMPOTENT_RESELECT")))
 def test_D41_R06_stale_update_preserves_old(self):self.assertTrue(all(r["resultCode"]=="PROFILE_VERSION_NON_MONOTONIC" and r["finalMode"]==r["oldMode"] and r["finalProfileVersion"]=="1" for r in self.group("STALE_PROFILE_VERSION")))
 def test_D41_R07_post_commit_mode_is_immutable(self):self.assertTrue(all(r["resultCode"]=="TERMINAL_TRANSPORT_MODE_CONFLICT" and r["activeCommitted"]=="1" and r["finalMode"]==r["oldMode"] for r in self.group("POST_COMMIT_SWITCH")))
 def test_D41_R08_fence_mismatch_preserves_tentative(self):self.assertTrue(all(r["resultCode"]=="TRANSPORT_RESERVATION_FENCED" and r["activeTentative"]=="1" and r["finalMode"]==r["oldMode"] for r in self.group("FENCED_COMMIT")))
 def test_D41_R09_at_most_one_active_reservation(self):self.assertTrue(all(int(r["activeTentative"])+int(r["activeCommitted"])<=1 for r in self.rows))
 def test_D41_R10_public_digest_is_reproducible(self):
  req=json.loads((HERE/"data"/"representative-reselection-request.json").read_text(encoding="utf-8"));actual=selection_result_digest(profile_id=req["profileId"],profile_version=req["profileVersion"],selected_mode=req["selectedMode"],nominal_wire_bytes=req["nominalWireBytes"],corrected_latency_ms=req["correctedWorstLatencyMs"],deadline_ms=req["deadlineMs"]);self.assertEqual(req["selectionResultDigest"],actual);self.assertEqual(req["nominalWireBytes"],req["resources"][0]["amount"]);self.assertEqual(req["resources"][0]["amount"],req["resources"][1]["amount"])

if __name__=="__main__":unittest.main()
