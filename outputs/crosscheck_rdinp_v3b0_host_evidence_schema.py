#!/usr/bin/env python3
"""Reproducible Draft 2020-12 + semantic cross-check for host evidence fixtures."""
from __future__ import print_function

import argparse
import copy
import hashlib
import json
import runpy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-host-run-evidence.schema.json"
SEMANTIC_CHECKER = ROOT / "verify_rdinp_v3b0_host_evidence_semantics.py"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_validator(schema):
    try:
        import jsonschema as jsonschema_module
        from jsonschema import Draft202012Validator, ValidationError
    except ImportError:
        # Prefer an installed runtime; the workspace-local fallback may include
        # platform-specific wheels that are unavailable on this interpreter.
        sys.path.insert(0, str(ROOT.parent / "work" / "schema_validation"))
        import jsonschema as jsonschema_module
        from jsonschema import Draft202012Validator, ValidationError
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema), ValidationError, str(Path(jsonschema_module.__file__).resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="write a new JSON result; refuses overwrite")
    args = parser.parse_args()

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator, validation_error, validator_module_path = load_validator(schema)
    semantic = runpy.run_path(str(SEMANTIC_CHECKER), run_name="_rdinp_host_evidence_semantic_module")
    success = semantic["make_success_fixture"]()
    failure = semantic["make_failure_fixture"](success)
    validate_evidence = semantic["validate_evidence"]

    counter_mismatch = copy.deepcopy(success)
    counter_mismatch["events"][-1]["receivedByFilter"] = 13
    counter_mismatch["eventChainHead"] = semantic["seal_events"](counter_mismatch["events"])

    cases = []

    def check(name, instance, expect_schema, expect_semantic=None):
        try:
            validator.validate(instance)
            schema_valid = True
            error_keyword = None
        except validation_error as error:
            schema_valid = False
            error_keyword = str(error.validator) if error.validator else error.__class__.__name__
        semantic_valid = None
        semantic_errors = None
        if expect_semantic is not None:
            semantic_result = validate_evidence(instance)
            semantic_valid = semantic_result.get("valid") is True
            semantic_errors = semantic_result.get("errors", [])
        passed = (schema_valid == expect_schema and
                  (expect_semantic is None or semantic_valid == expect_semantic))
        cases.append({
            "case": name,
            "pass": passed,
            "expectedSchemaValid": expect_schema,
            "schemaValid": schema_valid,
            "schemaErrorKeyword": error_keyword,
            "expectedSemanticValid": expect_semantic,
            "semanticValid": semantic_valid,
            "semanticErrors": semantic_errors,
        })

    check("synthetic-success-schema-and-semantics", success, True, True)
    check("synthetic-failure-schema-and-semantics", failure, True, True)
    check("counter-mismatch-schema-valid-semantically-rejected", counter_mismatch, True, False)

    fragment_in_success = copy.deepcopy(success)
    fragment_in_success["events"][-1]["pcapFragmentRecordCount"] = 1
    fragment_in_success["eventChainHead"] = semantic["seal_events"](fragment_in_success["events"])
    check("fragment-record-in-host-success-rejected-by-schema-and-semantics",
          fragment_in_success, False, False)

    port_only_filter = copy.deepcopy(success)
    capture_event = next(event for event in port_only_filter["events"]
                         if event.get("eventType") == "CAPTURE_STARTED")
    capture_event["captureFilter"] = "udp port 46071 or udp port 46072"
    port_only_filter["eventChainHead"] = semantic["seal_events"](port_only_filter["events"])
    check("port-only-filter-rejected-by-schema-and-semantics",
          port_only_filter, False, False)

    wrong_filter_profile = copy.deepcopy(success)
    capture_event = next(event for event in wrong_filter_profile["events"]
                         if event.get("eventType") == "CAPTURE_STARTED")
    capture_event["captureFilterProfile"] = "PORT_ONLY_FILTER"
    wrong_filter_profile["eventChainHead"] = semantic["seal_events"](wrong_filter_profile["events"])
    check("capture-filter-profile-mismatch-rejected-by-schema-and-semantics",
          wrong_filter_profile, False, False)

    argv_filter_mismatch = copy.deepcopy(success)
    capture_event = next(event for event in argv_filter_mismatch["events"]
                         if event.get("eventType") == "CAPTURE_STARTED")
    capture_event["observedTcpdumpArgv"][-1] = "udp port 46071 or udp port 46072"
    argv_filter_mismatch["eventChainHead"] = semantic["seal_events"](argv_filter_mismatch["events"])
    check("observed-tcpdump-argv-filter-mismatch-rejected-semantically",
          argv_filter_mismatch, True, False)

    argv_pid_mismatch = copy.deepcopy(success)
    capture_event = next(event for event in argv_pid_mismatch["events"]
                         if event.get("eventType") == "CAPTURE_STARTED")
    capture_event["tcpdumpArgvPid"] = 1999
    argv_pid_mismatch["eventChainHead"] = semantic["seal_events"](argv_pid_mismatch["events"])
    check("observed-tcpdump-argv-pid-mismatch-rejected-semantically",
          argv_pid_mismatch, True, False)

    for failure_code in ("LOCAL_SCHEDULER_OVERRUN", "OBSERVATION_WINDOW_MISSED"):
        timing_failure = copy.deepcopy(failure)
        timing_failure["events"][-1]["failureCode"] = failure_code
        timing_failure["events"][-1]["reason"] = "synthetic timing-gate failure"
        timing_failure["errors"] = [failure_code]
        timing_failure["eventChainHead"] = semantic["seal_events"](timing_failure["events"])
        check("structured-{}-schema-and-semantics".format(failure_code.lower()),
              timing_failure, True, True)

    client_invalid_success = copy.deepcopy(success)
    client_event = next(event for event in client_invalid_success["events"]
                        if event.get("eventType") == "CLIENT_MATRIX_COMPLETE")
    client_event["clientValid"] = False
    client_event["clientExitCode"] = 1
    client_invalid_success["eventChainHead"] = semantic["seal_events"](client_invalid_success["events"])
    check("client-invalid-timing-cannot-be-host-success", client_invalid_success, True, False)

    negative = copy.deepcopy(success)
    negative["unknownEvidenceProperty"] = True
    check("unknown-top-level-property-rejected-by-schema", negative, False)
    negative = copy.deepcopy(success)
    negative["finishedMonotonicNs"] = "+111"
    check("malformed-decimal-nanoseconds-rejected-by-schema", negative, False)
    negative = copy.deepcopy(success)
    negative["events"][0]["eventType"] = "NOT_A_HOST_EVENT"
    check("unknown-event-type-rejected-by-schema", negative, False)
    unknown_failure_code = copy.deepcopy(failure)
    unknown_failure_code["events"][-1]["failureCode"] = "UNREGISTERED_TIMING_FAILURE"
    unknown_failure_code["errors"] = ["UNREGISTERED_TIMING_FAILURE"]
    unknown_failure_code["eventChainHead"] = semantic["seal_events"](unknown_failure_code["events"])
    check("unregistered-host-failure-code-rejected-by-schema", unknown_failure_code, False)

    failures = [item for item in cases if not item["pass"]]
    result = {
        "status": "PASS_SCHEMA_SEMANTIC_CROSSCHECK" if not failures else "FAIL",
        "scope": "synthetic host-run evidence only; no process, namespace, socket, PCAP or remote runner",
        "draft202012SchemaValid": True,
        "validator": {
            "engine": "jsonschema Draft 2020-12",
            "modulePath": validator_module_path,
        },
        "caseCount": len(cases),
        "passed": sum(1 for item in cases if item["pass"]),
        "schemaPositiveCount": sum(1 for item in cases if item["expectedSchemaValid"]),
        "schemaNegativeCount": sum(1 for item in cases if not item["expectedSchemaValid"]),
        "cases": cases,
        "failures": failures,
        "inputSha256": {
            "schema": sha256_file(SCHEMA),
            "semanticChecker": sha256_file(SEMANTIC_CHECKER),
        },
        "checkerSha256": sha256_file(Path(__file__).resolve()),
        "limitations": [
            "Fixtures are synthetic; they do not demonstrate real PID liveness, tcpdump behavior, cleanup, or fragment capture.",
            "The candidate BPF expression has not been compiled on target tcpdump/libpcap, observed from the running tcpdump argv, or exercised against a fragmented PCAP.",
            "The argv observation fields are only schema/semantic requirements; no live /proc/<pid>/cmdline record is checked by these fixtures.",
            "A schema-valid but semantically inconsistent counter record is rejected, but no production runner record is checked.",
            "The validator is supplied by the selected Python runtime; the checker does not install or modify dependencies.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if not failures else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("host evidence cross-check failed: %s\n" % error)
        sys.exit(1)
