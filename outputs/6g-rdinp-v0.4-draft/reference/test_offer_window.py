from __future__ import annotations

import copy
import unittest
from datetime import datetime, timedelta, timezone

from offer_window import accept_offer, make_offer, validate_offer
from profile_lifecycle import (
    LifecycleError,
    calculate_secure_directional_bound_ms,
    calculate_directional_bound_ms,
    digest,
    make_update,
)


class OfferWindowTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 9, 9, 8, 0, 0, tzinfo=timezone.utc)
        update = make_update(
            profile_id="urn:rdinp:profile:offer-01",
            version=1,
            sequence=1,
            previous_digest=None,
            selected_loss_bound=2,
            now=self.now,
            valid_until=self.now + timedelta(minutes=10),
        )
        self.profile = update["payload"]["guaranteeProfile"]
        self.profile_id = update["profileId"]
        self.profile_digest = update["payload"]["profileDigest"]
        self.deadline = self.now + timedelta(seconds=2)
        self.commit_by = self.now + timedelta(seconds=1)
        self.reservation_until = self.commit_by + timedelta(milliseconds=84)
        self.offer = make_offer(
            negotiation_id="negotiation-offer-01",
            intent_id="intent-offer-01",
            proposal_id="proposal-offer-01",
            profile_id=self.profile_id,
            profile_version=1,
            profile_digest=self.profile_digest,
            guarantee_profile=self.profile,
            sender_id="did:example:resource-01",
            recipient_id="did:example:initiator-01",
            created_at=self.now,
            commit_by=self.commit_by,
            reservation_until=self.reservation_until,
            deadline=self.deadline,
            resource_id="edge-gpu-01",
            amount=10,
            unit="TOPS",
            message_id="00000000-0000-4000-8000-000000000401",
        )

    def validate(self, message=None, now=None):
        return validate_offer(
            message or self.offer,
            pinned_profile_id=self.profile_id,
            pinned_profile_version=1,
            pinned_profile_digest=self.profile_digest,
            guarantee_profile=self.profile,
            now=now or self.now,
        )

    def resign_payload(self, message):
        message["payloadDigest"] = digest(message["payload"])
        return message

    def test_directional_bound_formula(self):
        self.assertEqual(82, calculate_directional_bound_ms(self.profile, "IR"))
        self.assertEqual(99, calculate_directional_bound_ms(self.profile, "RI"))
        self.assertEqual(84, calculate_secure_directional_bound_ms(self.profile, "IR"))
        self.assertEqual(101, calculate_secure_directional_bound_ms(self.profile, "RI"))

    def test_valid_offer_returns_machine_readable_receipt(self):
        receipt = self.validate()
        self.assertTrue(receipt["accepted"])
        self.assertEqual(82, receipt["remainingPathBoundMs"])
        self.assertEqual(84, receipt["secureRemainingPathBoundMs"])
        self.assertGreater(receipt["canonicalMessageBytesRI"], 0)
        self.assertEqual(self.offer["payload"]["reservationUntil"], receipt["reservationUntil"])

    def test_tampered_derivation_is_rejected(self):
        message = copy.deepcopy(self.offer)
        message["payload"]["remainingPathBound"]["calculatedBoundMs"] = 81
        with self.assertRaisesRegex(LifecycleError, "WINDOW_DERIVATION_MISMATCH"):
            self.validate(self.resign_payload(message))

    def test_short_remaining_window_is_rejected(self):
        message = copy.deepcopy(self.offer)
        short = self.commit_by + timedelta(milliseconds=83)
        message["payload"]["reservationUntil"] = short.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        message["payload"]["reservation"]["validUntil"] = message["payload"]["reservationUntil"]
        with self.assertRaisesRegex(LifecycleError, "RESERVATION_WINDOW_INVALID"):
            self.validate(self.resign_payload(message))

    def test_window_must_leave_terminal_path(self):
        message = copy.deepcopy(self.offer)
        late = self.deadline - timedelta(milliseconds=100)
        message["payload"]["reservationUntil"] = late.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        message["payload"]["reservation"]["validUntil"] = message["payload"]["reservationUntil"]
        with self.assertRaisesRegex(LifecycleError, "RESERVATION_WINDOW_INVALID"):
            self.validate(self.resign_payload(message))

    def test_duplicate_window_fields_must_agree(self):
        message = copy.deepcopy(self.offer)
        message["payload"]["reservation"]["validUntil"] = (
            self.reservation_until + timedelta(milliseconds=1)
        ).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        with self.assertRaisesRegex(LifecycleError, "RESERVATION_WINDOW_INVALID"):
            self.validate(self.resign_payload(message))

    def test_path_body_negotiation_mismatch_is_400(self):
        result = accept_offer(
            path_negotiation_id="different-negotiation",
            message=self.offer,
            pinned_profile_id=self.profile_id,
            pinned_profile_version=1,
            pinned_profile_digest=self.profile_digest,
            guarantee_profile=self.profile,
            now=self.now,
        )
        self.assertEqual(400, result["status"])
        self.assertEqual("PATH_NEGOTIATION_MISMATCH", result["body"]["error"]["code"])

    def test_offer_received_after_commit_by_is_410(self):
        result = accept_offer(
            path_negotiation_id=self.offer["negotiationId"],
            message=self.offer,
            pinned_profile_id=self.profile_id,
            pinned_profile_version=1,
            pinned_profile_digest=self.profile_digest,
            guarantee_profile=self.profile,
            now=self.commit_by + timedelta(milliseconds=1),
        )
        self.assertEqual(410, result["status"])
        self.assertEqual("COMMIT_WINDOW_CLOSED", result["body"]["error"]["code"])

    def test_offer_over_canonical_size_limit_is_413(self):
        profile = copy.deepcopy(self.profile)
        profile["maxCanonicalMessageBytesRI"] = 1
        result = accept_offer(
            path_negotiation_id=self.offer["negotiationId"],
            message=self.offer,
            pinned_profile_id=self.profile_id,
            pinned_profile_version=1,
            pinned_profile_digest=digest(profile),
            guarantee_profile=profile,
            now=self.now,
        )
        self.assertEqual(413, result["status"])
        self.assertEqual("MESSAGE_SIZE_LIMIT_EXCEEDED", result["body"]["error"]["code"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
