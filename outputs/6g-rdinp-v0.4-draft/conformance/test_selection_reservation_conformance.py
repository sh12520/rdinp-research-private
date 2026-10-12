import json,sys,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"reference"))
from selection_reservation import SelectionReservationError,SelectionReservationLedger,selection_result_digest  # noqa: E402

def selected(version=1,mode="WHOLE_MESSAGE_ARQ",wire=829,latency=48):
 profile="transport-conformance";digest=selection_result_digest(profile_id=profile,profile_version=version,selected_mode=mode,nominal_wire_bytes=wire,corrected_latency_ms=latency,deadline_ms=100)
 return {"profileId":profile,"profileVersion":version,"selectionResultDigest":digest,"selectedMode":mode,"nominalWireBytes":wire,"correctedWorstLatencyMs":latency,"deadlineMs":100}
def resources(amount):return [{"resourceId":"agent.buffer","resourceVersion":1,"amount":amount,"unit":"bytes"},{"resourceId":"radio.tx","resourceVersion":1,"amount":amount,"unit":"bytes"}]

class SelectionReservationConformanceTests(unittest.TestCase):
 def setUp(self):
  self.ledger=SelectionReservationLedger();self.ledger.add_resource("radio.tx",1,"bytes",3000);self.ledger.add_resource("agent.buffer",1,"bytes",3000)
 def tearDown(self):self.ledger.close()
 def test_selection_digest_and_two_resources_are_bound(self):
  s=selected();r=self.ledger.reserve(negotiation_id="neg-c1",idempotency_key="reserve-c1",selection=s,items=resources(829));self.assertEqual(s["selectionResultDigest"],r["selectionResultDigest"]);self.assertEqual(829,self.ledger.snapshot()["resources"][0]["tentative"])
  with self.assertRaises(SelectionReservationError) as caught:self.ledger.reserve(negotiation_id="neg-c1",idempotency_key="reserve-c1",selection=s,items=resources(830))
  self.assertEqual("BUNDLE_ATOMICITY_CONFLICT",caught.exception.code)
 def test_new_profile_atomically_replaces_and_replays(self):
  old=selected();first=self.ledger.reserve(negotiation_id="neg-c2",idempotency_key="reserve-c2",selection=old,items=resources(829));new=selected(2,"BLOCK_FEC",1085,44);a=self.ledger.reselect(reservation_id=first["reservationId"],idempotency_key="reselect-c2",selection=new,items=resources(1085));b=self.ledger.reselect(reservation_id=first["reservationId"],idempotency_key="reselect-c2",selection=new,items=resources(1085));snap=self.ledger.snapshot();self.assertEqual(a,b);self.assertEqual(1,sum(r["state"]=="TENTATIVE" for r in snap["reservations"]));self.assertEqual(1085,snap["resources"][0]["tentative"])
 def test_commit_fence_and_terminal_mode_freeze(self):
  old=selected();r=self.ledger.reserve(negotiation_id="neg-c3",idempotency_key="reserve-c3",selection=old,items=resources(829))
  with self.assertRaises(SelectionReservationError) as fenced:self.ledger.commit(r["reservationId"],fencing_token="00000000-0000-0000-0000-000000000000",profile_version=1,selection_result_digest=old["selectionResultDigest"])
  self.assertEqual("TRANSPORT_RESERVATION_FENCED",fenced.exception.code);self.ledger.commit(r["reservationId"],fencing_token=r["fencingToken"],profile_version=1,selection_result_digest=old["selectionResultDigest"])
  with self.assertRaises(SelectionReservationError) as terminal:self.ledger.reselect(reservation_id=r["reservationId"],idempotency_key="reselect-c3",selection=selected(2,"BLOCK_FEC",1085,44),items=resources(1085))
  self.assertEqual("TERMINAL_TRANSPORT_MODE_CONFLICT",terminal.exception.code)

if __name__=="__main__":unittest.main()
