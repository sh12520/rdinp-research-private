"""Versioned all-wire signature join with Unicode/integer JWS; no authorization."""

import base64

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

import local_evidence_bundle_v1 as archive
import signed_local_evidence_bundle_v1 as legacy
from jcs_integer_profile import canonicalize
from negotiation_message import VALIDATOR as MESSAGE_VALIDATOR
from security.verify_cose_es256 import verify_es256_cose
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import verify_es256_jws_v2

PINS = {**legacy.PINS,
    "signed_local_evidence_bundle_v1.py": "7812bc364ca0a15422d6d8a121744917557b16dc225f75f1cdcb88788785f517",
    "security/verify_jws_es256_v2.py": "db657fce4ccb7e772a76e491949f3a82f4d54812f7892e24aeb84266af4158f7",
}


def audit_signed_local_evidence_bundle_bytes(bundle_raw, bindings_raw,
                                            expected_bundle_sha256=None,
                                            expected_bindings_wire_sha256=None):
    """Local v2 API; same caller-input contract, no promotion of provenance gates."""
    result = {
        "valid": False, "errors": [],
        "acceptanceScope": "ALL_REFERENCED_MESSAGE_SIGNATURES_AND_LOCAL_REPLAY_V2_CANDIDATE",
        "jwsVerificationProfile": "SCALAR_UNICODE_SAFE_INTEGER_LOGICAL_JSON_V2_CANDIDATE",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
        "offlineReplayVerified": False, "callerKeyBindingsMatched": False,
        "messageSignaturesVerified": False, "signatureVerified": False,
        "signatureScope": "ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY",
        "externalBindingsWireDigestMatched": False,
        "trustRootQualified": False, "senderKeyOwnershipAuthenticated": False,
        "keyValidityAndRevocationVerified": False, "noncePersistenceVerified": False,
        "planTraceLedgerCryptographicallyAuthenticated": False,
        "archiveSourceAuthenticated": False, "captureProvenanceVerified": False,
        "lossObservationProvenanceVerified": False,
        "resourceEffectsIndependentlyVerified": False,
        "deadlineIndependentlyVerified": False, "futureLossBoundQualified": False,
        "safeToApplyResourceEffect": False, "hostEvidenceQualified": False,
        "fullProtocolQualified": False,
    }
    try:
        schema_raw = None
        for name, digest in PINS.items():
            dependency_raw = (legacy.ROOT / name).read_bytes()
            if legacy._sha(dependency_raw) != digest:
                raise ValueError("unreviewed local dependency bytes: " + name)
            if name == "local-message-key-bindings-v1.schema.json":
                schema_raw = dependency_raw
        if type(bindings_raw) is not bytes or len(bindings_raw) > legacy.MAX_BINDINGS_BYTES:
            raise ValueError("expected bounded caller key-binding bytes")
        bindings = parse_strict(bindings_raw)
        schema = parse_strict(schema_raw)
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(bindings)
        if canonicalize(bindings) != bindings_raw:
            raise ValueError("caller key bindings must use canonical integer-profile JCS bytes")
        result["bindingsWireSha256"] = legacy._sha(bindings_raw)
        if expected_bindings_wire_sha256 is not None:
            if expected_bindings_wire_sha256 != result["bindingsWireSha256"]:
                raise ValueError("external caller key-binding wire digest mismatch")
            result["externalBindingsWireDigestMatched"] = True
        keys, summaries = {}, {}
        for entry in bindings["bindings"]:
            identity = legacy._binding_id(entry)
            if identity in keys:
                raise ValueError("duplicate caller sender/role/kid/algorithm/format binding")
            pem = entry["publicKeySpkiPem"]
            key = serialization.load_pem_public_key(pem.encode("ascii"))
            if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
                raise ValueError("caller binding requires an ES256 P-256 public key")
            spki = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            keys[identity] = pem
            summaries[identity] = {field: entry[field] for field in ("agentId", "role", "kid", "alg", "format")}
            summaries[identity]["publicKeySpkiDerSha256"] = legacy._sha(spki)
        replayed = archive.replay_local_evidence_bundle_bytes(bundle_raw, expected_bundle_sha256)
        result["localReplay"] = replayed
        result["offlineReplayVerified"] = replayed["offlineReplayVerified"]
        if not replayed["valid"]:
            raise ValueError("local replay rejected: " + "; ".join(replayed["errors"]))
        bundle = parse_strict(bundle_raw)
        used, checked = set(), []
        for digest, encoded in sorted(bundle["wires"].items()):
            if digest in (bundle["planWireSha256"], bundle["traceWireSha256"]):
                continue
            raw = base64.b64decode(encoded, validate=True)
            message = parse_strict(raw)
            MESSAGE_VALIDATOR.validate(message)
            canonicalize(message)
            envelope = message["signature"]
            identity = (message["sender"]["agentId"], message["sender"]["role"],
                        envelope["kid"], envelope["alg"], envelope["format"])
            if identity not in keys:
                raise ValueError("message has no exact caller sender/role/key binding: " + digest)
            verified = (verify_es256_jws_v2(raw, keys[identity], envelope["kid"])
                        if envelope["format"] == "JWS-COMPACT-DETACHED"
                        else verify_es256_cose(message, keys[identity], envelope["kid"]))
            if not verified:
                raise ValueError("message signature verification rejected: " + digest)
            used.add(identity)
            checked.append({"messageWireSha256": digest, "messageId": message["messageId"],
                            "binding": summaries[identity]})
        if not checked or used != set(keys):
            raise ValueError("caller key bindings must be exactly those used by archive messages")
        result.update({"valid": True, "callerKeyBindingsMatched": True,
                       "messageSignaturesVerified": True, "signatureVerified": True,
                       "uniqueMessageWiresVerified": len(checked), "messageSignatureChecks": checked,
                       "bundleJcsSha256": bundle["bundleJcsSha256"]})
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError,
            RecursionError, UnsupportedAlgorithm, ValidationError) as exc:
        result["errors"].append(str(exc))
    return result
