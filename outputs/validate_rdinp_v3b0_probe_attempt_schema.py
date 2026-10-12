#!/usr/bin/env python3
"""Check PROBE model messages against the Draft 2020-12 wire schemas.

Requires the workspace-vendored jsonschema 4.26.0 and referencing packages.
This checks local generated examples only; it does not run an endpoint or UDP.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import pathlib
import runpy
import sys

from jsonschema import Draft202012Validator, ValidationError
from referencing import Registry, Resource


ROOT = pathlib.Path(__file__).resolve().parent
CONTROL_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"
PROBE_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json"
MODEL = ROOT / "verify_rdinp_v3b0_probe_attempt_model.py"
SCHEMA_BASE = "https://rdinp.local/schemas/"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    with open(str(path), "r", encoding="utf-8") as source:
        return json.load(source)


def validator_for(registry, schema_path, definition):
    reference = SCHEMA_BASE + schema_path.name + "#/$defs/" + definition
    return Draft202012Validator({"$schema": DRAFT_2020_12, "$ref": reference}, registry=registry)


def rejected(validator, instance):
    try:
        validator.validate(instance)
    except ValidationError:
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="write a new JSON report; refuses overwrite")
    args = parser.parse_args()

    control = read_json(CONTROL_SCHEMA)
    probe = read_json(PROBE_SCHEMA)
    for document in (control, probe):
        Draft202012Validator.check_schema(document)
    control["$id"] = SCHEMA_BASE + CONTROL_SCHEMA.name
    probe["$id"] = SCHEMA_BASE + PROBE_SCHEMA.name
    registry = Registry().with_resources([
        (control["$id"], Resource.from_contents(control)),
        (probe["$id"], Resource.from_contents(probe)),
    ])
    request_validator = validator_for(registry, PROBE_SCHEMA, "probeRequest")
    response_validator = validator_for(registry, PROBE_SCHEMA, "probeResponse")

    model = runpy.run_path(str(MODEL))
    identity = ("schema-run", 1, "schema-trial", "schema-probe", "a" * 64, "b" * 64, "c" * 64)
    request1 = model["make_request"](identity, 1, 1, 1700000000000000000, 900000000000000)
    request2 = model["make_request"](identity, 1, 2, 1700000000080000013, 900000000080001)
    server = model["ProbeServerCache"]()
    response1, _ = server.receive(identity, 1, request1)
    response2, _ = server.receive(identity, 1, request2)

    checks = []

    def add(name, passed, details=None):
        checks.append({"case": name, "pass": bool(passed), "details": details or {}})

    for name, validator, instance in (
        ("request-attempt-1-schema-valid", request_validator, request1),
        ("request-attempt-2-fresh-anchor-schema-valid", request_validator, request2),
        ("response-to-attempt-1-schema-valid", response_validator, response1),
        ("response-to-attempt-2-schema-valid", response_validator, response2),
    ):
        try:
            validator.validate(instance)
            add(name, True)
        except ValidationError as error:
            add(name, False, {"error": error.message})

    unknown_property = dict(request1, unexpected="reject-me")
    missing_anchor = dict(request1)
    del missing_anchor["clientSendMonotonicNs"]
    malformed_decimal = dict(request1, clientSendWallNs="01700000000000000000")
    attempt_too_high = dict(request1, messageAttempt=10)
    boolean_attempt = dict(request1, messageAttempt=True)
    response_attempt_too_high = dict(response1, responseToAttempt=10)
    response_unknown_property = dict(response1, unexpected="reject-me")
    for name, validator, instance in (
        ("request-unknown-property-rejected", request_validator, unknown_property),
        ("request-missing-anchor-rejected", request_validator, missing_anchor),
        ("request-noncanonical-decimal-rejected", request_validator, malformed_decimal),
        ("request-attempt-above-nine-rejected", request_validator, attempt_too_high),
        ("request-boolean-attempt-rejected", request_validator, boolean_attempt),
        ("response-attempt-above-nine-rejected", response_validator, response_attempt_too_high),
        ("response-unknown-property-rejected", response_validator, response_unknown_property),
    ):
        add(name, rejected(validator, instance))

    result = {
        "status": "PASS_PROBE_ATTEMPT_SCHEMA_CROSSCHECK" if all(item["pass"] for item in checks) else "FAIL",
        "scope": "Draft 2020-12 validation of two generated PROBE attempts/responses plus malformed instances; no endpoint/network",
        "schemaDialect": "Draft 2020-12",
        "positiveCases": 4,
        "negativeCases": 7,
        "casesPassed": sum(1 for item in checks if item["pass"]),
        "cases": checks,
        "inputSha256": {
            "controlSchema": sha256_file(CONTROL_SCHEMA),
            "probeSchema": sha256_file(PROBE_SCHEMA),
            "probeModel": sha256_file(MODEL),
        },
        "checkerSha256": sha256_file(pathlib.Path(__file__).resolve()),
        "limitations": [
            "Only generated local instances are checked; this is not client/server serializer execution.",
            "No Linux server runtime, Windows runtime, sendto size, packet capture, or network behavior is tested.",
            "Schema validity does not establish semantic identity equality or server-cache durability.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if result["status"].startswith("PASS_") else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("PROBE schema crosscheck failed: %s\n" % error)
        sys.exit(1)
