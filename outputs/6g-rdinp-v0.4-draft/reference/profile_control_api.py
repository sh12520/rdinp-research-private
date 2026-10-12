"""Transport adapter for the RDINP V0.4 draft profile-control endpoint."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from profile_lifecycle import LifecycleError, ProfileRegistry


Json = Dict[str, Any]
MEDIA_TYPE = "application/vnd.6g-rdinp.profile-control+json;version=0.4-draft"

ERROR_STATUS = {
    "AUTHENTICATION_FAILED": 401,
    "DIGEST_MISMATCH": 400,
    "UNEXPECTED_MESSAGE": 400,
    "PATH_PROFILE_MISMATCH": 400,
    "SCHEMA_VALIDATION_FAILED": 400,
    "TEMPORAL_ORDER_INVALID": 400,
    "ASSURANCE_CLASS_CONFLICT": 400,
    "PROFILE_VERSION_NON_MONOTONIC": 409,
    "CONTROL_REPLAY": 409,
    "CAUSAL_REFERENCE_MISMATCH": 409,
    "PROFILE_UNKNOWN": 409,
    "TERMINAL_DECISION_CONFLICT": 409,
    "PROFILE_NOT_YET_EFFECTIVE": 409,
    "PROFILE_CONTROL_EXPIRED": 410,
    "PROFILE_VALIDITY_TOO_SHORT": 410,
    "LOWER_LAYER_CONTRACT_UNAVAILABLE": 422,
    "DETERMINISTIC_ASSURANCE_UNAVAILABLE": 422,
    "CRYPTO_PROFILE_UNAVAILABLE": 422,
    "MESSAGE_SIZE_LIMIT_EXCEEDED": 413,
}


def error_response(code: str, detail: str, request_message_id: str | None) -> Json:
    return {
        "protocol": "6G-RDINP",
        "version": "0.4-draft",
        "error": {
            "code": code,
            "detail": detail,
            "requestMessageId": request_message_id,
        },
    }


def apply_profile_control(
    registry: ProfileRegistry,
    *,
    path_profile_id: str,
    message: Json,
    now: datetime,
    authenticated: bool = True,
) -> Json:
    """Apply one POST request and return an HTTP-shaped result without a web framework."""

    request_id = message.get("messageId") if isinstance(message, dict) else None
    try:
        if not isinstance(message, dict):
            raise LifecycleError("SCHEMA_VALIDATION_FAILED", "request body must be a JSON object")
        if message.get("profileId") != path_profile_id:
            raise LifecycleError("PATH_PROFILE_MISMATCH", "path profileId must equal body profileId")
        message_type = message.get("messageType")
        if message_type == "PROFILE_UPDATE":
            body = registry.handle_update(message, now=now, authenticated=authenticated)
        elif message_type == "PROFILE_REVOKE":
            body = registry.handle_revoke(message, now=now, authenticated=authenticated)
        else:
            raise LifecycleError("UNEXPECTED_MESSAGE", "endpoint accepts PROFILE_UPDATE or PROFILE_REVOKE")
        return {"status": 200, "contentType": MEDIA_TYPE, "body": body}
    except LifecycleError as error:
        return {
            "status": ERROR_STATUS.get(error.code, 400),
            "contentType": MEDIA_TYPE,
            "body": error_response(error.code, error.detail, request_id),
        }
    except (KeyError, TypeError, ValueError) as error:
        return {
            "status": 400,
            "contentType": MEDIA_TYPE,
            "body": error_response("SCHEMA_VALIDATION_FAILED", str(error), request_id),
        }
