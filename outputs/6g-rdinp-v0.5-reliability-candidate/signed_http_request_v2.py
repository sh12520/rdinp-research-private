"""Local Unicode-JWS ingress audit candidate; never authorize resource effects."""

from negotiation_message import audit_http_request_route_bytes
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import verify_es256_jws_v2, _check_depth, MAX_MESSAGE_BYTES


def audit_signed_http_request_bytes(plan_raw, request_raw, route_family,
                                    route_negotiation_id, route_phase_id,
                                    expected_principal, expected_recipient,
                                    expected_kid, public_key_pem):
    """Compose existing closed route/Schema gate with the Unicode JWS primitive.

    Caller identity/key assertions are verification inputs, not trust-root,
    key-lifetime, nonce-durability, deadline or effect-admission evidence.
    """
    result = {"valid": False, "errors": [], "routeBindingVerified": False,
              "signatureVerified": False, "safeToApplyResourceEffect": False,
              "fullProtocolQualified": False,
              "acceptanceScope": "HTTP_ROUTE_IDENTITY_UNICODE_JWS_LOCAL_V2_CANDIDATE",
                   "callerIdentityMatched": False, "trustRootQualified": False,
                   "senderKeyOwnershipAuthenticated": False,
                   "keyValidityAndRevocationVerified": False,
                   "noncePersistenceVerified": False}
    try:
        for raw in (plan_raw, request_raw):
            if type(raw) is not bytes or len(raw) > MAX_MESSAGE_BYTES:
                raise ValueError("expected bounded local plan/message bytes")
            item = parse_strict(raw)
            _check_depth(item)
            canonicalize(item)
    except (ValueError, TypeError, AttributeError, UnicodeError, RecursionError) as exc:
        result["errors"].append("local byte profile rejected: " + str(exc))
        return result
    result.update(audit_http_request_route_bytes(plan_raw, request_raw, route_family,
                                                route_negotiation_id, route_phase_id))
    if not result["valid"]:
        return result
    request = parse_strict(request_raw)
    if (type(expected_principal) is not str or type(expected_recipient) is not str or
            request["sender"]["agentId"] != expected_principal or
            request["recipient"]["agentId"] != expected_recipient):
        result["errors"].append("request identity differs from caller-supplied binding")
    else:
        result["callerIdentityMatched"] = True
    if type(expected_kid) is not str or type(public_key_pem) is not str:
        result["errors"].append("caller-supplied key binding is invalid")
    if not result["errors"]:
        if verify_es256_jws_v2(request_raw, public_key_pem, expected_kid):
            result["signatureVerified"] = True
        else:
            result["errors"].append("Unicode/integer ES256/JWS signature verification failed")
    result["valid"] = not result["errors"]
    return result
