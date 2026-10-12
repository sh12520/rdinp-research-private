"""Local all-message signature join; supplied keys never authenticate an archive."""

import base64
import hashlib
import json
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from negotiation_message import VALIDATOR as MESSAGE_VALIDATOR
from security.verify_cose_es256 import verify_es256_cose
from security.verify_jws_es256 import parse_strict, verify_es256_jws


ROOT = Path(__file__).resolve().parent
MAX_BINDINGS_BYTES = 128 * 1024  # Local parser cap, not a topology or MTU bound.
PINS = {
    "local-message-key-bindings-v1.schema.json": "f08d025a86f897e755c37169c1f9683116de2f090e1426bec94c231e2e56475a",
    "security/verify_jws_es256.py": "2668a632d9c049771516974d57b8545c3b24366ade478a4b7d14367d62d26546",
    "security/verify_cose_es256.py": "53c76077c6949f59f1901629c0ceb812e30086ecfdd739823900f0cc3055e97f",
    "local_evidence_bundle_v1.py": "4dc88b9aaa486e48fdf1c2d7768c118faa5fa30cb38ed164f7aed07faa3bf68c",
    "jcs_integer_profile.py": "c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f",
    "negotiation-message.schema.json": "bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd",
}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _binding_id(entry):
    return tuple(entry[field] for field in ("agentId", "role", "kid", "alg", "format"))


def audit_signed_local_evidence_bundle_bytes(bundle_raw, bindings_raw,
                                            expected_bundle_sha256=None,
                                            expected_bindings_wire_sha256=None):
    """Compose full local replay and every referenced message's ES256 verification.

    JWS retains the existing canonical ASCII/integer verifier subset; COSE uses
    the existing scalar-Unicode integer JCS verifier. No key fetch, trust policy,
    nonce database, real-time qualification or resource effect is performed.
    """
    result = {
        "valid": False, "errors": [],
        "acceptanceScope": "ALL_REFERENCED_MESSAGE_SIGNATURES_AND_LOCAL_REPLAY_V1_CANDIDATE",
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
            dependency_raw = (ROOT / name).read_bytes()
            if _sha(dependency_raw) != digest:
                raise ValueError("unreviewed local dependency bytes: " + name)
            if name == "local-message-key-bindings-v1.schema.json":
                schema_raw = dependency_raw
        if type(bindings_raw) is not bytes or len(bindings_raw) > MAX_BINDINGS_BYTES:
            raise ValueError("expected bounded caller key-binding bytes")
        bindings = parse_strict(bindings_raw)
        schema = parse_strict(schema_raw)  # Validate the exact bytes whose digest was checked.
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(bindings)
        if canonicalize(bindings) != bindings_raw:
            raise ValueError("caller key bindings must use canonical integer-profile JCS bytes")
        result["bindingsWireSha256"] = _sha(bindings_raw)
        if expected_bindings_wire_sha256 is not None:
            if expected_bindings_wire_sha256 != result["bindingsWireSha256"]:
                raise ValueError("external caller key-binding wire digest mismatch")
            result["externalBindingsWireDigestMatched"] = True
        keys = {}
        summaries = {}
        for entry in bindings["bindings"]:
            identity = _binding_id(entry)
            if identity in keys:
                raise ValueError("duplicate caller sender/role/kid/algorithm/format binding")
            pem = entry["publicKeySpkiPem"]
            key = serialization.load_pem_public_key(pem.encode("ascii"))
            if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
                raise ValueError("caller binding requires an ES256 P-256 public key")
            spki = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            keys[identity] = pem
            summaries[identity] = {field: entry[field] for field in ("agentId", "role", "kid", "alg", "format")}
            summaries[identity]["publicKeySpkiDerSha256"] = _sha(spki)

        replayed = archive.replay_local_evidence_bundle_bytes(bundle_raw, expected_bundle_sha256)
        result["localReplay"] = replayed
        result["offlineReplayVerified"] = replayed["offlineReplayVerified"]
        if not replayed["valid"]:
            raise ValueError("local replay rejected: " + "; ".join(replayed["errors"]))
        bundle = parse_strict(bundle_raw)
        used = set()
        checked = []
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
            if envelope["format"] == "JWS-COMPACT-DETACHED":
                verified = verify_es256_jws(raw, keys[identity], envelope["kid"])
            else:
                verified = verify_es256_cose(message, keys[identity], envelope["kid"])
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
            UnsupportedAlgorithm, ValidationError) as exc:
        result["errors"].append(str(exc))
    return result
