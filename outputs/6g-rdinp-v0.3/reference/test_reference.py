import copy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rdinp_reference import InitiatorSession, ProtocolError, ResponderStore, digest


BASE = datetime(2026, 8, 15, 2, 0, 0, tzinfo=timezone.utc)
DEADLINE = BASE + timedelta(seconds=1)


class ReferenceProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "rdinp.db"
        self.store = ResponderStore(self.db)
        self.store.add_resource("edge-pool-01", 10)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def new_session(self):
        return InitiatorSession.create("did:example:initiator-01", "did:example:resource-01")

    def make_offer(self, session=None, amount=10):
        session = session or self.new_session()
        propose = session.propose(now=BASE, deadline=DEADLINE, amount=amount, resource_id="edge-pool-01")
        receipt = self.store.handle_propose(propose, now=BASE + timedelta(milliseconds=50))
        return session, propose, receipt["responseMessage"]

    def test_success_commits_once(self):
        session, _, offer = self.make_offer()
        commit = session.commit(offer, now=BASE + timedelta(milliseconds=700))
        receipt = self.store.handle_commit(commit, now=BASE + timedelta(milliseconds=780))
        session.accept_terminal(receipt["responseMessage"])
        duplicate = self.store.handle_commit(commit, now=BASE + timedelta(milliseconds=790))
        snapshot = self.store.snapshot()
        self.assertEqual("CONFIRMED", session.state)
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(10, snapshot["resources"][0]["committed"])
        self.assertEqual(0, snapshot["resources"][0]["tentative"])
        self.assertEqual("COMMITTED", snapshot["reservations"][0]["status"])

    def test_duplicate_propose_does_not_reserve_twice(self):
        session = self.new_session()
        propose = session.propose(now=BASE, deadline=DEADLINE, amount=10, resource_id="edge-pool-01")
        first = self.store.handle_propose(propose, now=BASE + timedelta(milliseconds=50))
        second = self.store.handle_propose(propose, now=BASE + timedelta(milliseconds=60))
        snapshot = self.store.snapshot()
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["responseMessage"]["messageId"], second["responseMessage"]["messageId"])
        self.assertEqual(10, snapshot["resources"][0]["tentative"])
        self.assertEqual(1, len(snapshot["reservations"]))

    def test_abort_releases_tentative_resource(self):
        session, _, offer = self.make_offer()
        abort = session.abort(offer, now=BASE + timedelta(milliseconds=600))
        receipt = self.store.handle_abort(abort, now=BASE + timedelta(milliseconds=680))
        duplicate = self.store.handle_abort(abort, now=BASE + timedelta(milliseconds=690))
        session.accept_terminal(receipt["responseMessage"])
        snapshot = self.store.snapshot()
        self.assertEqual("ABORTED", session.state)
        self.assertEqual(0, snapshot["resources"][0]["tentative"])
        self.assertEqual(0, snapshot["resources"][0]["committed"])
        self.assertEqual("RELEASED", snapshot["reservations"][0]["status"])
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(receipt["responseMessage"]["messageId"], duplicate["responseMessage"]["messageId"])

    def test_competing_negotiation_is_rejected_without_oversell(self):
        _, _, _ = self.make_offer()
        second = self.new_session()
        propose = second.propose(now=BASE, deadline=DEADLINE, amount=10, resource_id="edge-pool-01")
        receipt = self.store.handle_propose(propose, now=BASE + timedelta(milliseconds=60))
        snapshot = self.store.snapshot()
        self.assertEqual("TERMINATE", receipt["responseMessage"]["messageType"])
        self.assertEqual("RESOURCE_INFEASIBLE", receipt["responseMessage"]["payload"]["decision"]["reasonCode"])
        self.assertEqual(10, snapshot["resources"][0]["tentative"])
        self.assertLessEqual(snapshot["resources"][0]["tentative"] + snapshot["resources"][0]["committed"], 10)

    def test_idempotency_key_payload_conflict_is_rejected(self):
        session = self.new_session()
        propose = session.propose(now=BASE, deadline=DEADLINE, amount=10, resource_id="edge-pool-01")
        self.store.handle_propose(propose, now=BASE + timedelta(milliseconds=50))
        conflicting = copy.deepcopy(propose)
        conflicting["payload"]["proposal"]["intent"]["hardConstraints"][0]["lowerBound"]["value"] = 9
        conflicting["payloadDigest"] = digest(conflicting["payload"])
        with self.assertRaisesRegex(ProtocolError, "VERSION_CONFLICT"):
            self.store.handle_propose(conflicting, now=BASE + timedelta(milliseconds=60))

    def test_initiator_rejects_commit_that_cannot_arrive_in_time(self):
        session, _, offer = self.make_offer()
        with self.assertRaisesRegex(ProtocolError, "COMMIT_WINDOW_CLOSED"):
            session.commit(offer, now=BASE + timedelta(milliseconds=900))
        self.assertFalse(session.commit_persisted)
        self.assertEqual("WAIT_RESPONSE", session.state)

    def test_responder_state_survives_restart(self):
        session, _, offer = self.make_offer()
        self.store.close()
        self.store = ResponderStore(self.db)
        commit = session.commit(offer, now=BASE + timedelta(milliseconds=700))
        receipt = self.store.handle_commit(commit, now=BASE + timedelta(milliseconds=780))
        self.assertEqual("COMMIT_ACK", receipt["responseMessage"]["messageType"])
        self.assertEqual("COMMITTED", self.store.snapshot()["reservations"][0]["status"])

    def test_abort_after_commit_is_forbidden_at_initiator(self):
        session, _, offer = self.make_offer()
        session.commit(offer, now=BASE + timedelta(milliseconds=700))
        with self.assertRaisesRegex(ProtocolError, "COMMIT_CONFLICT"):
            session.abort(offer, now=BASE + timedelta(milliseconds=710))


if __name__ == "__main__":
    unittest.main(verbosity=2)
