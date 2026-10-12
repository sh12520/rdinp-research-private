"""HTTP-shaped adapter for atomic bundle reservation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from multi_resource_bundle import AtomicBundleLedger
from profile_lifecycle import LifecycleError, utc


Json = Dict[str, Any]
MEDIA_TYPE = "application/vnd.6g-rdinp.resource-bundle-receipt+json;version=0.4-draft"
ERROR_MEDIA_TYPE = "application/vnd.6g-rdinp.resource-bundle-request+json;version=0.4-draft"
ERROR_STATUS = {
    "AUTHENTICATION_FAILED": 401,
    "PATH_NEGOTIATION_MISMATCH": 400,
    "SCHEMA_VALIDATION_FAILED": 400,
    "RESOURCE_VECTOR_INVALID": 400,
    "RESOURCE_VERSION_CONFLICT": 409,
    "BUNDLE_ATOMICITY_CONFLICT": 409,
    "COMMIT_WINDOW_CLOSED": 410,
    "BUNDLE_RESOURCE_INFEASIBLE": 422,
}


def reserve_resource_bundle(
    ledger: AtomicBundleLedger, *, path_negotiation_id: str,
    message: Json, now: datetime, authenticated: bool = True,
) -> Json:
    request_id = message.get("messageId") if isinstance(message, dict) else None
    try:
        if not authenticated:
            raise LifecycleError("AUTHENTICATION_FAILED", "bundle request signature was not authenticated")
        if not isinstance(message, dict) or message.get("protocol") != "6G-RDINP" or message.get("version") != "0.4-draft":
            raise LifecycleError("SCHEMA_VALIDATION_FAILED", "unsupported bundle request")
        if message.get("messageType") != "RESERVE_BUNDLE":
            raise LifecycleError("SCHEMA_VALIDATION_FAILED", "expected RESERVE_BUNDLE")
        if message.get("negotiationId") != path_negotiation_id:
            raise LifecycleError("PATH_NEGOTIATION_MISMATCH", "path negotiationId must equal body negotiationId")
        if now > utc(message["reservationUntil"]) or utc(message["reservationUntil"]) > utc(message["deadline"]):
            raise LifecycleError("COMMIT_WINDOW_CLOSED", "bundle reservation window is closed or exceeds deadline")
        receipt = ledger.reserve_bundle(
            negotiation_id=message["negotiationId"], idempotency_key=message["idempotencyKey"],
            items=message["resources"], expected_snapshot_digest=message["resourceSnapshotDigest"],
            valid_until=utc(message["reservationUntil"]),
        )
        bundle = {key: receipt[key] for key in (
            "reservationId", "fencingToken", "status", "validUntil",
            "resourceSnapshotDigest", "bundleDigest", "atomicity", "lockOrder", "items",
        )}
        return {"status": 201, "contentType": MEDIA_TYPE, "body": {
            "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "BUNDLE_RESERVED",
            "negotiationId": message["negotiationId"], "inResponseTo": message["messageId"],
            "resourceBundle": bundle,
        }}
    except LifecycleError as error:
        return {"status": ERROR_STATUS.get(error.code, 400), "contentType": ERROR_MEDIA_TYPE, "body": {
            "protocol": "6G-RDINP", "version": "0.4-draft",
            "error": {"code": error.code, "detail": error.detail, "requestMessageId": request_id},
        }}
    except (KeyError, TypeError, ValueError) as error:
        return {"status": 400, "contentType": ERROR_MEDIA_TYPE, "body": {
            "protocol": "6G-RDINP", "version": "0.4-draft",
            "error": {"code": "SCHEMA_VALIDATION_FAILED", "detail": str(error), "requestMessageId": request_id},
        }}
