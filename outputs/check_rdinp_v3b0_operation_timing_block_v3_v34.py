#!/usr/bin/env python3
"""Revalidate v33 math and test the endpoint-aware evidence-block schema."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_timing_feasibility_envelope_v32 as v32
import test_rdinp_v3b0_timing_envelope_exhaustive_v1 as exhaustive_test_module
import test_rdinp_v3b0_operation_timing_block_v3 as block_v3_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v33-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v34-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def v33_parent_input_paths():
    return {
        "parentSnapshotV32Sha256": ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v32-20260924.json",
        "snapshotGeneratorV32Sha256": ROOT / "check_rdinp_v3b0_timing_feasibility_envelope_v32.py",
        "snapshotGeneratorV33Sha256": ROOT / "check_rdinp_v3b0_timing_envelope_exhaustive_v33.py",
        "exhaustiveTimingOracleTestSha256": ROOT / "test_rdinp_v3b0_timing_envelope_exhaustive_v1.py",
        "timingEnvelopeCalculatorSha256": ROOT / "analyze_rdinp_v3b0_timing_feasibility_envelope.py",
        "timingEnvelopeTestsSha256": ROOT / "test_rdinp_v3b0_timing_feasibility_envelope.py",
        "timingEnvelopeOutputSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-timing-feasibility-envelope-v1-20260924.json",
        "timingEnvelopeDesignNoteSha256": ROOT / "rdinp-v3b0-timing-feasibility-envelope-design-note-v1-20260924.md",
        "operationTimingProfileRegistrySha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-v2-20260924.json",
        "operationTimingProfileRegistrySchemaSha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-v2.schema.json",
        "preregistrationDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "interfaceDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md",
        "terminalEndpointAuditSha256": ROOT / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.json",
    }


def current_delta_inputs():
    return {
        "parentSnapshotV33Sha256": PARENT,
        "snapshotGeneratorV33Sha256": ROOT / "check_rdinp_v3b0_timing_envelope_exhaustive_v33.py",
        "snapshotGeneratorV34Sha256": Path(__file__).resolve(),
        "terminalEndpointAuditSha256": ROOT / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.json",
        "endpointTypedTimingProfileSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-v2.schema.json",
        "endpointTypedTimingProfileSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json",
        "rawTimingEventSchemaSha256": ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json",
        "rawTimingEventContractSha256": ROOT / "rdinp-v3b0-operation-timing-ledger-event-contract-draft-v1-20260924.md",
        "blockEvidenceSchemaV2Sha256": ROOT / "rdinp-v3b0-operation-timing-block-evidence.schema.json",
        "blockEvidenceContractV2Sha256": ROOT / "rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md",
        "blockEvidenceSchemaV3Sha256": ROOT / "rdinp-v3b0-operation-timing-block-evidence-v3.schema.json",
        "blockEvidenceV3TestsSha256": Path(block_v3_test_module.__file__).resolve(),
        "blockEvidenceV3DesignNoteSha256": ROOT / "rdinp-v3b0-operation-timing-block-evidence-v3-design-note-v1-20260924.md",
        "preregistrationDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "interfaceDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md",
    }


def validate_v33_parent(parent):
    expected = v33_parent_input_paths()
    if set(parent.get("inputs", {})) != set(expected):
        raise SystemExit("v33 parent input inventory differs from the recorded snapshot")
    mismatches = []
    for name, path in expected.items():
        if not path.is_file() or sha256_file(path) != parent["inputs"][name]:
            mismatches.append(name)
    if mismatches:
        raise SystemExit("v33 parent inputs changed: " + ", ".join(mismatches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v34 snapshot: " + str(output))
    if not PARENT.is_file():
        raise SystemExit("parent v33 snapshot is missing")
    parent = json.loads(PARENT.read_text(encoding="utf-8"))
    if parent.get("valid") is not True or parent.get("version") != "operation-block-plan-aggregation-check-v33":
        raise SystemExit("parent v33 snapshot is missing or invalid")
    validate_v33_parent(parent)

    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v34 inputs: " + ", ".join(missing))
    schema = json.loads(delta["blockEvidenceSchemaV3Sha256"].read_text(encoding="utf-8"))
    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        raise SystemExit("v3 block schema is not Draft 2020-12")
    if schema.get("properties", {}).get("protocolCompletionEndpoint", {}).get("enum") != [
            "UNRESOLVED_D11", "SEMANTIC_DECISION", "TERMINAL_LATCH"]:
        raise SystemExit("v3 schema does not preserve the unresolved/L1/L2 endpoint choices")

    suite = unittest.TestSuite()
    for test_class in v32.test_classes():
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_class))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        exhaustive_test_module.ExhaustiveStrictIntegerEnvelopeOracleTests
    ))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        block_v3_test_module.EndpointAwareTimingBlockSchemaTests
    ))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)

    snapshot = {
        "study": "RDINP V3-B0 endpoint-aware operation timing evidence block schema candidate",
        "version": "operation-block-plan-aggregation-check-v34",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "parentSnapshot": {
            "version": parent["version"],
            "sha256": sha256_file(PARENT),
            "testsRun": parent["testsRun"],
            "inputCount": len(parent["inputs"]),
            "historicalSnapshotPreserved": True,
            "parentInputHashesRevalidated": True,
        },
        "inputCount": len(delta),
        "inputs": {name: sha256_file(path) for name, path in delta.items()},
        "endpointAwareBlockSchema": {
            "version": schema["properties"]["recordVersion"]["const"],
            "endpointChoices": schema["properties"]["protocolCompletionEndpoint"]["enum"],
            "terminalEventReferenceRequired": "terminalEvent" in schema["required"],
            "terminalStateSingleSource": "terminalState" not in schema["properties"],
            "schemaOnly": True,
        },
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "scope": "The v33 parent preserves the independent integer deadline oracle and conditional A=9 envelope. This v34 delta adds a closed evidence-block shape capable of preserving semantic-decision and OPERATION_TERMINAL evidence with L1/L2/unresolved endpoint labels. D11 remains unresolved; no raw-byte semantic join, endpoint decision, protocol freeze, host measurement, or qualification is claimed.",
        "runtime": {"pythonVersion": sys.version.split()[0]},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": snapshot["valid"],
        "testsRun": snapshot["testsRun"],
        "failureCount": snapshot["failureCount"],
        "parent": snapshot["parentSnapshot"]["version"],
        "deltaInputCount": snapshot["inputCount"],
        "parentInputHashesRevalidated": True,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
