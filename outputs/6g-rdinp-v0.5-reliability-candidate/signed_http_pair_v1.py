"""Local decoded-route signed pair correlation; no transaction or timing oracle."""
import hashlib

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

import signed_http_request_v3 as ingress
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import _check_depth, MAX_MESSAGE_BYTES, verify_es256_jws_v2
from security.verify_cose_es256 import verify_es256_cose

ROOT = ingress.ROOT
PINS = dict(ingress.PINS, **{
    "signed_http_request_v3.py": "46cec29de60ad22b069781cdb6df948b2eb27e56756cc7aaa3e694562a4d60a6",
    "negotiation_message.py": "7434d478e9227af6356af430e1691421094fab0f3a3508be774c17e3ec40c370",
})
IDENTITY_FIELDS = ("protocol", "version", "negotiationId", "intentId", "requestId",
                   "operationId", "compositionProfileDigest", "phasePlanSha256")


def audit_signed_http_pair_bytes(plan_raw, request_raw, response_raw, route_family,
        route_negotiation_id, route_phase_id, expected_initiator, expected_responder,
        request_kid, request_public_key_pem, response_kid, response_public_key_pem):
    """Twelve caller inputs, including two asserted key bindings; not a trust store."""
    result = {"valid": False, "errors": [], "requestAudit": None,
        "responseSchemaValidated": False, "responseSignatureVerified": False,
        "responseCallerKeyBindingMatched": False, "signatureVerified": False,
        "responseBindingVerified": False, "responseDigestVerified": False,
        "commitReceiptRequestFieldsMatched": False, "isRecoveryReceipt": False,
        "signatureScope": "ONE_SUPPLIED_REQUEST_RESPONSE_PAIR_ONLY",
        "acceptanceScope": "SIGNED_DECODED_ROUTE_REQUEST_RESPONSE_PAIR_PYTHON_V1_CANDIDATE",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    for name in ("trustRootQualified", "senderKeyOwnershipAuthenticated",
            "keyValidityAndRevocationVerified", "noncePersistenceVerified", "planSourceAuthenticated",
            "timingContractDigestVerified", "compositionProfileQualified", "operationPrerequisitesVerified",
            "requestAttemptHistoryVerified", "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified",
            "futureLossBoundQualified", "safeToApplyResourceEffect", "hostEvidenceQualified",
            "fullProtocolQualified", "knownTerminalVerified", "recoveryWindowVerified", "responseArrivalVerified"):
        result[name] = False
    try:
        for raw in (plan_raw, request_raw, response_raw):
            if type(raw) is not bytes or len(raw) > MAX_MESSAGE_BYTES:
                raise ValueError("bounded local plan/request/response bytes required")
        schema = None
        for name, digest in PINS.items():
            checked = (ROOT / name).read_bytes()
            if hashlib.sha256(checked).hexdigest() != digest:
                raise ValueError("unreviewed signed pair dependency bytes: " + name)
            if name == "negotiation-message.schema.json":
                schema = parse_strict(checked)
        request_audit = ingress.audit_signed_http_request_bytes(plan_raw, request_raw, route_family,
            route_negotiation_id, route_phase_id, expected_initiator, expected_responder,
            request_kid, request_public_key_pem)
        result["requestAudit"] = request_audit
        if not request_audit["valid"]:
            raise ValueError("request ingress rejected: " + "; ".join(request_audit["errors"]))
        request, response = parse_strict(request_raw), parse_strict(response_raw)
        _check_depth(response)
        response_jcs = canonicalize(response)
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(response)
        result["responseSchemaValidated"] = True
        expected_type = "INTENT_DECISION" if request["messageType"] == "INTENT_REQUEST" else "COMMIT_RECEIPT"
        if response["messageType"] != expected_type or response["phaseId"] != request["phaseId"]:
            raise ValueError("response family/phase differs from signed request")
        if any(request[name] != response[name] for name in IDENTITY_FIELDS):
            raise ValueError("response negotiation/operation/profile/plan identity differs")
        if request["sender"] != response["recipient"] or request["recipient"] != response["sender"]:
            raise ValueError("response participants are not exactly reversed")
        if response["responseToAttempt"] != request["messageAttempt"] or response["requestPayloadSha256"] != request_audit["requestJcsSha256"]:
            raise ValueError("response does not bind exact attempt and complete signed request JCS")
        if request["messageId"] == response["messageId"] or request["signature"]["nonce"] == response["signature"]["nonce"]:
            raise ValueError("pair reuses messageId or signature nonce")
        body = response["body"]
        digest_field = "decisionDigest" if expected_type == "INTENT_DECISION" else "receiptDigest"
        stable_digest = compute_response_digest(response)
        if body[digest_field] != stable_digest:
            raise ValueError("response stable domain-separated digest differs")
        result["responseDigestVerified"] = True
        if expected_type == "COMMIT_RECEIPT":
            for name in ("reservationId", "fencingToken", "decisionDigest"):
                if request["body"][name] != body[name]:
                    raise ValueError("COMMIT receipt request field differs: " + name)
            epoch_field = "acceptedResourceEpoch" if body["status"] == "RESOURCE_COMMITTED" else "resourceEpoch"
            if body[epoch_field] != request["body"]["resourceEpoch"]:
                raise ValueError("COMMIT receipt accepted/reserved epoch differs")
            result["commitReceiptRequestFieldsMatched"] = True
        envelope = response["signature"]
        if type(response_kid) is not str or envelope["kid"] != response_kid or type(response_public_key_pem) is not str:
            raise ValueError("response key differs from caller assertion")
        if not response_public_key_pem.lstrip().startswith("-----BEGIN PUBLIC KEY-----"):
            raise ValueError("response public SPKI PEM required, not private material")
        key = serialization.load_pem_public_key(response_public_key_pem.encode("ascii"))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("response ES256 P-256 public key required")
        result["responseCallerKeyBindingMatched"] = True
        verified = (verify_es256_jws_v2(response_raw, response_public_key_pem, response_kid)
            if envelope["format"] == "JWS-COMPACT-DETACHED"
            else verify_es256_cose(response, response_public_key_pem, response_kid))
        if not verified:
            raise ValueError("response ES256 signature rejected")
        result.update(valid=True, signatureVerified=True, responseSignatureVerified=True,
            responseBindingVerified=True, isRecoveryReceipt=body["status"] == "COMMIT_NOT_APPLIED",
            planWireSha256=request_audit["planWireSha256"], requestWireSha256=request_audit["requestWireSha256"],
            requestJcsSha256=request_audit["requestJcsSha256"], requestBinding=request_audit["requestBinding"],
            responseWireSha256=hashlib.sha256(response_raw).hexdigest(),
            responseJcsSha256=hashlib.sha256(response_jcs).hexdigest(), responseSemanticDigest=stable_digest,
            responseBinding={"messageType": expected_type, "phaseId": response["phaseId"],
                "responseToAttempt": response["responseToAttempt"], "requestPayloadSha256": response["requestPayloadSha256"],
                "senderAgentId": expected_responder, "recipientAgentId": expected_initiator,
                "kid": response_kid, "alg": "ES256", "format": envelope["format"],
                "publicKeySpkiDerSha256": hashlib.sha256(key.public_bytes(serialization.Encoding.DER,
                    serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()})
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, UnicodeError,
            RecursionError, UnsupportedAlgorithm, ValidationError) as exc:
        result["errors"].append(str(exc))
    return result
