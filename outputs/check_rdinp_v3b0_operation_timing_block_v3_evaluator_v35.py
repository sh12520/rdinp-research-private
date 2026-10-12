#!/usr/bin/env python3
"""Revalidate v34 and test raw-ledger endpoint/failure-terminal evaluation."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_operation_timing_block_v3_v34 as v34
import check_rdinp_v3b0_timing_feasibility_envelope_v32 as v32
import test_rdinp_v3b0_timing_envelope_exhaustive_v1 as exhaustive_test_module
import test_rdinp_v3b0_operation_timing_block_v3 as block_v3_test_module
import test_rdinp_v3b0_operation_timing_block_v3_evaluator as evaluator_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v34-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v35-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def current_delta_inputs():
    return {
        "parentSnapshotV34Sha256": PARENT,
        "snapshotGeneratorV34Sha256": Path(v34.__file__).resolve(),
        "snapshotGeneratorV35Sha256": Path(__file__).resolve(),
        "rawLedgerEvaluatorSha256": ROOT / "evaluate_rdinp_v3b0_operation_timing_block_v3.py",
        "rawLedgerEvaluatorTestsSha256": Path(evaluator_test_module.__file__).resolve(),
        "rawLedgerReducerSha256": ROOT / "reduce_rdinp_v3b0_operation_timing_ledger.py",
        "rawLedgerVerifierSha256": ROOT / "verify_rdinp_v3b0_timing_event_ledger.py",
        "rawLedgerEventSchemaSha256": ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json",
        "blockEvidenceV3SchemaSha256": ROOT / "rdinp-v3b0-operation-timing-block-evidence-v3.schema.json",
        "evaluatorDesignNoteSha256": ROOT / "rdinp-v3b0-operation-timing-block-v3-raw-ledger-evaluator-note-v1-20260924.md",
    }


def revalidate_parent(snapshot, expected):
    if snapshot.get("valid") is not True or snapshot.get("version") != "operation-block-plan-aggregation-check-v34":
        raise SystemExit("parent v34 snapshot is missing or invalid")
    if set(snapshot.get("inputs", {})) != set(expected):
        raise SystemExit("parent v34 input inventory differs from its snapshot generator")
    changed = [name for name, path in expected.items()
               if not path.is_file() or sha256_file(path) != snapshot["inputs"][name]]
    if changed:
        raise SystemExit("parent v34 inputs changed: " + ", ".join(changed))
    parent33_path = expected["parentSnapshotV33Sha256"]
    parent33 = json.loads(parent33_path.read_text(encoding="utf-8"))
    v34.validate_v33_parent(parent33)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v35 snapshot: " + str(output))
    if not PARENT.is_file():
        raise SystemExit("parent v34 snapshot is missing")

    parent = json.loads(PARENT.read_text(encoding="utf-8"))
    revalidate_parent(parent, v34.current_delta_inputs())
    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v35 inputs: " + ", ".join(missing))

    suite = unittest.TestSuite()
    for test_class in v32.test_classes():
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_class))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        exhaustive_test_module.ExhaustiveStrictIntegerEnvelopeOracleTests
    ))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        block_v3_test_module.EndpointAwareTimingBlockSchemaTests
    ))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        evaluator_test_module.EndpointAwareBlockV3EvaluatorTests
    ))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)

    snapshot = {
        "study": "RDINP V3-B0 endpoint-aware timing block raw-ledger evaluator candidate",
        "version": "operation-block-plan-aggregation-check-v35",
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
            "v33AncestorInputsRevalidated": True,
        },
        "inputCount": len(delta),
        "inputs": {name: sha256_file(path) for name, path in delta.items()},
        "rawLedgerEvaluator": {
            "terminalEventAndOperationDeadlineRecomputedFromRawLedger": True,
            "separateTerminalOutcomeDeadlineGate": True,
            "failedOperationCannotPassSuccessfulResponseLatency": True,
            "syntheticBoundaryCases": ["before deadline", "at deadline", "after deadline"],
        },
        "openItems": [
            "D11 protocol-completion endpoint unresolved",
            "failure/refusal delivery and peer agreement not established",
            "failure-terminalization worst-case execution-time reserve not registered or measured",
            "manifest/preregistration authorization and cross-endpoint raw-byte join absent",
            "no formal host evidence or qualification",
        ],
        "hostEvidenceQualified": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "scope": "The v34 parent preserves the A=9 integer envelope and endpoint-aware block schema. This v35 delta adds a synthetic raw-initiator-ledger evaluator that checks terminal references and immutable operation deadlines, with a separate observation-only deadline gate for both COMPLETED and FAILED outcomes. It does not establish refusal delivery, bounded failure execution, D11, cross-endpoint agreement, or host qualification.",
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
