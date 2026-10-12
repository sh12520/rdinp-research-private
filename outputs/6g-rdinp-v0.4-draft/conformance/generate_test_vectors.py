from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "reference"
sys.path.insert(0, str(REFERENCE))

from profile_control_api import apply_profile_control  # noqa: E402
from profile_lifecycle import (  # noqa: E402
    ProfileRegistry,
    dev_signature,
    digest,
    make_revoke,
    make_update,
)
from multi_resource_api import reserve_resource_bundle  # noqa: E402
from multi_resource_bundle import AtomicBundleLedger  # noqa: E402
from distributed_bundle_commit import DistributedDecisionLog  # noqa: E402


NOW = datetime(2026, 9, 9, 8, 0, 0, tzinfo=timezone.utc)
PROFILE_ID = "urn:rdinp:profile:conformance-01"
GENERATED = HERE / "generated"


def save(group: str, name: str, value: dict) -> None:
    target = GENERATED / group / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def set_identity(message: dict, message_id: str) -> dict:
    message["messageId"] = message_id
    message["signature"] = dev_signature(message["sender"]["agentId"], message_id)
    return message


def base_update(message_id: str = "00000000-0000-4000-8000-000000000101") -> dict:
    return set_identity(
        make_update(
            profile_id=PROFILE_ID,
            version=1,
            sequence=1,
            previous_digest=None,
            selected_loss_bound=2,
            now=NOW,
            valid_until=NOW + timedelta(minutes=10),
        ),
        message_id,
    )


