#!/usr/bin/env python3
"""Validate collision-terminal message candidates against in-memory schemas only.

The current draft schemas remain untouched. The candidate adds a reason enum in
memory for B0_TRIAL_FINISH_ACK and defines a closed B0_PROBE_REJECT shape solely
for feasibility testing. This is not a frozen protocol or endpoint test.
"""
from __future__ import print_function

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource


ROOT = Path(__file__).resolve().parent
CONTROL_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"
COMPLETION_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json"
FINISH_ACK_CANDIDATE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-trial-finish-collision-ack-candidate.schema.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-collision-candidate-schema-check-v2-20260923.json"
COLLISION_REASON = "PROBE_ATTEMPT_CONTENT_COLLISION"
PAYLOAD_CAP = 1000


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(path.read_bytes())


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def add_case(rows, name, passed, expected, actual):
    rows.append({"case": name, "passed": bool(passed),
                 "expected": expected, "actual": actual})


def candidate_probe_reject_schema():
    token64 = {
        "type": "string", "minLength": 1, "maxLength": 64,
        "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$",
    }
    digest = {"type": "string", "minLength": 64, "maxLength": 64,
              "pattern": "^[0-9a-f]{64}$"}
    fixed_hex64 = {"type": "string", "minLength": 64, "maxLength": 64,
                   "pattern": "^[0-9a-f]{64}$"}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:rdinp:candidate:B0_PROBE_REJECT:v1",
        "title": "Non-binding candidate B0_PROBE_REJECT",
        "type": "object",
        "properties": {
            "protocol": {"const": "6G-RDINP"},
            "version": {"const": "v3b0q-qualification-v3"},
            "type": {"const": "B0_PROBE_REJECT"},
            "studyRunId": copy.deepcopy(token64),
            "attemptOrdinal": {"type": "integer", "minimum": 1, "maximum": 3},
            "trialId": copy.deepcopy(token64),
            "probeId": copy.deepcopy(token64),
            "challengeNonce": copy.deepcopy(fixed_hex64),
            "clientBootId": copy.deepcopy(fixed_hex64),
            "serverBootId": copy.deepcopy(fixed_hex64),
            "sequence": {"type": "integer", "minimum": 1, "maximum": 25},
            "responseToAttempt": {"type": "integer", "minimum": 1, "maximum": 9},
            "conflictingRequestPayloadSha256": copy.deepcopy(digest),
            "cachedRequestPayloadSha256": copy.deepcopy(digest),
            "reason": {"const": COLLISION_REASON},
        },
        "required": [
            "protocol", "version", "type", "studyRunId", "attemptOrdinal",
            "trialId", "probeId", "challengeNonce", "clientBootId", "serverBootId",
            "sequence", "responseToAttempt", "conflictingRequestPayloadSha256",
            "cachedRequestPayloadSha256", "reason",
        ],
        "additionalProperties": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new result file; existing files are never overwritten")
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)

    control = json.loads(CONTROL_PATH.read_text(encoding="utf-8"))
    completion = json.loads(COMPLETION_PATH.read_text(encoding="utf-8"))
    control_uri = CONTROL_PATH.resolve().as_uri()
    completion["$id"] = COMPLETION_PATH.resolve().as_uri()
    control["$id"] = control_uri

    ack = {
        "accepted": False,
        "observedLifecycleEvaluations": 3,
        "observedProbeAttempts": 225,
        "protocol": "6G-RDINP",
        "reason": COLLISION_REASON,
        "responseToAttempt": 9,
        "trialFinishRequestId": "a" * 64,
        "type": "B0_TRIAL_FINISH_ACK",
        "version": "v3b0q-qualification-v3",
    }
    current_registry = Registry().with_resource(control_uri, Resource.from_contents(control))
    current_errors = list(Draft202012Validator(completion, registry=current_registry).iter_errors(ack))

    candidate_control = copy.deepcopy(control)
    for enum_name in ("reasonCode", "rejectionReason"):
        candidate_control["$defs"][enum_name]["enum"].append(COLLISION_REASON)
    candidate_registry = Registry().with_resource(
        control_uri, Resource.from_contents(candidate_control)
    )
    candidate_ack_errors = list(
        Draft202012Validator(completion, registry=candidate_registry).iter_errors(ack)
    )
    finish_ack_candidate = json.loads(FINISH_ACK_CANDIDATE_PATH.read_text(encoding="utf-8"))
    finish_ack_schema_valid = True
    finish_ack_schema_error = None
    try:
        Draft202012Validator.check_schema(finish_ack_candidate)
    except Exception as exc:
        finish_ack_schema_valid = False
        finish_ack_schema_error = str(exc)
    finish_ack_candidate_validator = Draft202012Validator(finish_ack_candidate)
    finish_ack_candidate_errors = list(finish_ack_candidate_validator.iter_errors(ack))

    reject = {
        "attemptOrdinal": 3,
        "cachedRequestPayloadSha256": "2" * 64,
        "challengeNonce": "d" * 64,
        "clientBootId": "e" * 64,
        "conflictingRequestPayloadSha256": "1" * 64,
        "probeId": "c" * 64,
        "protocol": "6G-RDINP",
        "reason": COLLISION_REASON,
        "responseToAttempt": 9,
        "sequence": 25,
        "serverBootId": "f" * 64,
        "studyRunId": "a" * 64,
        "trialId": "b" * 64,
        "type": "B0_PROBE_REJECT",
        "version": "v3b0q-qualification-v3",
    }
    reject_schema = candidate_probe_reject_schema()
    reject_validator = Draft202012Validator(reject_schema)
    reject_errors = list(reject_validator.iter_errors(reject))

    cases = []
    current_paths = [list(error.absolute_path) for error in current_errors]
    add_case(cases, "current_completion_schema_rejects_unregistered_collision_reason",
             bool(current_errors), "at least one validation error", len(current_errors))
    add_case(cases, "in_memory_reason_extension_accepts_trial_finish_ack",
             not candidate_ack_errors, "0 validation errors", len(candidate_ack_errors))
    add_case(cases, "standalone_candidate_finish_ack_schema_is_valid_draft202012",
             finish_ack_schema_valid, "valid Draft 2020-12 schema",
             finish_ack_schema_error if finish_ack_schema_error else "valid")
    add_case(cases, "standalone_candidate_finish_ack_schema_accepts_collision_terminal",
             not finish_ack_candidate_errors, "0 validation errors", len(finish_ack_candidate_errors))
    add_case(cases, "closed_candidate_probe_reject_accepts_maximum_identity_instance",
             not reject_errors, "0 validation errors", len(reject_errors))

    finish_ack_negative_cases = []
    for label, mutate in (
        ("accepted-true", lambda m: m.update({"accepted": True})),
        ("wrong-reason", lambda m: m.update({"reason": "INVALID_IDENTITY"})),
        ("unknown-property", lambda m: m.update({"unexpected": 1})),
        ("attempt-out-of-range", lambda m: m.update({"responseToAttempt": 10})),
    ):
        bad = copy.deepcopy(ack)
        mutate(bad)
        errors = list(finish_ack_candidate_validator.iter_errors(bad))
        finish_ack_negative_cases.append({"name": label, "rejected": bool(errors),
                                          "errorCount": len(errors)})
        add_case(cases, "finish_ack_negative_" + label, bool(errors),
                 "schema rejection", len(errors))

    negative_cases = []
    for label, mutate in (
        ("unknown-property", lambda m: m.update({"unexpected": 1})),
        ("attempt-out-of-range", lambda m: m.update({"responseToAttempt": 10})),
        ("sequence-out-of-range", lambda m: m.update({"sequence": 26})),
        ("malformed-conflict-digest", lambda m: m.update({"conflictingRequestPayloadSha256": "z" * 64})),
        ("wrong-reason", lambda m: m.update({"reason": "INVALID_IDENTITY"})),
    ):
        bad = copy.deepcopy(reject)
        mutate(bad)
        errors = list(reject_validator.iter_errors(bad))
        negative_cases.append({"name": label, "rejected": bool(errors),
                               "errorCount": len(errors)})
        add_case(cases, "probe_reject_negative_" + label, bool(errors),
                 "schema rejection", len(errors))

    ack_size = len(canonical_bytes(ack))
    reject_size = len(canonical_bytes(reject))
    add_case(cases, "candidate_ack_within_existing_wire_bound", ack_size <= 324,
             "<=324 bytes", ack_size)
    add_case(cases, "candidate_probe_reject_within_udp_payload_cap", reject_size <= PAYLOAD_CAP,
             "<=1000 bytes", reject_size)

    result = {
        "study": "RDINP V3-B0.1 collision terminal candidate Schema validation",
        "version": "collision-candidate-schema-check-v3",
        "status": "NON_BINDING_CANDIDATE_SCHEMAS_ONLY_NOT_FROZEN",
        "valid": all(row["passed"] for row in cases),
        "passedCases": sum(1 for row in cases if row["passed"]),
        "caseCount": len(cases),
        "selectedOption": None,
        "productionSchemasModified": False,
        "endpointOrNetworkTested": False,
        "schemaEngine": "jsonschema Draft 2020-12",
        "currentTrialFinishAckCandidateBytes": ack_size,
        "standaloneCandidateTrialFinishAckSchemaValidDraft202012": finish_ack_schema_valid,
        "standaloneCandidateTrialFinishAckSchemaError": finish_ack_schema_error,
        "standaloneCandidateTrialFinishAckSchemaSha256": sha256_file(FINISH_ACK_CANDIDATE_PATH),
        "standaloneCandidateTrialFinishAckNegativeCases": finish_ack_negative_cases,
        "currentB0ProbeRejectCandidateBytes": reject_size,
        "udpPayloadCapBytes": PAYLOAD_CAP,
        "currentSchemaExpectedRejectionPaths": current_paths,
        "negativeProbeRejectCases": negative_cases,
        "checks": cases,
        "inputs": {
            CONTROL_PATH.name: sha256_file(CONTROL_PATH),
            COMPLETION_PATH.name: sha256_file(COMPLETION_PATH),
        },
        "scope": [
            "The existing completion schema is intentionally expected to reject the unregistered collision reason.",
            "The ACK positive case extends shared reason enums only in memory.",
            "A separate closed standalone B0_TRIAL_FINISH_ACK candidate schema validates the recommended collision-terminal shape; it is not included in the production completion schema.",
            "B0_PROBE_REJECT uses a closed candidate schema defined in this checker; it is not present in production drafts.",
            "No endpoint, CJSON implementation in another language, UDP runtime, server, Windows client, or network was tested.",
        ],
    }
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": result["valid"], "passedCases": result["passedCases"],
                      "caseCount": result["caseCount"], "ackBytes": ack_size,
                      "probeRejectBytes": reject_size, "productionSchemasModified": False,
                      "finishAckSchemaSha256": sha256_file(FINISH_ACK_CANDIDATE_PATH),
                      "result": str(output)}, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
