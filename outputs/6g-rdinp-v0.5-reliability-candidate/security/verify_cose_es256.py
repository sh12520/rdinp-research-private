"""Independent strict COSE_Sign1 ES256 verifier for V0.5 candidate messages.

This verifies the detached signature over JCS of the unsigned logical message.
The caller must still validate the message schema, trust-store mapping for
sender/kid, replay state, plan, resource semantics and transport deadlines.
"""

import base64

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import SCOPE


class Tag:
    def __init__(self, number, value):
        self.number = number
        self.value = value


def _head(major, count):
    if type(count) is not int or count < 0 or count > 9007199254740991:
        raise ValueError("unsupported CBOR integer/length")
    prefix = major << 5
    if count < 24:
        return bytes((prefix | count,))
    for marker, size, limit in ((24, 1, 256), (25, 2, 65536),
                                (26, 4, 4294967296), (27, 8, 1 << 64)):
        if count < limit:
            return bytes((prefix | marker,)) + count.to_bytes(size, "big")
    raise ValueError("CBOR length too large")


def cbor_encode(item):
    if item is None:
        return b"\xf6"
    if item is False:
        return b"\xf4"
    if item is True:
        return b"\xf5"
    if type(item) is int:
        return _head(0, item) if item >= 0 else _head(1, -1 - item)
    if type(item) is bytes:
        return _head(2, len(item)) + item
    if type(item) is str:
        raw = item.encode("utf-8")
        return _head(3, len(raw)) + raw
    if type(item) in (list, tuple):
        return _head(4, len(item)) + b"".join(cbor_encode(value) for value in item)
    if type(item) is dict:
        entries = [(cbor_encode(key), cbor_encode(value)) for key, value in item.items()]
        entries.sort(key=lambda pair: (len(pair[0]), pair[0]))
        return _head(5, len(entries)) + b"".join(key + value for key, value in entries)
    if isinstance(item, Tag):
        return _head(6, item.number) + cbor_encode(item.value)
    raise ValueError("unsupported CBOR value")


class Reader:
    def __init__(self, raw):
        self.raw = bytes(raw)

    def _argument(self, cursor, ai):
        if ai < 24:
            return ai, cursor
        widths = {24: 1, 25: 2, 26: 4, 27: 8}
        if ai not in widths:
            raise ValueError("indefinite/reserved CBOR argument")
        width = widths[ai]
        if cursor + width > len(self.raw):
            raise ValueError("truncated CBOR argument")
        number = int.from_bytes(self.raw[cursor:cursor + width], "big")
        if number < {24: 24, 25: 256, 26: 65536, 27: 4294967296}[ai]:
            raise ValueError("nonminimal CBOR argument")
        return number, cursor + width

    def read(self, offset=0):
        if offset >= len(self.raw):
            raise ValueError("truncated CBOR")
        initial = self.raw[offset]
        major, ai = initial >> 5, initial & 31
        if major == 7 and ai in (20, 21, 22):
            return {20: False, 21: True, 22: None}[ai], offset + 1
        count, cursor = self._argument(offset + 1, ai)
        if major == 0:
            return count, cursor
        if major == 1:
            return -1 - count, cursor
        if major in (2, 3):
            if cursor + count > len(self.raw):
                raise ValueError("truncated CBOR bytes/text")
            value = self.raw[cursor:cursor + count]
            return (value if major == 2 else value.decode("utf-8")), cursor + count
        if major == 4:
            result = []
            for _ in range(count):
                value, cursor = self.read(cursor)
                result.append(value)
            return result, cursor
        if major == 5:
            result = {}
            previous_key_wire = None
            for _ in range(count):
                start = cursor
                key, cursor = self.read(cursor)
                key_wire = self.raw[start:cursor]
                if previous_key_wire is not None and (len(previous_key_wire), previous_key_wire) >= (len(key_wire), key_wire):
                    raise ValueError("noncanonical or duplicate CBOR map keys")
                previous_key_wire = key_wire
                if type(key) not in (int, str, bytes) or key in result:
                    raise ValueError("invalid or duplicate CBOR map key")
                result[key], cursor = self.read(cursor)
            return result, cursor
        if major == 6:
            value, cursor = self.read(cursor)
            return Tag(count, value), cursor
        raise ValueError("unsupported CBOR major type")


def decode_strict(raw):
    reader = Reader(raw)
    item, offset = reader.read()
    if offset != len(reader.raw):
        raise ValueError("trailing CBOR bytes")
    if cbor_encode(item) != reader.raw:
        raise ValueError("noncanonical CBOR encoding")
    return item


def _base64url(value):
    if not isinstance(value, str) or not value or any(ch not in
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for ch in value):
        raise ValueError("invalid base64url")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def verify_es256_cose(message, public_key_pem, expected_kid):
    try:
        envelope = message["signature"]
        if (envelope["alg"] != "ES256" or envelope["format"] != "COSE-SIGN1-DETACHED" or
                envelope["canonicalization"] != "JCS-RFC8785" or envelope["scope"] != SCOPE or
                envelope["kid"] != expected_kid):
            return False
        artifact = decode_strict(_base64url(envelope["value"]))
        if not isinstance(artifact, Tag) or artifact.number != 18:
            return False
        value = artifact.value
        if type(value) is not list or len(value) != 4:
            return False
        protected_bytes, unprotected, embedded_payload, signature = value
        if (type(protected_bytes) is not bytes or unprotected != {} or
                embedded_payload is not None or type(signature) is not bytes or len(signature) != 64):
            return False
        header = decode_strict(protected_bytes)
        if header != {
                1: -7, 4: expected_kid.encode("utf-8"), -70000: SCOPE,
                -70001: envelope["nonce"], -70002: "JCS-RFC8785"}:
            return False
        unsigned = dict(message)
        del unsigned["signature"]
        to_be_signed = cbor_encode(["Signature1", protected_bytes, b"", canonicalize(unsigned)])
        key = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            return False
        r = int.from_bytes(signature[:32], "big")
        s = int.from_bytes(signature[32:], "big")
        key.verify(encode_dss_signature(r, s), to_be_signed, ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, KeyError, TypeError, UnicodeError, InvalidSignature):
        return False
