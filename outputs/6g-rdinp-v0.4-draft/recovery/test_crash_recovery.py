from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
V04_REFERENCE = HERE.parent / "reference"
V03_REFERENCE = HERE.parents[1] / "6g-rdinp-v0.3" / "reference"
sys.path.insert(0, str(V04_REFERENCE))
sys.path.insert(0, str(V03_REFERENCE))

from profile_lifecycle import (  # noqa: E402
    LifecycleError,
    ProfileRegistry,
    digest as profile_digest,
    make_revoke,
    make_update,
)
from rdinp_reference import (  # noqa: E402
    InitiatorSession,
    ProtocolError,
    ResponderStore,
    digest as message_digest,
)


PROFILE_NOW = datetime(2026, 9, 9, 9, 0, 0, tzinfo=timezone.utc)
PROFILE_ID = "urn:rdinp:profile:recovery-01"
RDINP_BASE = datetime(2026, 8, 15, 2, 0, 0, tzinfo=timezone.utc)
RDINP_DEADLINE = RDINP_BASE + timedelta(seconds=1)


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


class CrashRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-crash-")
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def run_crash(self, *, kind: str, db: Path, message: dict, now: datetime, failpoint: str) -> subprocess.CompletedProcess:
        message_path = self.root / f"{failpoint}.json"
        message_path.write_text(json.dumps(message, sort_keys=True), encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                str(HERE / "crash_worker.py"),
                "--kind", kind,
                "--db", str(db),
                "--message", str(message_path),
                "--now", iso(now),
                "--failpoint", failpoint,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(97, result.returncode, result.stdout + result.stderr)
        self.assertIn(f"CRASH_AT={failpoint}", result.stdout)
        return result

    def new_update(self) -> dict:
        return make_update(
            profile_id=PROFILE_ID,
            version=1,
            sequence=1,
            previous_digest=None,
            selected_loss_bound=2,
            now=PROFILE_NOW,
            valid_until=PROFILE_NOW + timedelta(minutes=10),
        )

    def empty_profile_db(self) -> Path:
        db = self.root / "profile.sqlite"
        registry = ProfileRegistry(db)
        registry.close()
        return db

    def assert_empty_profile_control_state(self, db: Path) -> None:
        registry = ProfileRegistry(db)
        snapshot = registry.snapshot()
        cache_count = registry.connection.execute("SELECT COUNT(*) FROM control_cache").fetchone()[0]
        registry.close()
        self.assertEqual([], snapshot["heads"])
        self.assertEqual([], snapshot["profiles"])
        self.assertEqual([], snapshot["audit"])
        self.assertEqual(0, cache_count)

    def test_update_crash_after_validation_rolls_back(self):
        db = self.empty_profile_db()
        self.run_crash(kind="profile-update", db=db, message=self.new_update(), now=PROFILE_NOW, failpoint="profile_update_after_validation")
        self.assert_empty_profile_control_state(db)

    def test_update_crash_after_state_write_rolls_back(self):
        db = self.empty_profile_db()
        self.run_crash(kind="profile-update", db=db, message=self.new_update(), now=PROFILE_NOW, failpoint="profile_update_after_state_write")
        self.assert_empty_profile_control_state(db)

    def test_update_crash_after_ack_cache_before_commit_rolls_back(self):
        db = self.empty_profile_db()
        self.run_crash(kind="profile-update", db=db, message=self.new_update(), now=PROFILE_NOW, failpoint="profile_update_before_commit")
        self.assert_empty_profile_control_state(db)

    def test_update_crash_after_commit_replays_same_ack_once(self):
        db = self.empty_profile_db()
        message = self.new_update()
        self.run_crash(kind="profile-update", db=db, message=message, now=PROFILE_NOW, failpoint="profile_update_after_commit")
        registry = ProfileRegistry(db)
        before = registry.snapshot()
        first_replay = registry.handle_update(message, now=PROFILE_NOW)
        second_replay = registry.handle_update(message, now=PROFILE_NOW)
        after = registry.snapshot()
        self.assertEqual(1, len(before["profiles"]))
        self.assertEqual("ACTIVE", before["profiles"][0]["status"])
        self.assertTrue(first_replay["payload"]["duplicate"])
        self.assertEqual(first_replay["messageId"], second_replay["messageId"])
        self.assertEqual(len(before["audit"]), len(after["audit"]))
        self.assertEqual(1, len(after["audit"]))
        registry.close()

    def test_unauthenticated_replay_after_lost_ack_cannot_read_cache(self):
        db = self.empty_profile_db()
        message = self.new_update()
        self.run_crash(kind="profile-update", db=db, message=message, now=PROFILE_NOW, failpoint="profile_update_after_commit")
        registry = ProfileRegistry(db)
        with self.assertRaisesRegex(LifecycleError, "AUTHENTICATION_FAILED"):
            registry.handle_update(message, now=PROFILE_NOW, authenticated=False)
        self.assertEqual(1, len(registry.snapshot()["audit"]))
        registry.close()

    def prepared_revoke(self) -> tuple[Path, dict]:
        db = self.root / "revoke.sqlite"
        registry = ProfileRegistry(db)
        update = self.new_update()
        registry.handle_update(update, now=PROFILE_NOW)
        registry.admit("n-committed", PROFILE_ID, deadline=PROFILE_NOW + timedelta(minutes=1), amount=10, now=PROFILE_NOW)
        registry.commit("n-committed")
        registry.admit("n-reserved", PROFILE_ID, deadline=PROFILE_NOW + timedelta(minutes=1), amount=20, now=PROFILE_NOW)
        revoke = make_revoke(
            profile_id=PROFILE_ID,
            version=1,
            sequence=2,
            profile_digest=update["payload"]["profileDigest"],
            scope="EMERGENCY_ALL",
            now=PROFILE_NOW,
        )
        registry.close()
        return db, revoke

    def test_revoke_crash_after_state_write_rolls_back_all_side_effects(self):
        db, revoke = self.prepared_revoke()
        self.run_crash(kind="profile-revoke", db=db, message=revoke, now=PROFILE_NOW, failpoint="profile_revoke_after_state_write")
        registry = ProfileRegistry(db)
        snapshot = registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in snapshot["negotiations"]}
        self.assertEqual(1, snapshot["heads"][0]["admission_open"])
        self.assertEqual("ACTIVE", snapshot["profiles"][0]["status"])
        self.assertEqual({"n-committed": "CONFIRMED", "n-reserved": "RESERVED"}, states)
        self.assertEqual(20.0, snapshot["ledger"]["tentative"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])
        registry.close()

    def test_revoke_crash_after_commit_replay_preserves_pending_once(self):
        db, revoke = self.prepared_revoke()
        self.run_crash(kind="profile-revoke", db=db, message=revoke, now=PROFILE_NOW, failpoint="profile_revoke_after_commit")
        registry = ProfileRegistry(db)
        before = registry.snapshot()
        replay = registry.handle_revoke(revoke, now=PROFILE_NOW)
        after = registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in after["negotiations"]}
        self.assertTrue(replay["payload"]["duplicate"])
        self.assertEqual(20.0, after["ledger"]["tentative"])
        self.assertEqual(10.0, after["ledger"]["committed"])
        self.assertEqual({"n-committed": "RECOVERY_REQUIRED", "n-reserved": "REVOKE_PENDING"}, states)
        self.assertEqual(len(before["audit"]), len(after["audit"]))
        first_expiry = registry.expire_pending(now=PROFILE_NOW + timedelta(minutes=2))
        second_expiry = registry.expire_pending(now=PROFILE_NOW + timedelta(minutes=3))
        self.assertEqual({"expiredNegotiations": 1, "releasedTentative": 20.0}, first_expiry)
        self.assertEqual({"expiredNegotiations": 0, "releasedTentative": 0}, second_expiry)
        registry.close()

    def prepared_pending_expiry(self) -> tuple[Path, dict]:
        db = self.root / "expiry.sqlite"
        registry = ProfileRegistry(db)
        update = self.new_update()
        registry.handle_update(update, now=PROFILE_NOW)
        registry.admit(
            "n-pending", PROFILE_ID,
            deadline=PROFILE_NOW + timedelta(minutes=1),
            reservation_until=PROFILE_NOW + timedelta(seconds=30),
            commit_by=PROFILE_NOW + timedelta(seconds=20),
            amount=20, now=PROFILE_NOW,
        )
        revoke = make_revoke(
            profile_id=PROFILE_ID, version=1, sequence=2,
            profile_digest=update["payload"]["profileDigest"],
            scope="ALL_NON_COMMITTED", now=PROFILE_NOW,
        )
        registry.handle_revoke(revoke, now=PROFILE_NOW + timedelta(seconds=10))
        registry.close()
        return db, revoke

    def assert_pending_not_released(self, db: Path) -> None:
        registry = ProfileRegistry(db)
        snapshot = registry.snapshot()
        self.assertEqual("REVOKE_PENDING", snapshot["negotiations"][0]["state"])
        self.assertEqual(20.0, snapshot["ledger"]["tentative"])
        registry.close()

    def test_expiry_crash_after_state_write_rolls_back_release(self):
        db, placeholder = self.prepared_pending_expiry()
        self.run_crash(
            kind="profile-expire", db=db, message=placeholder,
            now=PROFILE_NOW + timedelta(seconds=31),
            failpoint="profile_expire_after_state_write",
        )
        self.assert_pending_not_released(db)

    def test_expiry_crash_after_audit_before_commit_rolls_back_release(self):
        db, placeholder = self.prepared_pending_expiry()
        self.run_crash(
            kind="profile-expire", db=db, message=placeholder,
            now=PROFILE_NOW + timedelta(seconds=31),
            failpoint="profile_expire_before_commit",
        )
        self.assert_pending_not_released(db)

    def test_expiry_crash_after_commit_keeps_single_release(self):
        db, placeholder = self.prepared_pending_expiry()
        self.run_crash(
            kind="profile-expire", db=db, message=placeholder,
            now=PROFILE_NOW + timedelta(seconds=31),
            failpoint="profile_expire_after_commit",
        )
        registry = ProfileRegistry(db)
        snapshot = registry.snapshot()
        self.assertEqual("REJECTED", snapshot["negotiations"][0]["state"])
        self.assertEqual(0.0, snapshot["ledger"]["tentative"])
        repeated = registry.expire_pending(now=PROFILE_NOW + timedelta(seconds=40))
        self.assertEqual({"expiredNegotiations": 0, "releasedTentative": 0}, repeated)
        expiry_audits = [row for row in registry.snapshot()["audit"] if row["event_type"] == "REVOKE_PENDING_EXPIRED"]
        self.assertEqual(1, len(expiry_audits))
        registry.close()

    def prepared_rdinp_commit(self) -> tuple[Path, dict]:
        db = self.root / "rdinp.sqlite"
        store = ResponderStore(db)
        store.add_resource("edge-pool-01", 10)
        session = InitiatorSession.create("did:example:initiator-01", "did:example:resource-01")
        propose = session.propose(now=RDINP_BASE, deadline=RDINP_DEADLINE, amount=10, resource_id="edge-pool-01")
        offer = store.handle_propose(propose, now=RDINP_BASE + timedelta(milliseconds=50))["responseMessage"]
        commit = session.commit(offer, now=RDINP_BASE + timedelta(milliseconds=700))
        store.close()
        return db, commit

    def assert_rdinp_commit_rolled_back(self, db: Path) -> None:
        store = ResponderStore(db)
        snapshot = store.snapshot()
        self.assertEqual(10.0, snapshot["resources"][0]["tentative"])
        self.assertEqual(0.0, snapshot["resources"][0]["committed"])
        self.assertEqual("TENTATIVE", snapshot["reservations"][0]["status"])
        self.assertEqual("RESERVED", snapshot["negotiations"][0]["r_state"])
        store.close()

    def test_rdinp_commit_crash_after_ledger_write_rolls_back(self):
        db, commit = self.prepared_rdinp_commit()
        self.run_crash(kind="rdinp-commit", db=db, message=commit, now=RDINP_BASE + timedelta(milliseconds=780), failpoint="rdinp_commit_after_ledger_write")
        self.assert_rdinp_commit_rolled_back(db)

    def test_rdinp_commit_crash_after_ack_cache_before_commit_rolls_back(self):
        db, commit = self.prepared_rdinp_commit()
        self.run_crash(kind="rdinp-commit", db=db, message=commit, now=RDINP_BASE + timedelta(milliseconds=780), failpoint="rdinp_commit_before_commit")
        self.assert_rdinp_commit_rolled_back(db)

    def test_rdinp_commit_crash_after_commit_replays_identical_certificate(self):
        db, commit = self.prepared_rdinp_commit()
        self.run_crash(kind="rdinp-commit", db=db, message=commit, now=RDINP_BASE + timedelta(milliseconds=780), failpoint="rdinp_commit_after_commit")
        store = ResponderStore(db)
        before = store.snapshot()
        first = store.handle_commit(commit, now=RDINP_BASE + timedelta(milliseconds=790))
        second = store.handle_commit(commit, now=RDINP_BASE + timedelta(milliseconds=795))
        after = store.snapshot()
        self.assertTrue(first["duplicate"])
        self.assertEqual(first["responseMessage"]["messageId"], second["responseMessage"]["messageId"])
        self.assertEqual(first["responseMessage"]["payload"]["certificate"]["certificateId"], second["responseMessage"]["payload"]["certificate"]["certificateId"])
        self.assertEqual(0.0, after["resources"][0]["tentative"])
        self.assertEqual(10.0, after["resources"][0]["committed"])
        self.assertEqual("COMMITTED", after["reservations"][0]["status"])
        self.assertEqual(before, after)
        store.close()

    def test_conflicting_commit_after_recovery_cannot_replace_decision(self):
        db, commit = self.prepared_rdinp_commit()
        self.run_crash(kind="rdinp-commit", db=db, message=commit, now=RDINP_BASE + timedelta(milliseconds=780), failpoint="rdinp_commit_after_commit")
        conflicting = copy.deepcopy(commit)
        conflicting["payload"]["signedAt"] = iso(RDINP_BASE + timedelta(milliseconds=701))
        conflicting["payloadDigest"] = message_digest(conflicting["payload"])
        store = ResponderStore(db)
        with self.assertRaisesRegex(ProtocolError, "VERSION_CONFLICT"):
            store.handle_commit(conflicting, now=RDINP_BASE + timedelta(milliseconds=790))
        snapshot = store.snapshot()
        self.assertEqual(10.0, snapshot["resources"][0]["committed"])
        self.assertEqual("CONFIRMED", snapshot["negotiations"][0]["r_state"])
        store.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
