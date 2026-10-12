"""Independent minimal Python reader for the V0.5 compact CBOR candidate.

This intentionally supports only the deterministic map/int/text/bytes subset
emitted by the candidate binding; it is not a general CBOR or COSE library.
"""

import base64


FIELDS = (
    "protocol", "version", "messageType", "messageId", "negotiationId",
    "intentId", "requestId", "operationId", "phaseId", "messageAttempt",
    "responseToAttempt", "requestPayloadSha256", "sender", "recipient",
    "createdAt", "compositionProfileDigest", "phasePlanSha256", "body",
    "signature", "agentId", "role", "alg", "canonicalization", "format",
    "kid", "nonce", "scope", "value", "requestedResources", "cpuMilli",
    "bandwidthKbps", "observedResourceEpoch", "timingContractDigest",
    "status", "reason", "resourceEpoch", "decisionDigest", "reservationId",
    "fencingToken", "reservationExpiresAt", "acceptedResourceEpoch",
    "currentResourceEpoch", "receiptDigest", "commitApplied",
)
DIGESTS = frozenset((
    "requestPayloadSha256", "compositionProfileDigest", "phasePlanSha256",
    "timingContractDigest", "decisionDigest", "receiptDigest",
))


class Reader:
    def __init__(self, raw):
        self.raw = bytes(raw)

    def argument(self, offset, ai):
        if ai < 24:
            return ai, offset
        lengths = {24: 1, 25: 2, 26: 4, 27: 8}
        if ai not in lengths:
            raise ValueError("indefinite/reserved CBOR argument")
        width = lengths[ai]
        if offset + width > len(self.raw):
            raise ValueError("truncated CBOR argument")
        number = int.from_bytes(self.raw[offset:offset + width], "big")
        lower = {24: 24, 25: 256, 26: 65536, 27: 4294967296}[ai]
        if number < lower:
            raise ValueError("nonminimal CBOR length or integer")
        return number, offset + width

    def read(self, offset=0):
        if offset >= len(self.raw):
            raise ValueError("truncated CBOR")
        initial = self.raw[offset]
        major, ai = initial >> 5, initial & 31
        count, cursor = self.argument(offset + 1, ai)
        if major == 0:
            if count > 9007199254740991:
                raise ValueError("unsafe CBOR integer")
            return count, cursor
        if major == 2 or major == 3:
            if cursor + count > len(self.raw):
                raise ValueError("truncated CBOR bytes/text")
            value = self.raw[cursor:cursor + count]
            return (value if major == 2 else value.decode("utf-8")), cursor + count
        if major == 4:
            values = []
            for _ in range(count):
                item, cursor = self.read(cursor)
                values.append(item)
            return values, cursor
        if major == 5:
            result = {}
            previous_key_wire = None
            for _ in range(count):
                key_start = cursor
                key, cursor = self.read(cursor)
                key_wire = self.raw[key_start:cursor]
                if type(key) is not int or not 0 <= key < len(FIELDS):
                    raise ValueError("unknown compact field code")
                if previous_key_wire is not None and (len(previous_key_wire), previous_key_wire) >= (len(key_wire), key_wire):
                    raise ValueError("noncanonical or duplicate CBOR map keys")
                previous_key_wire = key_wire
                if key in result:
                    raise ValueError("duplicate compact field")
                result[key], cursor = self.read(cursor)
            return result, cursor
        if major == 7 and ai in (20, 21):
            return ai == 21, cursor
        raise ValueError("unsupported CBOR major type")


def _expand(item, field=None):
    if field in DIGESTS:
        if type(item) is not bytes or len(item) != 32:
            raise ValueError("invalid compact digest bytes")
        return item.hex()
    if field == "value":
        if type(item) is not bytes:
            raise ValueError("invalid compact COSE signature bytes")
        return base64.urlsafe_b64encode(item).rstrip(b"=").decode("ascii")
    if type(item) is dict:
        return {FIELDS[key]: _expand(value, FIELDS[key]) for key, value in item.items()}
    if type(item) is list:
        return [_expand(value) for value in item]
    if type(item) is bytes:
        raise ValueError("unexpected CBOR byte string")
    return item


def decode_compact(raw):
    reader = Reader(raw)
    item, offset = reader.read()
    if offset != len(reader.raw) or type(item) is not dict:
        raise ValueError("trailing bytes or non-map compact root")
    message = _expand(item)
    if message.get("signature", {}).get("format") != "COSE-SIGN1-DETACHED":
        raise ValueError("compact binding requires COSE signature")
    return message
