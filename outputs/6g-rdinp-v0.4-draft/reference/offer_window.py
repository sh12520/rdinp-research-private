"""OFFER receive-window construction and semantic validation for V0.4 draft."""

from __future__ import annotations

import base64
import copy
import hashlib
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict

from profile_lifecycle import (
    LifecycleError,
    calculate_secure_directional_bound_ms,
    calculate_directional_bound_ms,
    canonical_bytes,
    digest,
    iso,
    remaining_path_bound_evidence,
    utc,
    validate_canonical_message_size,
)


Json = Dict[str, Any]
MEDIA_TYPE = "application/vnd.6g-rdinp.negotiation-offer+json;version=0.4-draft"
RECEIPT_MEDIA_TYPE = "application/vnd.6g-rdinp.negotiation-offer-receipt+json;version=0.4-draft"


def negotiation_signature(agent_id: str, message_id: str) -> Json:
    raw = hashlib.sha512(f"{agent_id}|{message_id}|RDINP-V0.4-OFFER-TEST".encode()).digest()
    return {
        "alg": "ES256",
        "kid": f"{agent_id}#negotiation-test-key",
        "canonicalization": "JCS-RFC8785",
        "format": "JWS-COMPACT-DETACHED",
        "scope": "RDINP-LOGICAL-MESSAGE-V0.4-DRAFT",
        "nonce": f"nonce-{message_id}",
        "value": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
    }


def make_offer(
    *,
    negotiation_id: str,
    intent_id: str,
    proposal_id: str,
    profile_id: str,
    profile_version: int,
    profile_digest: str,
    guarantee_profile: Json,
    sender_id: str,
    recipient_id: str,
    created_at: datetime,
    commit_by: datetime,
    reservation_until: datetime,
    deadline: datetime,
    resource_id: str,
    amount: float,
    unit: str,
    message_id: str | None = None,
) -> Json:
    message_id = message_id or str(uuid.uuid4())
    payload = {
        "acceptedProposalId": proposal_id,
        "intentDigest": digest({"intentId": intent_id}),
        "profileId": profile_id,
        "profileVersion": profile_version,
        "timingProfileDigest": profile_digest,
        "commitBy": iso(commit_by),
        "reservationUntil": iso(reservation_until),
        "remainingPathBound": remaining_path_bound_evidence(guarantee_profile, "IR"),
        "reservation": {
            "reservationId": f"reservation-{negotiation_id}",
            "fencingToken": f"fence-{negotiation_id}",
            "status": "TENTATIVE",
            "validUntil": iso(reservation_until),
            "resourceId": resource_id,
            "amount": amount,
            "unit": unit,
        },
    }
    message = {
        "protocol": "6G-RDINP",
        "version": "0.4-draft",
        "messageType": "OFFER",
        "messageId": message_id,
        "negotiationId": negotiation_id,
        "intentId": intent_id,
        "sender": {"agentId": sender_id, "role": "RESPONDER"},
        "recipient": {"agentId": recipient_id, "role": "INITIATOR"},
        "createdAt": iso(created_at),
        "expiresAt": iso(commit_by),
        "deadline": iso(deadline),
        "payloadDigest": digest(payload),
        "payload": payload,
    }
    message["signature"] = negotiation_signature(sender_id, message_id)
    return message


