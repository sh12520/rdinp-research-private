from __future__ import annotations

import copy
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from distributed_bundle_commit import DistributedDecisionLog
from profile_lifecycle import LifecycleError


class DistributedBundleCommitTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="rdinp-db-c2pc-", suffix=".sqlite", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.log = DistributedDecisionLog(self.path)
        self.now = datetime(2026, 9, 10, 8, 0, tzinfo=timezone.utc)
        self.decision_by = self.now + timedelta(milliseconds=500)
        self.terminal_guard = self.now + timedelta(milliseconds=800)
        self.tx = "tx-001"
        self.participants = ["resource-agent-cpu", "resource-agent-radio"]
        self.log.create_transaction(
            transaction_id=self.tx,
            bundle_digest="b" * 64,
            participants=self.participants,
            coordinator_epoch=3,
            decision_by=self.decision_by,
            terminal_guard=self.terminal_guard,
        )

    def tearDown(self):
        self.log.close()
        try:
            self.path.unlink()
        except OSError:
            pass

    def vote_all_prepared(self):
        for index, participant in enumerate(self.participants):
            self.log.record_vote(
                self.tx, participant_id=participant, vote="PREPARED",
                prepare_digest=f"{index + 1:064x}", now=self.now,
            )

    def test_all_prepared_produces_one_commit_certificate(self):
        self.vote_all_prepared()
        certificate = self.log.decide(self.tx, now=self.now + timedelta(milliseconds=100))
        self.assertEqual("COMMIT", certificate["decision"])
        self.assertEqual("ALL_PARTICIPANTS_PREPARED", certificate["reasonCode"])
        states = [self.log.apply_certificate(self.tx, p, certificate) for p in self.participants]
        self.assertEqual(["COMMITTED", "COMMITTED"], states)

    def test_participant_no_forces_abort(self):
        self.log.record_vote(self.tx, participant_id=self.participants[0], vote="NO", prepare_digest="1" * 64, now=self.now)
        certificate = self.log.decide(self.tx, now=self.now + timedelta(milliseconds=1))
        self.assertEqual("ABORT", certificate["decision"])
        self.assertEqual("PARTICIPANT_REJECTED", certificate["reasonCode"])

    def test_recovery_cannot_presume_abort_before_cutoff(self):
        with self.assertRaises(LifecycleError) as raised:
            self.log.recover(self.tx, now=self.decision_by - timedelta(milliseconds=1))
        self.assertEqual("DECISION_NOT_YET_AVAILABLE", raised.exception.code)

    def test_exact_cutoff_closes_votes_and_persists_abort(self):
        with self.assertRaises(LifecycleError) as raised:
            self.log.record_vote(
                self.tx, participant_id=self.participants[0], vote="PREPARED",
                prepare_digest="1" * 64, now=self.decision_by,
            )
        self.assertEqual("PREPARE_WINDOW_CLOSED", raised.exception.code)
        certificate = self.log.recover(self.tx, now=self.decision_by)
        self.assertEqual("ABORT", certificate["decision"])
        self.assertEqual("PRESUMED_ABORT_AFTER_CUTOFF", certificate["reasonCode"])

    def test_durable_commit_is_replayed_after_coordinator_crash(self):
        self.vote_all_prepared()
        first = self.log.decide(self.tx, now=self.now + timedelta(milliseconds=100))
        replay = self.log.recover(self.tx, now=self.decision_by + timedelta(milliseconds=50))
        self.assertEqual(first["decisionId"], replay["decisionId"])
        self.assertEqual("COMMIT", replay["decision"])

    def test_tampered_certificate_has_no_state_effect(self):
        self.vote_all_prepared()
        certificate = self.log.decide(self.tx, now=self.now + timedelta(milliseconds=100))
        tampered = copy.deepcopy(certificate)
        tampered["decision"] = "ABORT"
        with self.assertRaises(LifecycleError) as raised:
            self.log.apply_certificate(self.tx, self.participants[0], tampered)
        self.assertEqual("DECISION_CERTIFICATE_INVALID", raised.exception.code)
        states = [row["state"] for row in self.log.snapshot()["votes"]]
        self.assertEqual(["PREPARED", "PREPARED"], states)

    def test_prepared_participant_never_unilaterally_aborts_at_guard(self):
        self.log.record_vote(
            self.tx, participant_id=self.participants[0], vote="PREPARED",
            prepare_digest="1" * 64, now=self.now,
        )
        state = self.log.mark_terminal_guard(self.tx, self.participants[0], now=self.terminal_guard)
        self.assertEqual("RECOVERY_REQUIRED", state)

    def test_concurrent_coordinator_and_recovery_choose_one_durable_decision(self):
        self.vote_all_prepared()
        barrier = threading.Barrier(2)
        outputs = []
        errors = []

        def coordinator():
            local = DistributedDecisionLog(self.path)
            try:
                barrier.wait()
                outputs.append(local.decide(self.tx, now=self.decision_by - timedelta(milliseconds=1)))
            except Exception as exc:  # pragma: no cover - diagnostic capture
                errors.append(exc)
            finally:
                local.close()

        def recovery():
            local = DistributedDecisionLog(self.path)
            try:
                barrier.wait()
                outputs.append(local.recover(self.tx, now=self.decision_by))
            except Exception as exc:  # pragma: no cover - diagnostic capture
                errors.append(exc)
            finally:
                local.close()

        threads = [threading.Thread(target=coordinator), threading.Thread(target=recovery)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual([], errors)
        self.assertEqual(2, len(outputs))
        self.assertEqual(1, len({item["decisionId"] for item in outputs}))
        self.assertEqual(1, len({item["decision"] for item in outputs}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
