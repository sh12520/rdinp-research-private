"""RFC 8785 canonical JSON for the RDINP integer-only message profile.

All RDINP V0.5 message number fields are nonnegative safe integers. This
module deliberately rejects floats instead of claiming generic ECMAScript
number serialization support. It accepts full Unicode scalar strings and
sorts keys by UTF-16 code units as required by JCS.
"""

import json


MAX_SAFE = 9007199254740991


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
