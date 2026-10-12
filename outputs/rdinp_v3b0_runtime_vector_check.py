#!/usr/bin/env python3
"""Stdlib-only RDINP V3-B0 CJSON fixed-vector check for the server runtime.

Python 3.6+; no sockets, sudo, project package, or third-party dependency.
This checks only the supplied frozen vectors, not a live protocol endpoint.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import os
import platform
import sys


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    with open(path, "r", encoding="utf-8") as source:
        return json.load(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors.json"))
    parser.add_argument("--output", help="optional new JSON report path; refuses overwrite")
    args = parser.parse_args()

    vectors = read_json(args.vectors)
    if vectors.get("format") != "RDINP-V3B0-CJSON-WIRE-BOUND-VECTORS-V1":
        raise ValueError("unexpected vector format")
    if vectors.get("canonicalization") != "RDINP-CJSON-1":
        raise ValueError("unexpected canonicalization identifier")
    if vectors.get("udpPayloadCapBytes") != 1000:
        raise ValueError("unexpected UDP payload cap")

    grouped = {}
    branch_counts = {}
    checked = 0
    for item in vectors.get("instances", []):
        message_type = item["type"]
        message = item["message"]
        if not isinstance(message, dict) or message.get("type") != message_type:
            raise ValueError(message_type + ": message type mismatch")
        payload = canonical_bytes(message)
        rendered = payload.decode("utf-8")
        if rendered != item["expectedCanonicalUtf8"]:
            raise ValueError(message_type + ": canonical JSON mismatch")
        if len(payload) != item["expectedByteLength"]:
            raise ValueError(message_type + ": UTF-8 byte length mismatch")
        if sha256(payload) != item["expectedSha256"]:
            raise ValueError(message_type + ": SHA-256 mismatch")
        if any(byte > 0x7f for byte in bytearray(payload)):
            raise ValueError(message_type + ": non-ASCII byte")
        if len(payload) > vectors["udpPayloadCapBytes"]:
            raise ValueError(message_type + ": payload cap exceeded")
        branch = item["branch"]
        if branch not in ("single", "accepted", "rejected"):
            raise ValueError(message_type + ": unknown vector branch")
        branch_counts.setdefault(message_type, {})[branch] = \
            branch_counts.setdefault(message_type, {}).get(branch, 0) + 1
        grouped.setdefault(message_type, {}).setdefault(branch, len(payload))
        if grouped[message_type][branch] != len(payload):
            raise ValueError(message_type + ": duplicate branch has inconsistent size")
        checked += 1

    if checked != 35 or len(grouped) != 24:
        raise ValueError("expected 35 instances across 24 message types")
    for message_type, branches in branch_counts.items():
        if any(count != 1 for count in branches.values()):
            raise ValueError(message_type + ": duplicate vector branch")
        if set(branches) not in (set(["single"]), set(["accepted", "rejected"])):
            raise ValueError(message_type + ": incomplete branch coverage")

    maxima = dict((message_type, max(branches.values()))
                  for message_type, branches in grouped.items())
    if max(maxima.values()) != vectors.get("maxObservedBytes"):
        raise ValueError("maximum byte count does not match vector manifest")
    max_types = sorted(name for name, length in maxima.items()
                       if length == max(maxima.values()))
    if max_types != vectors.get("maxObservedTypes"):
        raise ValueError("maximum message type list does not match vector manifest")

    report = {
        "status": "PASS_PYTHON_RUNTIME_CJSON_VECTORS",
        "runtime": platform.python_implementation() + " " + platform.python_version(),
        "canonicalization": "RDINP-CJSON-1",
        "messageTypeCount": len(grouped),
        "instanceCount": checked,
        "udpPayloadCapBytes": vectors["udpPayloadCapBytes"],
        "maxObservedBytes": max(maxima.values()),
        "maxObservedTypes": max_types,
        "vectorsSha256": sha256_file(args.vectors),
        "limitations": [
            "This verifies the supplied fixed vectors only, not all legal JSON values.",
            "No production endpoint, UDP socket, sendto call, or network path was exercised.",
            "Passing this script is not a clock or protocol qualification result.",
        ],
    }
    rendered_report = json.dumps(report, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered_report)
    sys.stdout.write(rendered_report)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("RDINP runtime vector check failed: %s\n" % error)
        sys.exit(1)
