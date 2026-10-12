#!/usr/bin/env python3
"""Revalidate v35 and test the terminal-outcome crosswalk/budget worksheet."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_operation_timing_block_v3_evaluator_v35 as v35
import check_rdinp_v3b0_operation_timing_block_v3_v34 as v34
import check_rdinp_v3b0_timing_feasibility_envelope_v32 as v32
import test_rdinp_v3b0_timing_envelope_exhaustive_v1 as exhaustive_test_module
import test_rdinp_v3b0_operation_timing_block_v3 as block_v3_test_module
import test_rdinp_v3b0_operation_timing_block_v3_evaluator as evaluator_test_module
import test_rdinp_v3b0_failure_terminalization_budget_candidate_v1 as budget_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v35-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v36-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def current_delta_inputs():
    return {
        "parentSnapshotV35Sha256": PARENT,
        "snapshotGeneratorV35Sha256": Path(v35.__file__).resolve(),
        "snapshotGeneratorV36Sha256": Path(__file__).resolve(),
        "terminalOutcomeCrosswalkSha256": ROOT / "rdinp-v3b0-terminal-outcome-evidence-crosswalk-draft-v1-20260924.md",
        "failureBudgetCalculatorSha256": ROOT / "analyze_rdinp_v3b0_failure_terminalization_budget_candidate_v1.py",
        "failureBudgetTestsSha256": Path(budget_test_module.__file__).resolve(),
        "failureBudgetOutputSha256": ROOT / "rdinp-v3b0-failure-terminalization-budget-candidate-v1-20260924.json",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v36 snapshot: " + str(output))
    if not PARENT.is_file():
        raise SystemExit("parent v35 snapshot is missing")
    parent = json.loads(PARENT.read_text(encoding="utf-8"))
    expected_parent_inputs = v35.current_delta_inputs()
    if (parent.get("valid") is not True or
            parent.get("version") != "operation-block-plan-aggregation-check-v35"):
        raise SystemExit("parent v35 snapshot is missing or invalid")
    if set(parent.get("inputs", {})) != set(expected_parent_inputs):
        raise SystemExit("parent v35 input inventory differs from its snapshot generator")
    changed_parent_inputs = [name for name, path in expected_parent_inputs.items()
                             if not path.is_file() or sha256_file(path) != parent["inputs"][name]]
    if changed_parent_inputs:
        raise SystemExit("parent v35 inputs changed: " + ", ".join(changed_parent_inputs))
    snapshot34_path = expected_parent_inputs["parentSnapshotV34Sha256"]
    snapshot34 = json.loads(snapshot34_path.read_text(encoding="utf-8"))
    if (snapshot34.get("valid") is not True or
            snapshot34.get("version") != "operation-block-plan-aggregation-check-v34"):
        raise SystemExit("ancestor v34 snapshot is missing or invalid")
    expected34_inputs = v34.current_delta_inputs()
    if set(snapshot34.get("inputs", {})) != set(expected34_inputs):
        raise SystemExit("parent v34 input inventory differs from its snapshot generator")
    changed34_inputs = [name for name, path in expected34_inputs.items()
                        if not path.is_file() or sha256_file(path) != snapshot34["inputs"][name]]
    if changed34_inputs:
        raise SystemExit("parent v34 inputs changed: " + ", ".join(changed34_inputs))
    v33_snapshot = json.loads(v34.PARENT.read_text(encoding="utf-8"))
    v34.validate_v33_parent(v33_snapshot)
    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v36 inputs: " + ", ".join(missing))

    budget = json.loads(delta["failureBudgetOutputSha256"].read_text(encoding="utf-8"))
    if budget.get("claimBoundary", {}).get("notEvidenceOfDeterministicTermination") is not True:
        raise SystemExit("failure budget candidate improperly promotes its arithmetic")
    if budget.get("claimBoundary", {}).get("formalHostRunAllowed") is not False:
        raise SystemExit("failure budget candidate improperly enables a formal host run")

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
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)

    snapshot = {
        "study": "RDINP V3-B0 terminal outcome evidence and failure budget candidates",
        "version": "operation-block-plan-aggregation-check-v36",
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
            "v35InputsRevalidated": True,
            "v34AndV33AncestorsRevalidated": True,
        },
        "inputCount": len(delta),
        "inputs": {name: sha256_file(path) for name, path in delta.items()},
        "terminalOutcomeCrosswalk": {
            "distinguishesLocalMeasurementTerminalFromProtocolDecision": True,
            "abortRequestIsNonterminal": True,
            "unconfirmedPeerOutcomeIsNotAgreement": True,
            "postCommitBreachPreservesCommitAndRequiresRecovery": True,
            "normativeProtocolAmendment": False,
        },
        "failureBudgetCandidate": {
            "profileClass": budget["profileClass"],
            "rAuthoritativeRejectRetryWaitOnlyNs": budget["cases"]["R_AUTHORITATIVE_REJECT"]["retryWaitAndDispatchComponentNs"],
            "abortThenTerminateRetryWaitOnlyNs": budget["cases"]["I_ABORT_THEN_R_TERMINATE"]["retryWaitAndDispatchComponentNs"],
            "unknownNetworkAndExecutionTermsRemainOpen": True,
            "hostQualified": False,
        },
        "openItems": [
            "D11 protocol-completion endpoint unresolved",
            "failure-terminalization execution and one-way delivery bounds missing",
            "no globally shared/cross-host deadline mapping established",
            "no protocol amendment approved",
            "no formal host evidence or qualification",
        ],
        "hostEvidenceQualified": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "scope": "The v35 parent covers the synthetic raw-ledger evaluator. This v36 delta crosswalks local measurement terminals against protocol terminal decisions and calculates only retry-wait/dispatch portions for candidate failure paths. Unknown processing/network terms remain explicit; neither the crosswalk nor the conditional arithmetic establishes deterministic rejection or bilateral agreement.",
        "runtime": {"pythonVersion": sys.version.split()[0]},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": snapshot["valid"],
        "testsRun": snapshot["testsRun"],
        "failureCount": snapshot["failureCount"],
        "parent": parent["version"],
        "deltaInputCount": snapshot["inputCount"],
        "ancestorHashesRevalidated": True,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
