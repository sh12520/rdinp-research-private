#!/usr/bin/env python3
"""Verify the RDINP-CJSON-1 golden vectors using only the Python stdlib."""
from __future__ import print_function

import argparse
import hashlib
import json
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parent
VECTOR_FILES = (
    "rdinp-v3b0-clock-qualification-v3-canonical-json-vector.json",
    "rdinp-v3b0-clock-qualification-v3-plan-identity-vector.json",
    "rdinp-v3b0-clock-qualification-v3-finalize-sample-message-vector.json",
)


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key: " + key)
        result[key] = value
    return result


def read_json(path):
    with open(str(path), "r", encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=reject_duplicate_keys)


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def verify_one(name, value, expected_text, expected_length, expected_hash):
    payload = canonical_bytes(value)
    text = payload.decode("utf-8")
    digest = sha256_bytes(payload)
    if text != expected_text:
        raise ValueError(name + ": canonical UTF-8 text mismatch")
    if len(payload) != expected_length:
        raise ValueError("%s: expected %d bytes, got %d" %
                         (name, expected_length, len(payload)))
    if digest != expected_hash:
        raise ValueError("%s: expected SHA-256 %s, got %s" %
                         (name, expected_hash, digest))
    return {"name": name, "byteLength": len(payload), "sha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="optional new JSON report path; refuses overwrite")
    args = parser.parse_args()

    canonical_doc, plan_doc, finalize_doc = [read_json(ROOT / name)
                                              for name in VECTOR_FILES]
    checks = [
        verify_one("sampleVector", canonical_doc["sampleVector"],
                   canonical_doc["canonicalUtf8"], canonical_doc["byteLength"],
                   canonical_doc["sha256"]),
        verify_one("planIdentity", plan_doc["input"], plan_doc["canonicalUtf8"],
                   plan_doc["byteLength"], plan_doc["sha256"]),
        verify_one("finalizeSample", finalize_doc["sample"],
                   finalize_doc["sampleCanonicalUtf8"], finalize_doc["sampleByteLength"],
                   finalize_doc["sampleSha256"]),
        verify_one("finalizeMessage", finalize_doc["message"],
                   finalize_doc["messageCanonicalUtf8"], finalize_doc["messageByteLength"],
                   finalize_doc["messageSha256"]),
    ]
    result = {
        "status": "PASS_PYTHON_STDLIB_CJSON_GOLDEN_VECTORS",
        "runtime": sys.version.split()[0],
        "implementation": getattr(sys, "implementation", None).name,
        "canonicalization": "RDINP-CJSON-1",
        "vectorCount": len(checks),
        "checks": checks,
        "inputSha256": dict((name, sha256_file(ROOT / name)) for name in VECTOR_FILES),
        "limitation": "Local Python-only vector check; server Python runtime, all legal JSON values, schemas, and protocol execution are not covered.",
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("CJSON vector verification failed: %s\n" % error)
        sys.exit(1)
