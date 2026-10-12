#!/usr/bin/env python3
"""Validate the non-approved V3-B0 qualification candidate profile."""
from __future__ import print_function

import argparse
import json
import sys
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
DEFAULT_SCHEMA = HERE / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.schema.json"
DEFAULT_PROFILE = HERE / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.json"


def load_json(path):
    def pairs_hook(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key: %s" % key)
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError("non-standard JSON constant: %s" % value)

    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=pairs_hook,
                      parse_constant=reject_constant)


def validate(profile_path=DEFAULT_PROFILE, schema_path=DEFAULT_SCHEMA):
    schema = load_json(schema_path)
    profile = load_json(profile_path)
    jsonschema.Draft202012Validator.check_schema(schema)
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(profile),
                    key=lambda error: list(error.absolute_path))
    messages = ["%s: %s" % ("/".join(str(part) for part in error.absolute_path), error.message)
                for error in errors]
    if profile.get("approved") is not False or profile.get("qualificationGate", {}).get("formalHostRunAllowed") is not False:
        messages.append("candidate must remain explicitly unapproved and formal-run-blocked")
    runtime = profile.get("runtimeBounds", {})
    if (runtime.get("status") == "UNPROVEN" and
            runtime.get("qualificationEligible") is not False):
        messages.append("unproven D/Rmax bounds must not be qualification-eligible")
    fault_ids = [row.get("failureId") for row in profile.get("v2FailureRemediation", [])]
    expected_fault_ids = [
        "OVERSIZED_FINALIZATION_DATAGRAMS",
        "PORT_ONLY_CAPTURE_MISSES_NONINITIAL_FRAGMENTS",
        "HOST_RUNNER_LIFECYCLE_OR_TERMINAL_MARKER_INCOMPLETE",
        "FIXED_SEND_COUNT_CONFUSES_RETRY_WITH_FAULT_INJECTION",
    ]
    if sorted(fault_ids) != sorted(expected_fault_ids):
        messages.append("V2 failure remediation set must be complete and unique")
    if profile.get("transport", {}).get("maxApplicationUdpPayloadBytes") != 1000:
        messages.append("wire payload cap must remain 1000 bytes")
    accounting = profile.get("retryAccounting", {})
    if accounting.get("plannedFaultEventIdentity") != "TRIAL_ID_LOGICAL_OPERATION_ID_MESSAGE_TYPE_DIRECTION_ATTEMPT_REFERENCE":
        messages.append("planned fault events must bind trial, operation, message type, direction, and attempt reference")
    if accounting.get("plannedFaultActivation") != "EXACT_TRIAL_OPERATION_MESSAGE_TYPE_DIRECTION_ATTEMPT_MULTISET":
        messages.append("planned fault activation must preserve full trial/operation/message identity")
    if accounting.get("attemptReferenceMapId") != "RDINP-V3B0-MESSAGE-ATTEMPT-REFERENCE-MAP-V1-20260924":
        messages.append("attempt-reference source mapping must be explicitly version-pinned")
    if accounting.get("attemptReferenceNormalization") != "ATTEMPT_REFERENCE_FROM_PINNED_MESSAGE_TYPE_SCHEMA_FIELD_PRESERVE_RAW_FIELD":
        messages.append("attempt reference must come from the pinned message schema and preserve its raw source field")
    if accounting.get("fixedTotalSendCountGate") is not False:
        messages.append("observed retry accounting must not use a fixed total-send gate")
    if accounting.get("denominatorPolicy") != "RETAIN_EVERY_PREREGISTERED_LOGICAL_OPERATION_INCLUDING_FAIL_CLOSED":
        messages.append("every preregistered operation, including fail-closed rows, must remain in the denominator")
    return profile, messages


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    args = parser.parse_args()
    try:
        profile, errors = validate(args.profile, args.schema)
    except Exception as error:
        print(json.dumps({"valid": False, "errors": [str(error)]}, sort_keys=True))
        return 2
    result = {
        "profileId": profile.get("profileId"),
        "status": profile.get("status"),
        "valid": not errors,
        "errors": errors,
        "formalHostRunAllowed": profile.get("qualificationGate", {}).get("formalHostRunAllowed"),
        "qualificationEligible": profile.get("runtimeBounds", {}).get("qualificationEligible"),
    }
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
