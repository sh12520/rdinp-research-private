#!/usr/bin/env python3
"""Revalidate v36 and statically cross-check protocol terminal evidence."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_terminal_outcome_crosswalk_v36 as v36
import check_rdinp_v3b0_operation_timing_block_v3_evaluator_v35 as v35
import check_rdinp_v3b0_operation_timing_block_v3_v34 as v34
import check_rdinp_v3b0_timing_feasibility_envelope_v32 as v32
import test_rdinp_v3b0_timing_envelope_exhaustive_v1 as exhaustive_test_module
import test_rdinp_v3b0_operation_timing_block_v3 as block_v3_test_module
import test_rdinp_v3b0_operation_timing_block_v3_evaluator as evaluator_test_module
import test_rdinp_v3b0_failure_terminalization_budget_candidate_v1 as budget_test_module
import test_rdinp_v3b0_terminal_outcome_crosswalk_v2 as crosswalk_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v36-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v37-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_snapshot(path, snapshot_version, expected_inputs):
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if snapshot.get("valid") is not True or snapshot.get("version") != snapshot_version:
        raise SystemExit("ancestor snapshot invalid: " + str(path))
    if set(snapshot.get("inputs", {})) != set(expected_inputs):
        raise SystemExit("ancestor input inventory changed: " + str(path))
    changed = [name for name, source in expected_inputs.items()
               if not source.is_file() or sha256_file(source) != snapshot["inputs"][name]]
    if changed:
        raise SystemExit("ancestor inputs changed in %s: %s" % (path.name, ", ".join(changed)))
    return snapshot


def current_delta_inputs():
    return {
        "parentSnapshotV36Sha256": PARENT,
        "snapshotGeneratorV36Sha256": Path(v36.__file__).resolve(),
        "snapshotGeneratorV37Sha256": Path(__file__).resolve(),
        "terminalOutcomeCrosswalkV2Sha256": ROOT / "rdinp-v3b0-terminal-outcome-evidence-crosswalk-draft-v2-20260924.md",
        "terminalOutcomeCrosswalkTestsSha256": Path(crosswalk_test_module.__file__).resolve(),
        "rdinpProtocolSchemaV1Sha256": ROOT / "6g-rdinp-standard-draft-00" / "rdinp-v1.0.schema.json",
        "rdinpProtocolSpecV1Sha256": ROOT / "6g-rdinp-standard-draft-00" / "draft-rdinp-00.md",
        "v3b0PreregistrationDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "operationTimingContractDraftSha256": ROOT / "rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md",
        "syntheticRetryTimingProfileSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v37 snapshot: " + str(output))
    if not PARENT.is_file():
        raise SystemExit("parent v36 snapshot is missing")

    snapshot36 = verify_snapshot(PARENT, "operation-block-plan-aggregation-check-v36",
                                 v36.current_delta_inputs())
    inputs36 = v36.current_delta_inputs()
    snapshot35_path = inputs36["parentSnapshotV35Sha256"]
    snapshot35 = verify_snapshot(snapshot35_path, "operation-block-plan-aggregation-check-v35",
                                 v35.current_delta_inputs())
    inputs35 = v35.current_delta_inputs()
    snapshot34_path = inputs35["parentSnapshotV34Sha256"]
    snapshot34 = verify_snapshot(snapshot34_path, "operation-block-plan-aggregation-check-v34",
                                 v34.current_delta_inputs())
    v33_path = v34.PARENT
    snapshot33 = json.loads(v33_path.read_text(encoding="utf-8"))
    v34.validate_v33_parent(snapshot33)

    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v37 inputs: " + ", ".join(missing))
    protocol_schema = json.loads(delta["rdinpProtocolSchemaV1Sha256"].read_text(encoding="utf-8"))
    decision_outcomes = protocol_schema["$defs"]["TerminalDecision"]["properties"]["outcome"]["enum"]
    if decision_outcomes != ["REJECTED", "ABORTED", "EXPIRED"]:
        raise SystemExit("RDINP v1 TerminalDecision outcome enum changed")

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
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        budget_test_module.FailureTerminalizationBudgetCandidateTests
    ))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        crosswalk_test_module.TerminalOutcomeCrosswalkTests
    ))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)

    snapshot = {
        "study": "RDINP V3-B0 protocol and local terminal outcome evidence crosswalk",
        "version": "operation-block-plan-aggregation-check-v37",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "parentChain": {
            "v36Sha256": sha256_file(PARENT),
            "v36TestsRun": snapshot36["testsRun"],
            "v35Sha256": sha256_file(snapshot35_path),
            "v35TestsRun": snapshot35["testsRun"],
            "v34Sha256": sha256_file(snapshot34_path),
            "v34TestsRun": snapshot34["testsRun"],
            "v33InputHashesRevalidated": True,
            "ancestorHashesRevalidated": True,
        },
        "inputCount": len(delta),
        "inputs": {name: sha256_file(path) for name, path in delta.items()},
        "protocolCrosswalk": {
            "terminalDecisionOutcomeEnum": decision_outcomes,
            "abortRequestDistinctFromDecision": True,
            "terminateAckBindsDecisionIdAndDigest": True,
            "postCommitBreachMapsToRecoveryRequired": True,
            "protocolDraftBaselineAgreementIsMatchingDurableDecision": True,
            "measurementTerminalDistinctFromWireDecision": True,
        },
        "hostEvidenceQualified": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "scope": "The v36 parent contains endpoint-aware raw-ledger evaluation and a conditional retry-wait budget. This v37 delta audits the existing RDINP v1.0 terminal-decision schema/state rules and clarifies how protocol-level decisions differ from local timing-ledger terminal events. D11, actual failure-path bounds, and formal host qualification remain unresolved.",
        "runtime": {"pythonVersion": sys.version.split()[0]},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": snapshot["valid"],
        "testsRun": snapshot["testsRun"],
        "failureCount": snapshot["failureCount"],
        "ancestorHashesRevalidated": True,
        "inputCount": snapshot["inputCount"],
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
