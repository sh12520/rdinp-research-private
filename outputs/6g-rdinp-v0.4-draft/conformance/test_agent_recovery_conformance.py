import json,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
class AgentRecoveryConformanceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.e=json.loads((ROOT/"experiments"/"day43"/"data"/"representative-scenarios.json").read_text(encoding="utf-8"))
 def test_commit_survives_response_loss_and_process_restart(self):
  x=self.e["P05_RESPONDER_CRASH_AFTER_COMMIT"];self.assertEqual("COMMITTED",x["responder"]["negotiation"]["state"]);self.assertEqual("COMMIT",x["responder"]["negotiation"]["decision"]);self.assertEqual("CONFIRMED",x["initiator"]["negotiation"]["state"]);self.assertEqual(1,x["row"]["responderRecovery"])
 def test_duplicate_and_reordered_messages_have_no_extra_event(self):
  duplicate=self.e["P02_DUPLICATE_MESSAGES"];self.assertEqual(4,len(duplicate["initiator"]["events"]));self.assertEqual(2,len(duplicate["responder"]["events"]));self.assertEqual(1,duplicate["row"]["duplicateDeduplicated"])
  reordered=self.e["P03_REORDERED_COMMIT"];self.assertEqual(1,reordered["row"]["reorderRejected"]);self.assertEqual("COMMIT",reordered["responder"]["negotiation"]["decision"])
 def test_clock_and_fencing_fail_closed(self):
  clock=self.e["P08_CLOCK_SKEW_PLUS_ONE"];self.assertEqual(1,clock["row"]["clockGuardObserved"]);self.assertEqual("NONE",clock["row"]["initiatorDecision"]);self.assertEqual("NONE",clock["row"]["responderDecision"])
  fence=self.e["P10_PROFILE_UPDATE_FENCES_OLD_COMMIT"];self.assertEqual(1,fence["row"]["oldFenceRejected"]);self.assertEqual(2,fence["responder"]["negotiation"]["profile_version"])

if __name__=="__main__":unittest.main()
