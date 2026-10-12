from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from profile_lifecycle import (
    BurstDriftDetector,
    LifecycleError,
    ProfileRegistry,
    make_revoke,
    make_update,
    validate_canonical_message_size,
)


class ProfileLifecycleTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="rdinp-v04-", suffix=".sqlite", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.registry = ProfileRegistry(self.path)
        self.now = datetime(2026, 9, 9, 0, 0, 0, tzinfo=timezone.utc)
        self.profile_id = "urn:rdinp:profile:edge-01"

    def tearDown(self):
        self.registry.close()
        try:
            self.path.unlink()
        except OSError:
            pass

    def install(self, version=1, sequence=1, previous_digest=None, bound=2, assurance="LOWER_LAYER_DETERMINISTIC", eligible=True):
        message = make_update(
            profile_id=self.profile_id,
            version=version,
            sequence=sequence,
            previous_digest=previous_digest,
            selected_loss_bound=bound,
            now=self.now,
            valid_until=self.now + timedelta(minutes=10),
            assurance_class=assurance,
            eligible=eligible,
        )
        ack = self.registry.handle_update(message, now=self.now)
        return message, ack

    def test_update_affects_only_new_negotiations(self):
        v1, _ = self.install()
        first = self.registry.admit("n-old", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        v2, _ = self.install(2, 2, v1["payload"]["profileDigest"], 4)
        second = self.registry.admit("n-new", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        self.assertEqual(1, first["pinnedVersion"])
        self.assertEqual(2, second["pinnedVersion"])
        self.registry.commit("n-old")
        snapshot = self.registry.snapshot()
        old = next(row for row in snapshot["negotiations"] if row["negotiation_id"] == "n-old")
        self.assertEqual(v1["payload"]["profileDigest"], old["pinned_digest"])
        self.assertNotEqual(v2["payload"]["profileDigest"], old["pinned_digest"])

    def test_default_offer_window_is_derived_from_both_directional_bounds(self):
        self.install(bound=2)
        deadline = self.now + timedelta(minutes=1)
        admitted = self.registry.admit(
            "n-window", self.profile_id, deadline=deadline, amount=10, now=self.now
        )
        # IR = 2*25 + 20 + 10 + 2*1 = 82 ms.
        # RI = 2*30 + 25 + 12 + 2*1 = 99 ms.
        # With S_IR=S_RI=2 ms, H_secure is 84/101 ms.
        self.assertEqual(82, admitted["remainingPathBound"]["calculatedBoundMs"])
        self.assertEqual(84, admitted["remainingPathBound"]["calculatedSecureBoundMs"])
        self.assertEqual("B_X_R_PLUS_D_PLUS_P_PLUS_2E", admitted["remainingPathBound"]["formula"])
        self.assertEqual(
            "S_X_PLUS_B_X_R_PLUS_D_PLUS_P_PLUS_2E",
            admitted["remainingPathBound"]["secureFormula"],
        )
        self.assertEqual(
            deadline - timedelta(milliseconds=101),
            datetime.fromisoformat(admitted["reservationUntil"].replace("Z", "+00:00")),
        )
        self.assertEqual(
            deadline - timedelta(milliseconds=185),
            datetime.fromisoformat(admitted["commitBy"].replace("Z", "+00:00")),
        )
        self.assertEqual(84, self.registry.snapshot()["negotiations"][0]["remaining_path_bound_ms"])

    def test_offer_window_shorter_than_pinned_ir_bound_is_rejected(self):
        self.install(bound=2)
        with self.assertRaisesRegex(LifecycleError, "RESERVATION_WINDOW_INVALID"):
            self.registry.admit(
                "n-short-window", self.profile_id,
                deadline=self.now + timedelta(seconds=10),
                commit_by=self.now + timedelta(seconds=5),
                reservation_until=self.now + timedelta(seconds=5, milliseconds=83),
                amount=10, now=self.now,
            )

    def test_message_size_above_profile_limit_is_rejected(self):
        message, _ = self.install(bound=2)
        profile = message["payload"]["guaranteeProfile"]
        validate_canonical_message_size(profile, "IR", 4096)
        with self.assertRaisesRegex(LifecycleError, "MESSAGE_SIZE_LIMIT_EXCEEDED"):
            validate_canonical_message_size(profile, "IR", 4097)

    def test_inconsistent_security_profile_is_rejected(self):
        message = make_update(
            profile_id=self.profile_id, version=1, sequence=1, previous_digest=None,
            selected_loss_bound=2, now=self.now,
            valid_until=self.now + timedelta(minutes=10),
            signature_algorithm="Ed25519",
        )
        with self.assertRaisesRegex(LifecycleError, "CRYPTO_PROFILE_UNAVAILABLE"):
            self.registry.handle_update(message, now=self.now)

    def test_offer_window_must_leave_terminal_response_path(self):
        self.install(bound=2)
        deadline = self.now + timedelta(seconds=10)
        with self.assertRaisesRegex(LifecycleError, "RESERVATION_WINDOW_INVALID"):
            self.registry.admit(
                "n-no-ack-budget", self.profile_id,
                deadline=deadline,
                commit_by=deadline - timedelta(milliseconds=82),
                reservation_until=deadline,
                amount=10, now=self.now,
            )

    def test_duplicate_update_returns_same_ack_without_new_version(self):
        message, first = self.install()
        second = self.registry.handle_update(message, now=self.now)
        self.assertEqual(first["messageId"], second["messageId"])
        self.assertTrue(second["payload"]["duplicate"])
        self.assertEqual(1, len(self.registry.snapshot()["profiles"]))

    def test_downgrade_and_causal_mismatch_are_rejected(self):
        v1, _ = self.install()
        with self.assertRaisesRegex(LifecycleError, "PROFILE_VERSION_NON_MONOTONIC"):
            self.registry.handle_update(v1 | {"messageId": "different-id"}, now=self.now)
        bad = make_update(
            profile_id=self.profile_id,
            version=2,
            sequence=2,
            previous_digest="wrong-digest",
            selected_loss_bound=4,
            now=self.now,
            valid_until=self.now + timedelta(minutes=10),
        )
        with self.assertRaisesRegex(LifecycleError, "CAUSAL_REFERENCE_MISMATCH"):
            self.registry.handle_update(bad, now=self.now)
        self.assertEqual(1, self.registry.snapshot()["heads"][0]["current_version"])

    def test_empirical_profile_cannot_serve_deterministic_request(self):
        self.install(assurance="EMPIRICAL_PROBABILISTIC", eligible=False)
        with self.assertRaisesRegex(LifecycleError, "DETERMINISTIC_ASSURANCE_UNAVAILABLE"):
            self.registry.admit("n-det", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=5, now=self.now)
        accepted = self.registry.admit(
            "n-risk", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=5,
            requested_assurance="PROBABILISTIC", now=self.now,
        )
        self.assertEqual(1, accepted["pinnedVersion"])

    def test_profile_validity_must_cover_negotiation_deadline(self):
        self.install()
        with self.assertRaisesRegex(LifecycleError, "PROFILE_VALIDITY_TOO_SHORT"):
            self.registry.admit("n-late", self.profile_id, deadline=self.now + timedelta(minutes=11), amount=5, now=self.now)

    def test_new_admissions_only_grandfathers_existing_reservation(self):
        v1, _ = self.install()
        self.registry.admit("n-existing", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="NEW_ADMISSIONS_ONLY", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now)
        self.registry.commit("n-existing")
        with self.assertRaisesRegex(LifecycleError, "PROFILE_REVOKED"):
            self.registry.admit("n-blocked", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=5, now=self.now)
        self.assertEqual(10.0, self.registry.snapshot()["ledger"]["committed"])

    def test_all_non_committed_defers_tentative_release_until_window_closes(self):
        v1, _ = self.install()
        self.registry.admit("n-committed", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        self.registry.commit("n-committed")
        self.registry.admit("n-reserved", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=20, now=self.now)
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="ALL_NON_COMMITTED", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now)
        snapshot = self.registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in snapshot["negotiations"]}
        self.assertEqual("CONFIRMED", states["n-committed"])
        self.assertEqual("REVOKE_PENDING", states["n-reserved"])
        self.assertEqual(20.0, snapshot["ledger"]["tentative"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])
        expired = self.registry.expire_pending(now=self.now + timedelta(minutes=2))
        self.assertEqual({"expiredNegotiations": 1, "releasedTentative": 20.0}, expired)
        snapshot = self.registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in snapshot["negotiations"]}
        self.assertEqual("REJECTED", states["n-reserved"])
        self.assertEqual(0.0, snapshot["ledger"]["tentative"])

    def test_emergency_revoke_never_rolls_back_commit(self):
        v1, _ = self.install()
        self.registry.admit("n-committed", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        self.registry.commit("n-committed")
        self.registry.admit("n-reserved", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=20, now=self.now)
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="EMERGENCY_ALL", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now)
        snapshot = self.registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in snapshot["negotiations"]}
        self.assertEqual("RECOVERY_REQUIRED", states["n-committed"])
        self.assertEqual("REVOKE_PENDING", states["n-reserved"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])
        self.assertEqual(20.0, snapshot["ledger"]["tentative"])
        self.registry.expire_pending(now=self.now + timedelta(minutes=2))
        snapshot = self.registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in snapshot["negotiations"]}
        self.assertEqual("REJECTED", states["n-reserved"])
        self.assertEqual(0.0, snapshot["ledger"]["tentative"])

    def test_pending_all_non_committed_accepts_inflight_commit(self):
        v1, _ = self.install()
        self.registry.admit(
            "n-flight", self.profile_id,
            deadline=self.now + timedelta(minutes=2),
            commit_by=self.now + timedelta(seconds=30),
            reservation_until=self.now + timedelta(minutes=1),
            amount=10, now=self.now,
        )
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="ALL_NON_COMMITTED", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now + timedelta(seconds=10))
        self.registry.commit(
            "n-flight",
            signed_at=self.now + timedelta(seconds=5),
            now=self.now + timedelta(seconds=20),
        )
        snapshot = self.registry.snapshot()
        self.assertEqual("CONFIRMED", snapshot["negotiations"][0]["state"])
        self.assertEqual(0.0, snapshot["ledger"]["tentative"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])

    def test_pending_emergency_commit_enters_recovery_without_rollback(self):
        v1, _ = self.install()
        self.registry.admit(
            "n-flight", self.profile_id,
            deadline=self.now + timedelta(minutes=2),
            commit_by=self.now + timedelta(seconds=30),
            reservation_until=self.now + timedelta(minutes=1),
            amount=10, now=self.now,
        )
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="EMERGENCY_ALL", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now + timedelta(seconds=10))
        self.registry.commit(
            "n-flight",
            signed_at=self.now + timedelta(seconds=5),
            now=self.now + timedelta(seconds=20),
        )
        snapshot = self.registry.snapshot()
        self.assertEqual("RECOVERY_REQUIRED", snapshot["negotiations"][0]["state"])
        self.assertEqual(1, snapshot["negotiations"][0]["commit_persisted"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])

    def test_pending_commit_after_window_is_rejected_then_expires(self):
        v1, _ = self.install()
        self.registry.admit(
            "n-late", self.profile_id,
            deadline=self.now + timedelta(minutes=2),
            commit_by=self.now + timedelta(seconds=30),
            reservation_until=self.now + timedelta(minutes=1),
            amount=10, now=self.now,
        )
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="ALL_NON_COMMITTED", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now + timedelta(seconds=10))
        with self.assertRaisesRegex(LifecycleError, "COMMIT_WINDOW_CLOSED"):
            self.registry.commit(
                "n-late",
                signed_at=self.now + timedelta(seconds=5),
                now=self.now + timedelta(seconds=61),
            )
        first = self.registry.expire_pending(now=self.now + timedelta(seconds=61))
        second = self.registry.expire_pending(now=self.now + timedelta(seconds=62))
        self.assertEqual({"expiredNegotiations": 1, "releasedTentative": 10.0}, first)
        self.assertEqual({"expiredNegotiations": 0, "releasedTentative": 0}, second)
        snapshot = self.registry.snapshot()
        self.assertEqual("REJECTED", snapshot["negotiations"][0]["state"])
        self.assertEqual(0.0, snapshot["ledger"]["tentative"])

    def test_pending_commit_signed_after_commit_by_is_rejected(self):
        v1, _ = self.install()
        self.registry.admit(
            "n-late-sign", self.profile_id,
            deadline=self.now + timedelta(minutes=2),
            commit_by=self.now + timedelta(seconds=30),
            reservation_until=self.now + timedelta(minutes=1),
            amount=10, now=self.now,
        )
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="ALL_NON_COMMITTED", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now + timedelta(seconds=10))
        with self.assertRaisesRegex(LifecycleError, "COMMIT_WINDOW_CLOSED"):
            self.registry.commit(
                "n-late-sign",
                signed_at=self.now + timedelta(seconds=31),
                now=self.now + timedelta(seconds=40),
            )
        snapshot = self.registry.snapshot()
        self.assertEqual("REVOKE_PENDING", snapshot["negotiations"][0]["state"])
        self.assertEqual(10.0, snapshot["ledger"]["tentative"])

    def test_pending_reservation_prevents_reallocation_after_new_profile(self):
        self.registry.close()
        self.registry = ProfileRegistry(self.path, capacity=100)
        v1, _ = self.install()
        self.registry.admit(
            "n-pending", self.profile_id,
            deadline=self.now + timedelta(minutes=2),
            commit_by=self.now + timedelta(seconds=30),
            reservation_until=self.now + timedelta(minutes=1),
            amount=80, now=self.now,
        )
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="ALL_NON_COMMITTED", now=self.now,
        )
        self.registry.handle_revoke(revoke, now=self.now + timedelta(seconds=10))
        v2 = make_update(
            profile_id=self.profile_id, version=2, sequence=3,
            previous_digest=v1["payload"]["profileDigest"], selected_loss_bound=3,
            now=self.now + timedelta(seconds=11), valid_until=self.now + timedelta(minutes=10),
        )
        self.registry.handle_update(v2, now=self.now + timedelta(seconds=11))
        with self.assertRaisesRegex(LifecycleError, "RESOURCE_INFEASIBLE"):
            self.registry.admit(
                "n-overbook", self.profile_id,
                deadline=self.now + timedelta(minutes=2), amount=21,
                now=self.now + timedelta(seconds=12),
            )
        accepted = self.registry.admit(
            "n-fit", self.profile_id,
            deadline=self.now + timedelta(minutes=2), amount=20,
            now=self.now + timedelta(seconds=12),
        )
        self.assertEqual(2, accepted["pinnedVersion"])
        snapshot = self.registry.snapshot()
        self.assertEqual(100.0, snapshot["ledger"]["tentative"])

    def test_drift_alert_is_advisory_until_authorized_revoke(self):
        self.install(bound=2)
        detector = BurstDriftDetector(self.profile_id, 1, 2)
        alert = None
        for lost in [False, True, True, True]:
            alert = detector.observe(lost, self.now) or alert
        self.assertIsNotNone(alert)
        self.assertTrue(alert["advisoryOnly"])
        self.registry.record_drift_alert(alert)
        self.assertEqual(1, self.registry.snapshot()["heads"][0]["admission_open"])

    def test_unauthenticated_revoke_has_no_effect(self):
        v1, _ = self.install()
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=v1["payload"]["profileDigest"], scope="EMERGENCY_ALL", now=self.now,
        )
        with self.assertRaisesRegex(LifecycleError, "AUTHENTICATION_FAILED"):
            self.registry.handle_revoke(revoke, now=self.now, authenticated=False)
        self.assertEqual(1, self.registry.snapshot()["heads"][0]["admission_open"])

    def test_unauthenticated_duplicate_cannot_read_cached_ack(self):
        message, _ = self.install()
        with self.assertRaisesRegex(LifecycleError, "AUTHENTICATION_FAILED"):
            self.registry.handle_update(message, now=self.now, authenticated=False)

    def test_restart_preserves_head_and_control_sequence(self):
        v1, _ = self.install()
        self.registry.close()
        self.registry = ProfileRegistry(self.path)
        v2, _ = self.install(2, 2, v1["payload"]["profileDigest"], 3)
        self.assertEqual(2, self.registry.snapshot()["heads"][0]["current_version"])
        self.assertEqual(2, v2["profileVersion"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
