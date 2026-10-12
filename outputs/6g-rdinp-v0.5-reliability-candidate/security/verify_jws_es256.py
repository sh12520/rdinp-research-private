"""Independent ES256/JWS verifier for ASCII-only synthetic V0.5 vectors.

The production protocol requires a complete RFC 8785 implementation, strict
byte parser and trust-store binding. This helper deliberately rejects input
outside its tested ASCII/integer subset and never claims production status.
"""

import base64
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from roundtrip_reliability import reject_constant, unique_object


SCOPE = "RDINP-COMPOSITION-V0.5-CANDIDATE"
STABLE_FIELDS = (
    "protocol", "version", "messageType", "negotiationId", "intentId",
    "requestId", "operationId", "compositionProfileDigest", "phasePlanSha256",
    "sender", "recipient", "body",
)


def _restricted_jcs(value):
    def check(item):
        if item is None or type(item) is bool:
            return
        if type(item) is int:
            if abs(item) > 9007199254740991:
                raise ValueError("unsafe integer")
            return
        if type(item) is str:
            if not item.isascii() or any(ord(ch) < 32 for ch in item):
                raise ValueError("outside ASCII-only test subset")
            return
        if type(item) is list:
            for child in item:
                check(child)
            return
        if type(item) is dict:
            for key, child in item.items():
                check(key)
                check(child)
            return
        raise ValueError("outside integer/string JSON test subset")
    check(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _base64url_decode(value):
    if not isinstance(value, str) or not value or any(ch not in
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for ch in value):
        raise ValueError("invalid base64url")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _base64url_encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def parse_strict(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def verify_es256_jws(raw, public_key_pem, expected_kid):
    try:
        item = parse_strict(raw)
        if _restricted_jcs(item) != raw:
            return False
        envelope = item["signature"]
        if (envelope["alg"] != "ES256" or envelope["format"] != "JWS-COMPACT-DETACHED" or
                envelope["canonicalization"] != "JCS-RFC8785" or
                envelope["scope"] != SCOPE or envelope["kid"] != expected_kid):
            return False
        parts = envelope["value"].split(".")
        if len(parts) != 3 or parts[1] != "":
            return False
        header = parse_strict(_base64url_decode(parts[0]))
        expected_header = {
            "alg": "ES256", "crit": ["rdinp_canon", "rdinp_nonce", "rdinp_scope"],
            "kid": expected_kid, "rdinp_canon": "JCS-RFC8785",
            "rdinp_nonce": envelope["nonce"], "rdinp_scope": SCOPE,
            "typ": "application/rdinp+jws",
        }
        if header != expected_header or _restricted_jcs(header) != _base64url_decode(parts[0]):
            return False
        signature = _base64url_decode(parts[2])
        if len(signature) != 64:
            return False
        unsigned = dict(item)
        del unsigned["signature"]
        payload = _restricted_jcs(unsigned)
        signing_input = (parts[0] + "." + _base64url_encode(payload)).encode("ascii")
        key = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            return False
        r = int.from_bytes(signature[:32], "big")
        s = int.from_bytes(signature[32:], "big")
        key.verify(encode_dss_signature(r, s), signing_input, ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, KeyError, TypeError, UnicodeError, InvalidSignature):
        return False


def stable_digest(item):
    kind = item["messageType"]
    if kind == "INTENT_DECISION":
        digest_field, domain = "decisionDigest", "RDINP-DECISION-V0.5-CANDIDATE"
    elif kind == "COMMIT_RECEIPT":
        digest_field, domain = "receiptDigest", "RDINP-RECEIPT-V0.5-CANDIDATE"
    else:
        raise ValueError("message has no stable response digest")
    preimage = {field: item[field] for field in STABLE_FIELDS}
    preimage["body"] = dict(item["body"])
    del preimage["body"][digest_field]
    return hashlib.sha256(domain.encode("ascii") + b"\0" + _restricted_jcs(preimage)).hexdigest()
