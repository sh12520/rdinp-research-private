#!/usr/bin/env python3
"""Validate the frozen V3-B0 wire-bound instances against Draft 2020-12.

This local research checker needs jsonschema==4.26.0 (which brings the
``referencing`` package). It verifies vector integrity, schema validity,
positive instances, and two negative mutations per instance. It is not a
runtime endpoint, UDP, Linux-server, or qualification test.
"""
from __future__ import print_function

import argparse
import hashlib
import importlib.metadata
import json
import pathlib
import platform
import runpy
import sys

from jsonschema import Draft202012Validator, ValidationError
from referencing import Registry, Resource


ROOT = pathlib.Path(__file__).resolve().parent
CALCULATOR = ROOT / "rdinp-v3b0-clock-qualification-v3-wire-size-estimates.py"
LEDGER = ROOT / "rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json"
VECTORS = ROOT / "rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v2-20260923.json"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_BASE = "https://rdinp.local/schemas/"


def read_json(path):
    with open(str(path), "r", encoding="utf-8") as source:
        return json.load(source)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def reject(validator, instance):
    try:
        validator.validate(instance)
    except ValidationError:
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors", help="optional vector file; defaults to the latest draft snapshot")
    parser.add_argument("--output", help="optional new report path; refuses overwrite")
    args = parser.parse_args()
    vectors_path = pathlib.Path(args.vectors) if args.vectors else VECTORS

    calculator = runpy.run_path(str(CALCULATOR))
    vectors = read_json(vectors_path)
    ledger = read_json(LEDGER)
    expected_inputs = vectors["inputSha256"]
    current_inputs = {
        "calculator": sha256_file(CALCULATOR),
        "ledger": sha256_file(LEDGER),
        "schemas": dict((name, sha256_file(ROOT / name))
                        for name in calculator["SCHEMA_NAMES"]),
    }
    if expected_inputs != current_inputs:
        raise ValueError("vector input hashes do not match current calculator/ledger/schemas")

    resources = []
    schemas = {}
    for name in calculator["SCHEMA_NAMES"]:
        document = read_json(ROOT / name)
        Draft202012Validator.check_schema(document)
        document["$id"] = SCHEMA_BASE + name
        schemas[name] = document
        resources.append((SCHEMA_BASE + name, Resource.from_contents(document)))
    registry = Registry().with_resources(resources)
    ledger_by_type = dict((entry["type"], entry["maxBytes"])
                          for entry in ledger["messages"])
    maxima = {}
    valid_count = 0
    unknown_rejected = 0
    missing_type_rejected = 0
    validators = {}
    for item in vectors["instances"]:
        message_type = item["type"]
        payload = canonical_bytes(item["message"])
        if payload.decode("utf-8") != item["expectedCanonicalUtf8"]:
            raise ValueError(message_type + ": canonical JSON mismatch")
        if len(payload) != item["expectedByteLength"]:
            raise ValueError(message_type + ": byte-length mismatch")
        if hashlib.sha256(payload).hexdigest() != item["expectedSha256"]:
            raise ValueError(message_type + ": SHA-256 mismatch")
        if len(payload) > vectors["udpPayloadCapBytes"]:
            raise ValueError(message_type + ": UDP payload cap exceeded")
        if any(byte > 0x7f for byte in bytearray(payload)):
            raise ValueError(message_type + ": non-ASCII wire byte")

        if message_type in calculator["CONTROL_TYPES"]:
            reference = SCHEMA_BASE + calculator["CONTROL_NAME"]
        else:
            source = calculator["ROOT_SCHEMA_FOR_TYPE"][message_type]
            filename, marker, fragment = source.partition("#")
            reference = SCHEMA_BASE + filename + (("#" + fragment) if marker else "")
        schema = {"$schema": DRAFT_2020_12, "$ref": reference}
        validator = Draft202012Validator(schema, registry=registry)
        validators[message_type] = validator
        validator.validate(item["message"])
        valid_count += 1

        with_unknown = dict(item["message"])
        with_unknown["__unknown_probe"] = True
        if not reject(validator, with_unknown):
            raise ValueError(message_type + ": unknown property was accepted")
        unknown_rejected += 1

        without_type = dict(item["message"])
        without_type.pop("type", None)
        if not reject(validator, without_type):
            raise ValueError(message_type + ": missing type was accepted")
        missing_type_rejected += 1

        maxima[message_type] = max(maxima.get(message_type, 0), len(payload))

    lifecycle_issue = calculator["candidate"]("B0_LIFECYCLE_OBSERVE")
    lifecycle_issue["observationId"] = "ISSUE"
    if not reject(validators["B0_LIFECYCLE_OBSERVE"], lifecycle_issue):
        raise ValueError("ISSUE checkpoint was accepted as a lifecycle RPC")

    trial_finish = calculator["candidate"]("B0_TRIAL_FINISH")
    validators["B0_TRIAL_FINISH"].validate(trial_finish)
    if trial_finish["observationIds"] != ["ISSUE", "MID", "PRE_EXPIRY", "POST_EXPIRY"]:
        raise ValueError("trial finish does not retain the four ordered age checkpoints")

    accepted_finish_ack = calculator["candidate"]("B0_TRIAL_FINISH_ACK", True)
    validators["B0_TRIAL_FINISH_ACK"].validate(accepted_finish_ack)
    too_many_lifecycle_evaluations = dict(accepted_finish_ack)
    too_many_lifecycle_evaluations["observedLifecycleEvaluations"] = 4
    if not reject(validators["B0_TRIAL_FINISH_ACK"], too_many_lifecycle_evaluations):
        raise ValueError("four lifecycle RPC evaluations were accepted; ISSUE must be separate")

    if len(vectors["instances"]) != 35 or len(maxima) != 24:
        raise ValueError("unexpected vector instance/type count")
    if maxima != ledger_by_type:
        raise ValueError("computed per-type maxima differ from the wire-size ledger")

    report = {
        "status": "PASS_DRAFT_2020_12_POSITIVE_AND_NEGATIVE",
        "scope": "local fixed maximum-field wire vectors; not endpoint or qualification evidence",
        "pythonVersion": platform.python_version(),
        "jsonschemaVersion": importlib.metadata.version("jsonschema"),
        "schemaDialect": "Draft 2020-12",
        "validatorSha256": sha256_file(pathlib.Path(__file__).resolve()),
        "schemaCount": len(schemas),
        "messageTypeCount": len(maxima),
        "validInstances": valid_count,
        "unknownPropertyRejected": unknown_rejected,
        "missingTypeRejected": missing_type_rejected,
        "issueAsLifecycleRpcRejected": True,
        "activationIssueCheckpointInTrialFinishAccepted": True,
        "fourLifecycleEvaluationsRejected": True,
        "udpPayloadCapBytes": vectors["udpPayloadCapBytes"],
        "maxObservedBytes": max(maxima.values()),
        "maxObservedTypes": sorted(name for name, size in maxima.items()
                                    if size == max(maxima.values())),
        "vectorsSha256": sha256_file(vectors_path),
        "ledgerSha256": sha256_file(LEDGER),
        "calculatorSha256": sha256_file(CALCULATOR),
        "schemaSha256": current_inputs["schemas"],
        "limitations": [
            "The vectors are generated from draft schema bounds; they are not all legal messages.",
            "No Linux server runtime, production endpoint, UDP sendto call, or network path was exercised.",
            "The 1000-byte cap is checked against the canonical UDP payload, not an IP packet or MTU.",
        ],
    }
    rendered = json.dumps(report, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("wire-bound schema validation failed: %s\n" % error)
        sys.exit(1)
