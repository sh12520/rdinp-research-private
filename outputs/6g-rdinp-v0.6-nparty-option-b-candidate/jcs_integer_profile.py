"""RFC 8785 canonical JSON for the candidate's signed-safe-integer profile.

This is the same small integer-only profile used by the V0.5 candidate. It
rejects floats rather than claiming generic ECMAScript number serialization.
Object names are ordered by UTF-16 code units as RFC 8785 requires.
"""

import json


MAX_SAFE = 9007199254740991
CANONICALIZATION_ID = "JCS-RFC8785-INT-V1"


def _string(value):
    if not isinstance(value, str):
        raise ValueError("JSON object key is not a string")
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        raise ValueError("unpaired surrogate is not I-JSON")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _utf16_key(value):
    return value.encode("utf-16-be")


def canonicalize(value):
    def serialize(item):
        if item is None:
            return "null"
        if item is True:
            return "true"
        if item is False:
            return "false"
        if isinstance(item, str):
            return _string(item)
        if type(item) is int:
            if abs(item) > MAX_SAFE:
                raise ValueError("number exceeds I-JSON-safe integer profile")
            return str(item)
        if isinstance(item, list):
            return "[" + ",".join(serialize(child) for child in item) + "]"
        if isinstance(item, dict):
            for key in item:
                _string(key)
            return "{" + ",".join(_string(key) + ":" + serialize(item[key])
                                  for key in sorted(item, key=_utf16_key)) + "}"
        raise ValueError("unsupported JSON value in integer-only profile")
    return serialize(value).encode("utf-8")
