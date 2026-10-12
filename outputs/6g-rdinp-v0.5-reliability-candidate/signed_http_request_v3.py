"""Versioned request-only JWS/COSE gate on decoded routes; never effects/authority."""
import hashlib
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from jcs_integer_profile import canonicalize
from negotiation_phase_plan import validate_plan
from security.verify_cose_es256 import verify_es256_cose
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import verify_es256_jws_v2, _check_depth, MAX_MESSAGE_BYTES

ROOT = Path(__file__).resolve().parent
PINS = {
    "negotiation-message.schema.json": "bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd",
    "negotiation-phase-plan.schema.json": "15b05275c93b1c7578aa0e1bfeee2cbac094914c2f2d8db78d7aa790b0effa67",
    "negotiation_phase_plan.py": "dce0a83e3601036bf7d68d4a90822dd20c59fb9893fb79285a5d30552d14ee01",
    "jcs_integer_profile.py": "c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f",
    "security/verify_jws_es256.py": "2668a632d9c049771516974d57b8545c3b24366ade478a4b7d14367d62d26546",
    "security/verify_jws_es256_v2.py": "db657fce4ccb7e772a76e491949f3a82f4d54812f7892e24aeb84266af4158f7",
    "security/verify_cose_es256.py": "53c76077c6949f59f1901629c0ceb812e30086ecfdd739823900f0cc3055e97f",
}
FAMILIES = {"intents": ("INTENT_INITIAL", "INTENT_REPLAY", "INTENT_REQUEST"),
            "commits": ("COMMIT_INITIAL", "COMMIT_REPLAY", "COMMIT_REQUEST")}
SIGNATURE_SCOPE = "SINGLE_REQUEST_UNSIGNED_LOGICAL_MESSAGE_AND_PROTECTED_HEADERS_ONLY"