def validate_offer(
    message: Json,
    *,
    pinned_profile_id: str,
    pinned_profile_version: int,
    pinned_profile_digest: str,
    guarantee_profile: Json,
    now: datetime,
) -> Json:
    if message.get("protocol") != "6G-RDINP" or message.get("version") != "0.4-draft":
        raise LifecycleError("VERSION_CONFLICT", "unsupported negotiation OFFER version")
    if message.get("messageType") != "OFFER":
        raise LifecycleError("UNEXPECTED_MESSAGE", "expected OFFER")
    payload = message["payload"]
    if message.get("payloadDigest") != digest(payload):
        raise LifecycleError("DIGEST_MISMATCH", "OFFER payload digest mismatch")
    if message["sender"]["role"] != "RESPONDER" or message["recipient"]["role"] != "INITIATOR":
        raise LifecycleError("ROLE_DIRECTION_INVALID", "OFFER must flow RESPONDER to INITIATOR")
    # The Python model covers the JSON subset used by the conformance vectors.
    # Production code must supply RFC 8785 bytes from the verified security layer.
    unsigned_message = copy.deepcopy(message)
    unsigned_message.pop("signature", None)
    canonical_message_bytes = len(canonical_bytes(unsigned_message))
    validate_canonical_message_size(guarantee_profile, "RI", canonical_message_bytes)
    if (
        payload["profileId"] != pinned_profile_id
        or payload["profileVersion"] != pinned_profile_version
        or payload["timingProfileDigest"] != pinned_profile_digest
        or pinned_profile_digest != digest(guarantee_profile)
    ):
        raise LifecycleError("TIMING_PROFILE_MISMATCH", "OFFER does not bind the pinned Profile")

    expected_ir = remaining_path_bound_evidence(guarantee_profile, "IR")
    if payload["remainingPathBound"] != expected_ir:
        raise LifecycleError("WINDOW_DERIVATION_MISMATCH", "remainingPathBound differs from the pinned Profile")
    commit_by = utc(payload["commitBy"])
    reservation_until = utc(payload["reservationUntil"])
    deadline = utc(message["deadline"])
    created_at = utc(message["createdAt"])
    h_ir = calculate_directional_bound_ms(guarantee_profile, "IR")
    h_ri = calculate_directional_bound_ms(guarantee_profile, "RI")
    h_ir_secure = calculate_secure_directional_bound_ms(guarantee_profile, "IR")
    h_ri_secure = calculate_secure_directional_bound_ms(guarantee_profile, "RI")
    if not (created_at <= commit_by <= reservation_until <= deadline):
        raise LifecycleError("TEMPORAL_ORDER_INVALID", "invalid OFFER window order")
    if reservation_until < commit_by + timedelta(milliseconds=h_ir_secure):
        raise LifecycleError("RESERVATION_WINDOW_INVALID", "OFFER does not cover the secure remaining IR path")
    if reservation_until > deadline - timedelta(milliseconds=h_ri_secure):
        raise LifecycleError("RESERVATION_WINDOW_INVALID", "OFFER leaves insufficient secure terminal RI path")
    if utc(message["expiresAt"]) != commit_by:
        raise LifecycleError("TEMPORAL_ORDER_INVALID", "OFFER expiresAt must equal commitBy")
    if utc(payload["reservation"]["validUntil"]) != reservation_until:
        raise LifecycleError("RESERVATION_WINDOW_INVALID", "reservation.validUntil must equal reservationUntil")
    if now > commit_by:
        raise LifecycleError("COMMIT_WINDOW_CLOSED", "OFFER arrived after commitBy")
    return {
        "protocol": "6G-RDINP",
        "version": "0.4-draft",
        "accepted": True,
        "negotiationId": message["negotiationId"],
        "offerMessageId": message["messageId"],
        "commitBy": payload["commitBy"],
        "reservationUntil": payload["reservationUntil"],
        "remainingPathBoundMs": h_ir,
        "secureRemainingPathBoundMs": h_ir_secure,
        "canonicalMessageBytesRI": canonical_message_bytes,
    }


def accept_offer(
    *,
    path_negotiation_id: str,
    message: Json,
    pinned_profile_id: str,
    pinned_profile_version: int,
    pinned_profile_digest: str,
    guarantee_profile: Json,
    now: datetime,
) -> Json:
    request_id = message.get("messageId") if isinstance(message, dict) else None
    try:
        if message.get("negotiationId") != path_negotiation_id:
            raise LifecycleError("PATH_NEGOTIATION_MISMATCH", "path negotiationId must equal body negotiationId")
        body = validate_offer(
            message,
            pinned_profile_id=pinned_profile_id,
            pinned_profile_version=pinned_profile_version,
            pinned_profile_digest=pinned_profile_digest,
            guarantee_profile=guarantee_profile,
            now=now,
        )
        return {"status": 200, "contentType": RECEIPT_MEDIA_TYPE, "body": body}
    except LifecycleError as error:
        status = 413 if error.code == "MESSAGE_SIZE_LIMIT_EXCEEDED" else 410 if error.code == "COMMIT_WINDOW_CLOSED" else 409 if error.code in {
            "VERSION_CONFLICT", "TIMING_PROFILE_MISMATCH", "WINDOW_DERIVATION_MISMATCH",
            "RESERVATION_WINDOW_INVALID",
        } else 400
        return {
            "status": status,
            "contentType": MEDIA_TYPE,
            "body": {
                "protocol": "6G-RDINP",
                "version": "0.4-draft",
                "error": {"code": error.code, "detail": error.detail, "requestMessageId": request_id},
            },
        }