def main() -> None:
    update = base_update()
    registry = ProfileRegistry(":memory:")
    update_result = apply_profile_control(
        registry, path_profile_id=PROFILE_ID, message=update, now=NOW
    )
    revoke = set_identity(
        make_revoke(
            profile_id=PROFILE_ID,
            version=1,
            sequence=2,
            profile_digest=update["payload"]["profileDigest"],
            scope="NEW_ADMISSIONS_ONLY",
            now=NOW,
        ),
        "00000000-0000-4000-8000-000000000102",
    )
    save("valid", "profile_update.json", update)
    save("valid", "profile_revoke.json", revoke)
    save("valid", "profile_ack.json", update_result["body"])

    bundle_ledger = AtomicBundleLedger(":memory:")
    bundle_ledger.add_resource("cpu", version=3, unit="core", capacity_lower=100)
    bundle_ledger.add_resource("gpu", version=7, unit="TOPS", capacity_lower=100)
    bundle_request = {
        "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "RESERVE_BUNDLE",
        "messageId": "00000000-0000-4000-8000-000000000201",
        "negotiationId": "negotiation-bundle-01", "idempotencyKey": "bundle-key-01",
        "deadline": (NOW + timedelta(seconds=2)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "reservationUntil": (NOW + timedelta(seconds=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "profileId": PROFILE_ID, "profileVersion": 1,
        "timingProfileDigest": update["payload"]["profileDigest"],
        "resourceSnapshotDigest": bundle_ledger.current_snapshot_digest(["cpu", "gpu"]),
        "resources": [
            {"resourceId": "cpu", "resourceVersion": 3, "amount": 30, "unit": "core"},
            {"resourceId": "gpu", "resourceVersion": 7, "amount": 40, "unit": "TOPS"},
        ],
        "signature": {
            "alg": "ES256", "kid": "did:example:initiator#key-1",
            "canonicalization": "JCS-RFC8785", "format": "JWS-COMPACT-DETACHED",
            "nonce": "bundle-nonce-01", "value": "0123456789abcdef0123456789abcdef",
        },
    }
    bundle_result = reserve_resource_bundle(
        bundle_ledger, path_negotiation_id=bundle_request["negotiationId"],
        message=bundle_request, now=NOW,
    )
    save("valid", "resource_bundle_request.json", bundle_request)
    save("valid", "resource_bundle_receipt.json", bundle_result["body"])
    invalid_bundle = copy.deepcopy(bundle_request)
    invalid_bundle["messageId"] = "00000000-0000-4000-8000-000000000202"
    invalid_bundle["resources"] = invalid_bundle["resources"][:1]
    save("invalid", "resource_bundle_too_few_items.json", invalid_bundle)
    bundle_ledger.close()

    decision_by = NOW + timedelta(seconds=1)
    terminal_guard = NOW + timedelta(seconds=2)
    participants = ["did:example:resource-cpu", "did:example:resource-radio"]
    decision_log = DistributedDecisionLog(":memory:")
    tx_id = "distributed-bundle-01"
    bundle_digest = "b" * 64
    identity = decision_log.create_transaction(
        transaction_id=tx_id, bundle_digest=bundle_digest, participants=participants,
        coordinator_epoch=1, decision_by=decision_by, terminal_guard=terminal_guard,
    )
    prepare_vote = {
        "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "PREPARE_VOTE",
        "messageId": "00000000-0000-4000-8000-000000000211",
        "transactionId": tx_id, "participantId": participants[0],
        "bundleDigest": bundle_digest, "participantSetDigest": identity["participantSetDigest"],
        "coordinatorEpoch": 1, "vote": "PREPARED", "prepareCertificateDigest": "1" * 64,
        "decisionBy": decision_by.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "terminalGuard": terminal_guard.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "signature": {
            "alg": "ES256", "kid": "did:example:resource-cpu#key-1",
            "canonicalization": "JCS-RFC8785", "format": "JWS-COMPACT-DETACHED",
            "scope": "RDINP-PREPARE-VOTE-V0.4-DRAFT", "nonce": "prepare-vote-01",
            "value": "1" * 64,
        },
    }
    decision_query = {
        "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "DECISION_QUERY",
        "messageId": "00000000-0000-4000-8000-000000000212",
        "transactionId": tx_id, "requesterId": participants[0],
        "bundleDigest": bundle_digest, "participantSetDigest": identity["participantSetDigest"],
        "coordinatorEpoch": 1,
        "signature": {
            "alg": "ES256", "kid": "did:example:resource-cpu#key-1",
            "canonicalization": "JCS-RFC8785", "format": "JWS-COMPACT-DETACHED",
            "scope": "RDINP-DECISION-QUERY-V0.4-DRAFT", "nonce": "decision-query-01",
            "value": "2" * 64,
        },
    }
    for index, participant in enumerate(participants):
        decision_log.record_vote(
            tx_id, participant_id=participant, vote="PREPARED",
            prepare_digest=f"{index + 1:064x}", now=NOW,
        )
    decision_certificate = decision_log.decide(tx_id, now=NOW + timedelta(milliseconds=100))
    save("valid", "prepare_vote.json", prepare_vote)
    save("valid", "decision_query.json", decision_query)
    save("valid", "decision_certificate.json", decision_certificate)
    invalid_vote = copy.deepcopy(prepare_vote)
    invalid_vote["signature"]["scope"] = "RDINP-DISTRIBUTED-DECISION-V0.4-DRAFT"
    save("invalid", "prepare_vote_wrong_scope.json", invalid_vote)
    decision_log.close()

    missing_signature = copy.deepcopy(update)
    missing_signature.pop("signature")
    save("invalid", "missing_signature.json", missing_signature)

    wrong_role = copy.deepcopy(update)
    wrong_role["sender"]["role"] = "PROFILE_CONSUMER"
    save("invalid", "wrong_sender_role.json", wrong_role)

    empirical_eligible = copy.deepcopy(update)
    empirical_eligible["payload"]["guaranteeProfile"]["assuranceClass"] = "EMPIRICAL_PROBABILISTIC"
    empirical_eligible["payload"]["calibrationEvidence"]["assuranceClass"] = "EMPIRICAL_PROBABILISTIC"
    save("invalid", "empirical_deterministic_eligible.json", empirical_eligible)

    bad_scope = copy.deepcopy(revoke)
    bad_scope["payload"]["scope"] = "ROLLBACK_ALL"
    save("invalid", "invalid_revoke_scope.json", bad_scope)

    extra_property = copy.deepcopy(update)
    extra_property["transportHint"] = "should-be-rejected"
    save("invalid", "unexpected_property.json", extra_property)

    ack_wrong_direction = copy.deepcopy(update_result["body"])
    ack_wrong_direction["sender"]["role"] = "PROFILE_MANAGER"
    save("invalid", "ack_wrong_direction.json", ack_wrong_direction)

    error_cases = []

    unauth_registry = ProfileRegistry(":memory:")
    unauth = apply_profile_control(
        unauth_registry, path_profile_id=PROFILE_ID, message=base_update(), now=NOW,
        authenticated=False,
    )
    save("errors", "401_authentication_failed.json", unauth["body"])
    error_cases.append({"name": "unauthenticated", "status": unauth["status"], "code": unauth["body"]["error"]["code"]})

    bad_digest_message = base_update("00000000-0000-4000-8000-000000000103")
    bad_digest_message["payloadDigest"] = "A" * 32
    bad_digest_registry = ProfileRegistry(":memory:")
    bad_digest = apply_profile_control(
        bad_digest_registry, path_profile_id=PROFILE_ID, message=bad_digest_message, now=NOW
    )
    save("errors", "400_digest_mismatch.json", bad_digest["body"])
    error_cases.append({"name": "digest-mismatch", "status": bad_digest["status"], "code": bad_digest["body"]["error"]["code"]})

    expired_message = set_identity(
        make_update(
            profile_id=PROFILE_ID,
            version=1,
            sequence=1,
            previous_digest=None,
            selected_loss_bound=2,
            now=NOW - timedelta(minutes=10),
            valid_until=NOW - timedelta(minutes=1),
        ),
        "00000000-0000-4000-8000-000000000104",
    )
    expired_registry = ProfileRegistry(":memory:")
    expired = apply_profile_control(
        expired_registry, path_profile_id=PROFILE_ID, message=expired_message, now=NOW
    )
    save("errors", "410_control_expired.json", expired["body"])
    error_cases.append({"name": "expired", "status": expired["status"], "code": expired["body"]["error"]["code"]})

    unavailable_message = base_update("00000000-0000-4000-8000-000000000105")
    unavailable_message["payload"]["calibrationEvidence"]["lowerLayerContractId"] = "slice-contract-missing"
    unavailable_message["payloadDigest"] = digest(unavailable_message["payload"])
    unavailable_registry = ProfileRegistry(":memory:", lower_layer_contracts=set())
    unavailable = apply_profile_control(
        unavailable_registry, path_profile_id=PROFILE_ID, message=unavailable_message, now=NOW
    )
    save("errors", "422_contract_unavailable.json", unavailable["body"])
    error_cases.append({"name": "contract-unavailable", "status": unavailable["status"], "code": unavailable["body"]["error"]["code"]})

    conflict_registry = ProfileRegistry(":memory:")
    first = base_update("00000000-0000-4000-8000-000000000106")
    apply_profile_control(conflict_registry, path_profile_id=PROFILE_ID, message=first, now=NOW)
    repeated_version = base_update("00000000-0000-4000-8000-000000000107")
    conflict = apply_profile_control(
        conflict_registry, path_profile_id=PROFILE_ID, message=repeated_version, now=NOW
    )
    save("errors", "409_version_non_monotonic.json", conflict["body"])
    error_cases.append({"name": "version-conflict", "status": conflict["status"], "code": conflict["body"]["error"]["code"]})

    manifest = {
        "validControlVectors": 3,
        "invalidControlVectors": 6,
        "validErrorVectors": 5,
        "validDistributedCommitVectors": 3,
        "invalidDistributedCommitVectors": 1,
        "apiErrorCases": error_cases,
    }
    save(".", "manifest.json", manifest)
    registry.close()
    unauth_registry.close()
    bad_digest_registry.close()
    expired_registry.close()
    unavailable_registry.close()
    conflict_registry.close()
    print("Generated 21 conformance vectors: 3 valid controls, 2 valid bundle messages, 3 valid distributed-commit messages, 8 invalid messages, 5 valid errors.")


if __name__ == "__main__":
    main()
