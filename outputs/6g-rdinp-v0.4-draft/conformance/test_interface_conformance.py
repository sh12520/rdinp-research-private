from __future__ import annotations

import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "reference"
sys.path.insert(0, str(REFERENCE))

from profile_control_api import MEDIA_TYPE, apply_profile_control  # noqa: E402
from offer_window import accept_offer, make_offer  # noqa: E402
from profile_lifecycle import (  # noqa: E402
    LifecycleError,
    ProfileRegistry,
    dev_signature,
    digest,
    make_revoke,
    make_update,
)


class InterfaceConformanceTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="rdinp-v04-api-", suffix=".sqlite", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.registry = ProfileRegistry(self.path)
        self.now = datetime(2026, 9, 9, 8, 0, 0, tzinfo=timezone.utc)
        self.profile_id = "urn:rdinp:profile:api-01"

    def tearDown(self):
        self.registry.close()
        try:
            self.path.unlink()
        except OSError:
            pass

    def update(self, *, version=1, sequence=1, previous_digest=None, message_id=None):
        message = make_update(
            profile_id=self.profile_id,
            version=version,
            sequence=sequence,
            previous_digest=previous_digest,
            selected_loss_bound=2,
            now=self.now,
            valid_until=self.now + timedelta(minutes=10),
        )
        if message_id:
            message["messageId"] = message_id
            message["signature"] = dev_signature(message["sender"]["agentId"], message_id)
        return message

    def apply(self, message, **kwargs):
        return apply_profile_control(
            self.registry,
            path_profile_id=kwargs.pop("path_profile_id", self.profile_id),
            message=message,
            now=kwargs.pop("now", self.now),
            **kwargs,
        )

    def install(self):
        message = self.update()
        result = self.apply(message)
        self.assertEqual(200, result["status"])
        return message, result

    def offer(self):
        update, _ = self.install()
        profile = update["payload"]["guaranteeProfile"]
        commit_by = self.now + timedelta(seconds=1)
        reservation_until = commit_by + timedelta(milliseconds=84)
        message = make_offer(
            negotiation_id="negotiation-api-01",
            intent_id="intent-api-01",
            proposal_id="proposal-api-01",
            profile_id=self.profile_id,
            profile_version=1,
            profile_digest=update["payload"]["profileDigest"],
            guarantee_profile=profile,
            sender_id="did:example:resource-01",
            recipient_id="did:example:initiator-01",
            created_at=self.now,
            commit_by=commit_by,
            reservation_until=reservation_until,
            deadline=self.now + timedelta(seconds=2),
            resource_id="edge-gpu-01",
            amount=10,
            unit="TOPS",
        )
        return message, profile, update["payload"]["profileDigest"]

    def accept(self, message, profile, profile_digest, **kwargs):
        return accept_offer(
            path_negotiation_id=kwargs.pop("path_negotiation_id", message["negotiationId"]),
            message=message,
            pinned_profile_id=self.profile_id,
            pinned_profile_version=1,
            pinned_profile_digest=profile_digest,
            guarantee_profile=profile,
            now=kwargs.pop("now", self.now),
        )

    def test_openapi_restricts_request_and_response_message_types(self):
        text = (ROOT / "openapi.yaml").read_text(encoding="utf-8")
        self.assertIn("openapi: 3.1.1", text)
        self.assertIn("/rdinp/v0.4/profiles/{profileId}/controls:", text)
        self.assertIn("enum: [PROFILE_UPDATE, PROFILE_REVOKE]", text)
        self.assertIn("const: PROFILE_ACK", text)
        self.assertIn("/rdinp/v0.4/negotiations/{negotiationId}/offers:", text)
        self.assertIn("/rdinp/v0.4/negotiations/{negotiationId}/bundle-reservations:", text)
        self.assertIn("$ref: './negotiation-offer.schema.json'", text)
        self.assertIn("$ref: './negotiation-offer-receipt.schema.json'", text)
        self.assertIn("/rdinp/v0.4/distributed-bundles/{transactionId}/votes:", text)
        self.assertIn("/rdinp/v0.4/distributed-bundles/{transactionId}/decision-queries:", text)
        self.assertEqual(28, text.count("$ref: './profile-control-error.schema.json'"))

    def test_signature_schema_requires_format_and_fully_specified_algorithms(self):
        for name in ("profile-control.schema.json", "negotiation-offer.schema.json"):
            schema = json.loads((ROOT / name).read_text(encoding="utf-8"))
            signature = schema["$defs"]["signature"]
            self.assertIn("format", signature["required"])
            self.assertEqual(
                ["JWS-COMPACT-DETACHED", "COSE-SIGN1-DETACHED"],
                signature["properties"]["format"]["enum"],
            )
            self.assertEqual(["ES256", "Ed25519"], signature["properties"]["alg"]["enum"])

    def test_openapi_exposes_security_failure_responses(self):
        text = (ROOT / "openapi.yaml").read_text(encoding="utf-8")
        self.assertEqual(3, text.count("'413':"))
        self.assertEqual(5, text.count("'422':"))
        self.assertIn("Signature verification or active-key resolution failed", text)
        error_schema = json.loads((ROOT / "profile-control-error.schema.json").read_text(encoding="utf-8"))
        codes = set(error_schema["properties"]["error"]["properties"]["code"]["enum"])
        self.assertTrue({
            "SIGNATURE_FORMAT_UNSUPPORTED", "SIGNATURE_ALGORITHM_UNSUPPORTED",
            "SIGNATURE_VERIFICATION_FAILED", "KEY_NOT_FOUND_OR_INACTIVE",
            "REPLAY_DETECTED", "MESSAGE_SIZE_LIMIT_EXCEEDED", "CRYPTO_PROFILE_UNAVAILABLE",
            "RESOURCE_VECTOR_INVALID", "RESOURCE_VERSION_CONFLICT",
            "BUNDLE_RESOURCE_INFEASIBLE", "BUNDLE_ATOMICITY_CONFLICT",
            "DISTRIBUTED_PROFILE_UNAVAILABLE", "DISTRIBUTED_DECISION_CONFLICT",
            "PARTICIPANT_SET_MISMATCH", "PREPARE_WINDOW_CLOSED",
            "DECISION_NOT_YET_AVAILABLE", "DECISION_CERTIFICATE_INVALID",
            "COORDINATOR_EPOCH_FENCED", "DECISION_LOG_QUORUM_UNAVAILABLE",
        }.issubset(codes))

    def test_inconsistent_security_profile_is_422_without_state_effect(self):
        message = make_update(
            profile_id=self.profile_id,
            version=1,
            sequence=1,
            previous_digest=None,
            selected_loss_bound=2,
            now=self.now,
            valid_until=self.now + timedelta(minutes=10),
            signature_algorithm="Ed25519",
        )
        result = self.apply(message)
        self.assertEqual(422, result["status"])
        self.assertEqual("CRYPTO_PROFILE_UNAVAILABLE", result["body"]["error"]["code"])
        self.assertEqual(0, len(self.registry.snapshot()["profiles"]))

    def test_valid_offer_returns_receipt_with_derived_bound(self):
        message, profile, profile_digest = self.offer()
        result = self.accept(message, profile, profile_digest)
        self.assertEqual(200, result["status"])
        self.assertEqual(82, result["body"]["remainingPathBoundMs"])
        self.assertEqual(84, result["body"]["secureRemainingPathBoundMs"])

    def test_offer_tampered_window_derivation_is_409(self):
        message, profile, profile_digest = self.offer()
        message["payload"]["remainingPathBound"]["calculatedBoundMs"] = 81
        message["payloadDigest"] = digest(message["payload"])
        result = self.accept(message, profile, profile_digest)
        self.assertEqual(409, result["status"])
        self.assertEqual("WINDOW_DERIVATION_MISMATCH", result["body"]["error"]["code"])

    def test_offer_short_receive_window_is_409(self):
        message, profile, profile_digest = self.offer()
        short = self.now + timedelta(seconds=1, milliseconds=83)
        value = short.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        message["payload"]["reservationUntil"] = value
        message["payload"]["reservation"]["validUntil"] = value
        message["payloadDigest"] = digest(message["payload"])
        result = self.accept(message, profile, profile_digest)
        self.assertEqual(409, result["status"])
        self.assertEqual("RESERVATION_WINDOW_INVALID", result["body"]["error"]["code"])

    def test_offer_after_commit_window_is_410(self):
        message, profile, profile_digest = self.offer()
        result = self.accept(
            message, profile, profile_digest,
            now=self.now + timedelta(seconds=1, milliseconds=1),
        )
        self.assertEqual(410, result["status"])
        self.assertEqual("COMMIT_WINDOW_CLOSED", result["body"]["error"]["code"])

    def test_update_returns_ack_and_persists_one_active_profile(self):
        message, result = self.install()
        self.assertEqual(MEDIA_TYPE, result["contentType"])
        self.assertEqual("PROFILE_ACK", result["body"]["messageType"])
        self.assertEqual("APPLIED", result["body"]["payload"]["status"])
        snapshot = self.registry.snapshot()
        self.assertEqual(1, len(snapshot["profiles"]))
        self.assertEqual("ACTIVE", snapshot["profiles"][0]["status"])
        self.assertEqual(message["payload"]["profileDigest"], snapshot["heads"][0]["current_digest"])

    def test_duplicate_update_returns_same_ack_without_duplicate_side_effect(self):
        message, first = self.install()
        before = self.registry.snapshot()
        second = self.apply(message)
        after = self.registry.snapshot()
        self.assertEqual(200, second["status"])
        self.assertEqual(first["body"]["messageId"], second["body"]["messageId"])
        self.assertTrue(second["body"]["payload"]["duplicate"])
        self.assertEqual(len(before["profiles"]), len(after["profiles"]))
        self.assertEqual(len(before["audit"]), len(after["audit"]))

    def test_unauthenticated_request_is_401_without_state_effect(self):
        result = self.apply(self.update(), authenticated=False)
        self.assertEqual(401, result["status"])
        self.assertEqual("AUTHENTICATION_FAILED", result["body"]["error"]["code"])
        self.assertEqual([], self.registry.snapshot()["heads"])

    def test_digest_mismatch_is_400_without_state_effect(self):
        message = self.update()
        message["payloadDigest"] = "A" * 32
        result = self.apply(message)
        self.assertEqual(400, result["status"])
        self.assertEqual("DIGEST_MISMATCH", result["body"]["error"]["code"])
        self.assertEqual([], self.registry.snapshot()["profiles"])

    def test_path_body_profile_mismatch_is_400(self):
        result = self.apply(self.update(), path_profile_id="urn:rdinp:profile:other")
        self.assertEqual(400, result["status"])
        self.assertEqual("PATH_PROFILE_MISMATCH", result["body"]["error"]["code"])
        self.assertEqual([], self.registry.snapshot()["heads"])

    def test_non_monotonic_version_is_409_without_head_change(self):
        self.install()
        repeated = self.update(message_id="00000000-0000-4000-8000-000000000201")
        result = self.apply(repeated)
        self.assertEqual(409, result["status"])
        self.assertEqual("PROFILE_VERSION_NON_MONOTONIC", result["body"]["error"]["code"])
        self.assertEqual(1, self.registry.snapshot()["heads"][0]["current_version"])

    def test_causal_digest_mismatch_is_409(self):
        self.install()
        message = self.update(version=2, sequence=2, previous_digest="wrong-digest")
        result = self.apply(message)
        self.assertEqual(409, result["status"])
        self.assertEqual("CAUSAL_REFERENCE_MISMATCH", result["body"]["error"]["code"])

    def test_expired_control_is_410(self):
        message = make_update(
            profile_id=self.profile_id,
            version=1,
            sequence=1,
            previous_digest=None,
            selected_loss_bound=2,
            now=self.now - timedelta(minutes=10),
            valid_until=self.now - timedelta(minutes=1),
        )
        result = self.apply(message)
        self.assertEqual(410, result["status"])
        self.assertEqual("PROFILE_CONTROL_EXPIRED", result["body"]["error"]["code"])

    def test_invalid_temporal_order_is_400(self):
        message = self.update()
        message["effectiveAt"] = (self.now + timedelta(minutes=20)).isoformat().replace("+00:00", "Z")
        result = self.apply(message)
        self.assertEqual(400, result["status"])
        self.assertEqual("TEMPORAL_ORDER_INVALID", result["body"]["error"]["code"])

    def test_unavailable_lower_layer_contract_is_422(self):
        self.registry.close()
        self.registry = ProfileRegistry(self.path, lower_layer_contracts=set())
        message = self.update()
        message["payload"]["calibrationEvidence"]["lowerLayerContractId"] = "missing-contract"
        message["payloadDigest"] = digest(message["payload"])
        result = self.apply(message)
        self.assertEqual(422, result["status"])
        self.assertEqual("LOWER_LAYER_CONTRACT_UNAVAILABLE", result["body"]["error"]["code"])
        self.assertEqual([], self.registry.snapshot()["profiles"])

    def test_profile_and_evidence_mismatch_is_400(self):
        message = self.update()
        evidence = message["payload"]["calibrationEvidence"]
        evidence["assuranceClass"] = "EMPIRICAL_PROBABILISTIC"
        evidence["eligibleForDeterministicAdmission"] = False
        evidence["lowerLayerContractId"] = None
        message["payloadDigest"] = digest(message["payload"])
        result = self.apply(message)
        self.assertEqual(400, result["status"])
        self.assertEqual("ASSURANCE_CLASS_CONFLICT", result["body"]["error"]["code"])

    def test_ack_cannot_be_submitted_as_control_request(self):
        _, installed = self.install()
        result = self.apply(installed["body"])
        self.assertEqual(400, result["status"])
        self.assertEqual("UNEXPECTED_MESSAGE", result["body"]["error"]["code"])

    def test_new_admissions_only_preserves_existing_reservation(self):
        update, _ = self.install()
        self.registry.admit("n-existing", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=update["payload"]["profileDigest"],
            scope="NEW_ADMISSIONS_ONLY", now=self.now,
        )
        result = self.apply(revoke)
        self.assertEqual(200, result["status"])
        snapshot = self.registry.snapshot()
        self.assertEqual("RESERVED", snapshot["negotiations"][0]["state"])
        self.assertEqual(10.0, snapshot["ledger"]["tentative"])
        with self.assertRaisesRegex(LifecycleError, "PROFILE_REVOKED"):
            self.registry.admit("n-new", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=1, now=self.now)

    def test_all_non_committed_marks_active_reservation_pending(self):
        update, _ = self.install()
        self.registry.admit("n-commit", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        self.registry.commit("n-commit")
        self.registry.admit("n-reserved", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=20, now=self.now)
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=update["payload"]["profileDigest"],
            scope="ALL_NON_COMMITTED", now=self.now,
        )
        self.assertEqual(200, self.apply(revoke)["status"])
        snapshot = self.registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in snapshot["negotiations"]}
        self.assertEqual({"n-commit": "CONFIRMED", "n-reserved": "REVOKE_PENDING"}, states)
        self.assertEqual(20.0, snapshot["ledger"]["tentative"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])
        self.registry.expire_pending(now=self.now + timedelta(minutes=2))
        expired = self.registry.snapshot()
        states = {row["negotiation_id"]: row["state"] for row in expired["negotiations"]}
        self.assertEqual("REJECTED", states["n-reserved"])
        self.assertEqual(0.0, expired["ledger"]["tentative"])

    def test_emergency_revoke_keeps_committed_ledger(self):
        update, _ = self.install()
        self.registry.admit("n-commit", self.profile_id, deadline=self.now + timedelta(minutes=1), amount=10, now=self.now)
        self.registry.commit("n-commit")
        revoke = make_revoke(
            profile_id=self.profile_id, version=1, sequence=2,
            profile_digest=update["payload"]["profileDigest"],
            scope="EMERGENCY_ALL", now=self.now,
        )
        self.assertEqual(200, self.apply(revoke)["status"])
        snapshot = self.registry.snapshot()
        self.assertEqual("RECOVERY_REQUIRED", snapshot["negotiations"][0]["state"])
        self.assertEqual(1, snapshot["negotiations"][0]["commit_persisted"])
        self.assertEqual(10.0, snapshot["ledger"]["committed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