def audit_signed_http_request_bytes(plan_raw, request_raw, route_family,
        route_negotiation_id, route_phase_id, expected_principal, expected_recipient,
        expected_kid, public_key_pem):
    """Same positional API as v2, new candidate scope; both formats and fresh Schema.

    Route values are already unambiguously decoded by the caller. No URL decode,
    HTTP listener, authoritative trust/nonce policy or resource transaction occurs.
    """
    result = {"valid": False, "errors": [], "routeBindingVerified": False,
        "wireMessageSchemaValidated": False, "planArithmeticValidated": False,
        "planByteBindingVerified": False, "callerIdentityMatched": False,
        "callerKeyBindingMatched": False, "signatureVerified": False,
        "signatureScope": SIGNATURE_SCOPE,
        "acceptanceScope": "HTTP_DECODED_ROUTE_IDENTITY_ES256_BOTH_FORMATS_LOCAL_V3_CANDIDATE",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
        "trustRootQualified": False, "senderKeyOwnershipAuthenticated": False,
        "keyValidityAndRevocationVerified": False, "noncePersistenceVerified": False,
        "planSourceAuthenticated": False, "timingContractDigestVerified": False,
        "compositionProfileQualified": False, "responseBindingVerified": False,
        "operationPrerequisitesVerified": False,
        "requestAttemptHistoryVerified": False,
        "resourceEffectsIndependentlyVerified": False, "deadlineIndependentlyVerified": False,
        "futureLossBoundQualified": False, "safeToApplyResourceEffect": False,
        "hostEvidenceQualified": False, "fullProtocolQualified": False}
    try:
        for raw in (plan_raw, request_raw):
            if type(raw) is not bytes or len(raw) > MAX_MESSAGE_BYTES:
                raise ValueError("expected bounded local plan/request bytes")
        checked_schemas = {}
        for name, digest in PINS.items():
            raw = (ROOT / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("unreviewed ingress dependency bytes: " + name)
            if name.endswith(".schema.json"):
                checked_schemas[name] = parse_strict(raw)
        plan, request = parse_strict(plan_raw), parse_strict(request_raw)
        for item in (plan, request):
            _check_depth(item)
            canonicalize(item)
        for name, item in (("negotiation-phase-plan.schema.json", plan),
                           ("negotiation-message.schema.json", request)):
            schema = checked_schemas[name]
            Draft202012Validator.check_schema(schema)
            Draft202012Validator(schema, format_checker=FormatChecker()).validate(item)
        result["wireMessageSchemaValidated"] = True
        errors = validate_plan(plan)
        if errors:
            raise ValueError("plan arithmetic rejected: " + "; ".join(errors))
        result["planArithmeticValidated"] = True
        if request["messageType"] not in ("INTENT_REQUEST", "COMMIT_REQUEST"):
            raise ValueError("HTTP ingress requires request direction, not response")
        allowed = FAMILIES.get(route_family) if type(route_family) is str else None
        if allowed is None or type(route_phase_id) is not str or route_phase_id not in allowed[:2] or request["messageType"] != allowed[2]:
            raise ValueError("decoded route family/phase differs from request family")
        if type(route_negotiation_id) is not str or route_negotiation_id != request["negotiationId"] or route_phase_id != request["phaseId"]:
            raise ValueError("decoded route identity differs from signed request")
        policy = next(item for item in plan["phases"] if item["phaseId"] == request["phaseId"])
        if request["messageType"] != policy["requestType"] or request["messageAttempt"] > policy["maxAttempts"]:
            raise ValueError("request type or attempt exceeds exact bound phase plan")
        plan_sha = hashlib.sha256(plan_raw).hexdigest()
        if request["phasePlanSha256"] != plan_sha:
            raise ValueError("request does not bind exact plan bytes")
        if request["sender"]["agentId"] == request["recipient"]["agentId"]:
            raise ValueError("one agent cannot occupy both negotiation roles")
        result.update(routeBindingVerified=True, planByteBindingVerified=True)
        if type(expected_principal) is not str or type(expected_recipient) is not str or request["sender"]["agentId"] != expected_principal or request["recipient"]["agentId"] != expected_recipient:
            raise ValueError("request identities differ from caller assertions")
        result["callerIdentityMatched"] = True
        envelope = request["signature"]
        if type(expected_kid) is not str or envelope["kid"] != expected_kid or type(public_key_pem) is not str:
            raise ValueError("request key identity differs from caller assertion")
        if not public_key_pem.lstrip().startswith("-----BEGIN PUBLIC KEY-----"):
            raise ValueError("public SPKI PEM required, not private key material")
        key = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("ES256 P-256 public key required")
        result["callerKeyBindingMatched"] = True
        verified = (verify_es256_jws_v2(request_raw, public_key_pem, expected_kid)
                    if envelope["format"] == "JWS-COMPACT-DETACHED"
                    else verify_es256_cose(request, public_key_pem, expected_kid))
        if not verified:
            raise ValueError("ES256 message signature verification failed")
        result.update({"valid": True, "signatureVerified": True,
            "signatureFormat": envelope["format"], "planWireSha256": plan_sha,
            "requestWireSha256": hashlib.sha256(request_raw).hexdigest(),
            "requestJcsSha256": hashlib.sha256(canonicalize(request)).hexdigest(),
            "requestBinding": {"negotiationId": request["negotiationId"], "phaseId": request["phaseId"],
                "requestId": request["requestId"], "operationId": request["operationId"],
                "messageAttempt": request["messageAttempt"], "senderAgentId": expected_principal,
                "recipientAgentId": expected_recipient, "kid": expected_kid, "alg": "ES256",
                "format": envelope["format"], "publicKeySpkiDerSha256": hashlib.sha256(key.public_bytes(
                    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()}})
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError,
            UnicodeError, RecursionError, UnsupportedAlgorithm, ValidationError) as exc:
        result["errors"].append(str(exc))
    return result
