import copy
import tempfile
import unittest
from pathlib import Path

from ledger import Ledger, REQUESTED, ZERO, encode
from timing import contract, counterexamples
from udp_runtime import envelope


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "state.sqlite"
        self.clock = [10000000000]
        self.cfg = contract(0)
        self.intent = envelope("unit", "INTENT", {
            "requested": REQUESTED, "startNs": self.clock[0],
            "leaseUntilNs": self.clock[0] + self.cfg["resourceLeaseMs"] * 1000000,
            "deadlineNs": self.clock[0] + self.cfg["terminalDeadlineMs"] * 1000000})
        self.ledger = Ledger(self.path, "unit", "AFTER_RESERVE", 0, lambda: self.clock[0])

    def tearDown(self):
        self.ledger.close()
        self.temp.cleanup()

    def commit_for(self, offer):
        return envelope("unit", "COMMIT", {k: offer[k] for k in
                        ("reservationId", "epoch", "fencingToken", "decisionDigest")})

    def test_replay_survives_database_reopen(self):
        first = self.ledger.handle(self.intent)
        self.ledger.close()
        self.ledger = Ledger(self.path, "unit", "AFTER_RESERVE", 0, lambda: self.clock[0])
        self.assertEqual(encode(first), encode(self.ledger.handle(self.intent)))
        self.assertEqual(1, self.ledger.snapshot()["intentEffects"])

    def test_changed_intent_is_rejected_without_side_effect(self):
        self.ledger.handle(self.intent)
        before = self.ledger.snapshot()
        changed = copy.deepcopy(self.intent)
        changed["body"]["requested"]["cpuMilli"] += 1
        with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
            self.ledger.handle(changed)
        self.assertEqual(before, self.ledger.snapshot())

    def test_cached_replay_causes_no_database_write(self):
        first = self.ledger.handle(self.intent)
        before = self.ledger.db.total_changes
        self.assertEqual(first, self.ledger.handle(self.intent))
        self.assertEqual(before, self.ledger.db.total_changes)
        commit = self.commit_for(first)
        receipt = self.ledger.handle(commit)
        before = self.ledger.db.total_changes
        self.assertEqual(receipt, self.ledger.handle(commit))
        self.assertEqual(before, self.ledger.db.total_changes)

    def test_wrong_commit_digest_does_not_commit(self):
        offer = self.ledger.handle(self.intent)
        commit = self.commit_for(offer)
        commit["body"]["decisionDigest"] = "bad"
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.ledger.handle(commit)
        self.assertEqual(ZERO, self.ledger.snapshot()["committed"])

    def test_commit_receipt_persists_and_has_one_effect(self):
        commit = self.commit_for(self.ledger.handle(self.intent))
        first = self.ledger.handle(commit)
        self.ledger.close()
        self.clock[0] = self.intent["body"]["deadlineNs"] + 1
        self.ledger = Ledger(self.path, "unit", "AFTER_RESERVE", 0, lambda: self.clock[0])
        self.assertEqual(encode(first), encode(self.ledger.handle(commit)))
        state = self.ledger.snapshot()
        self.assertEqual(1, state["commitEffects"])
        self.assertEqual(REQUESTED, state["committed"])
        self.assertEqual(ZERO, state["tentative"])

    def test_expiration_is_once_and_fences_late_commit(self):
        offer = self.ledger.handle(self.intent)
        self.clock[0] = self.intent["body"]["leaseUntilNs"]
        for _ in range(3):
            self.ledger.expire()
        with self.assertRaisesRegex(ValueError, "no live reservation"):
            self.ledger.handle(self.commit_for(offer))
        state = self.ledger.snapshot()
        self.assertEqual(1, state["releaseEffects"])
        self.assertEqual(ZERO, state["tentative"])
        self.assertEqual(ZERO, state["committed"])

    def test_expired_offer_cannot_be_resurrected(self):
        self.ledger.handle(self.intent)
        self.clock[0] = self.intent["body"]["leaseUntilNs"]
        self.ledger.expire()
        with self.assertRaisesRegex(ValueError, "RESERVATION_EXPIRED"):
            self.ledger.handle(self.intent)
        self.assertEqual("EXPIRED", self.ledger.snapshot()["state"])

    def test_epoch_change_protects_existing_reservation(self):
        offer = self.ledger.handle(self.intent)
        state = self.ledger.snapshot()
        self.assertLess(state["admissionCapacity"]["cpuMilli"], REQUESTED["cpuMilli"])
        self.assertGreaterEqual(state["protectedCapacity"]["cpuMilli"], REQUESTED["cpuMilli"])
        self.assertEqual("RESOURCE_COMMITTED", self.ledger.handle(self.commit_for(offer))["status"])

    def test_before_reserve_rejects_infeasible_vector(self):
        with tempfile.TemporaryDirectory() as path:
            ledger = Ledger(Path(path) / "state.sqlite", "unit", "BEFORE_RESERVE", 0, lambda: self.clock[0])
            try:
                first = ledger.handle(self.intent)
                self.assertEqual("RESOURCE_REJECTED", first["status"])
                self.assertEqual(first, ledger.handle(self.intent))
                self.assertEqual(ZERO, ledger.snapshot()["tentative"])
            finally:
                ledger.close()

    def test_bad_deadline_cannot_extend_lease(self):
        altered = copy.deepcopy(self.intent)
        altered["body"]["leaseUntilNs"] += 1000000000
        with self.assertRaisesRegex(ValueError, "timing contract mismatch"):
            self.ledger.handle(altered)
        self.assertEqual(0, self.ledger.snapshot()["intentEffects"])

    def test_old_timing_has_counterexamples(self):
        for row in counterexamples():
            self.assertGreater(row["commitResponseMs"], row["oldDeadlineMs"])
            self.assertLessEqual(row["commitReplayResponseMs"], row["candidateDeadlineMs"])

    def test_composed_budget_has_release_and_dispatch_margin(self):
        for b in (0, 1, 2):
            c = contract(b)
            self.assertEqual(c["firstResponseGuardMs"] + 3 * c["cleanExchangeBudgetMs"] + c["guardJitterMs"], c["terminalDeadlineMs"])
            self.assertLess(c["resourceReleaseDeadlineMs"], c["terminalDeadlineMs"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
