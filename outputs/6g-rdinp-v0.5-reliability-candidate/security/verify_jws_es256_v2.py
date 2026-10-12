"""Independent Unicode/safe-integer JWS candidate; no trust or effect authority.

Unlike the historical ASCII-only helper, reconstruct the JCS payload from any
strict JSON wire spelling in the existing integer/scalar-Unicode profile.
Keep the existing protected-header, algorithm, scope and base64 policies.
"""

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import (
    SCOPE, _base64url_decode, _base64url_encode, parse_strict,
)

MAX_MESSAGE_BYTES = 2 * 1024 * 1024  # Local protection, not a qualified wire MTU.


def _check_depth(value):
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth >= 128:
            raise ValueError("local JSON nesting cap")
        if type(item) is dict:
            pending.extend((child, depth + 1) for child in item.values())
        elif type(item) is list:
            pending.extend((child, depth + 1) for child in item)


def verify_es256_jws_v2(raw, public_key_pem, expected_kid):
    """Verify full unsigned logical message, not JSON whitespace or key order.

    This primitive does not validate message Schema, digest consistency,
    sender/key ownership, nonce persistence or an online admission policy.
    """
    try:
        if type(raw) is not bytes or len(raw) > MAX_MESSAGE_BYTES:
            return False
        if type(public_key_pem) is not str or type(expected_kid) is not str:
            return False
        item = parse_strict(raw)
        if type(item) is not dict:
            return False
        _check_depth(item)
        canonicalize(item)  # Reject floats, unsafe integers and lone surrogates everywhere.
        envelope = item["signature"]
        if type(envelope) is not dict or (
                envelope["alg"] != "ES256" or envelope["format"] != "JWS-COMPACT-DETACHED" or
                envelope["canonicalization"] != "JCS-RFC8785" or
                envelope["scope"] != SCOPE or envelope["kid"] != expected_kid or
                type(envelope["nonce"]) is not str or type(envelope["value"]) is not str):
            return False
        parts = envelope["value"].split(".")
        if len(parts) != 3 or parts[1] != "":
            return False
        header_raw = _base64url_decode(parts[0])
        header = parse_strict(header_raw)
        expected_header = {
            "alg": "ES256", "crit": ["rdinp_canon", "rdinp_nonce", "rdinp_scope"],
            "kid": expected_kid, "rdinp_canon": "JCS-RFC8785",
            "rdinp_nonce": envelope["nonce"], "rdinp_scope": SCOPE,
            "typ": "application/rdinp+jws",
        }
        if header != expected_header or canonicalize(header) != header_raw:
            return False
        signature = _base64url_decode(parts[2])
        if len(signature) != 64:
            return False
        unsigned = dict(item)
        del unsigned["signature"]
        payload = canonicalize(unsigned)
        signing_input = (parts[0] + "." + _base64url_encode(payload)).encode("ascii")
        key = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            return False
        r = int.from_bytes(signature[:32], "big")
        s = int.from_bytes(signature[32:], "big")
        key.verify(encode_dss_signature(r, s), signing_input, ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeError,
            RecursionError, InvalidSignature, UnsupportedAlgorithm):
        return False
