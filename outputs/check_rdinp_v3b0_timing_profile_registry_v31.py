#!/usr/bin/env python3
"""Run the prior synthetic regression subset plus v31 operation-profile tests."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_block_plan_aggregator_v30 as v30
import test_rdinp_v3b0_operation_timing_profile_registry as registry_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v30-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v31-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def current_delta_inputs():
    return {
        "parentSnapshotV30Sha256": PARENT,
        "snapshotGeneratorV30Sha256": ROOT / "check_rdinp_v3b0_block_plan_aggregator_v30.py",
        "snapshotGeneratorV31Sha256": Path(__file__).resolve(),
        "operationTimingInventorySha256": ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json",
        "messageAttemptReferenceMapSha256": ROOT / "rdinp-v3b0-message-attempt-reference-map-v1-20260924.json",
        "preregistrationDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "interfaceDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md",
        "endpointTypedProfileSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json",
        "endpointTypedProfileSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-v2.schema.json",
        "endpointTypedProfileValidatorSha256": ROOT / "validate_rdinp_v3b0_endpoint_typed_timing_profile.py",
        "endpointTypedProfileCheckSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-check-v1-20260924.json",
        "terminalEndpointAuditSha256": ROOT / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.json",
        "terminalEndpointAuditNoteSha256": ROOT / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.md",
        "operationProfileRegistrySha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-v2-20260924.json",
        "operationProfileRegistrySchemaSha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-v2.schema.json",
        "operationProfileRegistryBuilderSha256": ROOT / "build_rdinp_v3b0_operation_timing_profile_registry.py",
        "operationProfileRegistryTestSha256": Path(registry_test_module.__file__).resolve(),
        "operationProfileRegistryDesignNoteSha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-design-note-v1-20260924.md",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v31 snapshot: " + str(output))
    parent = json.loads(PARENT.read_text(encoding="utf-8"))
    if parent.get("valid") is not True or parent.get("version") != "operation-block-plan-aggregation-check-v30":
        raise SystemExit("parent v30 snapshot is missing or invalid")
    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v31 inputs: " + ", ".join(missing))
    registry = json.loads(delta["operationProfileRegistrySha256"].read_text(encoding="utf-8"))
    prereg_sha = sha256_file(delta["preregistrationDraftSha256"])
    if registry["sourceHashes"]["preregistrationDraftSha256"] != prereg_sha:
        raise SystemExit("profile registry does not bind the current preregistration bytes")
    if "MATRIX_FINISH" not in next((line for line in delta["preregistrationDraftSha256"].read_text(encoding="utf-8").splitlines()
                                    if line.startswith("| ordinary |")), ""):
        raise SystemExit("MATRIX_FINISH is absent from the current ordinary profile row")

    test_classes = [
        v30.test_module.PlannedBlockAggregatorTests,
        v30.builder_test_module.RawLedgerBlockBuilderTests,
        v30.candidate_profile_test_module.QualificationCandidateProfileTests,
        v30.attempt_accounting_test_module.AttemptAccountingTests,
        v30.attempt_reference_map_test_module.MessageAttemptReferenceMapTests,
        v30.terminal_endpoint_test_module.StrictA9EndpointArithmeticTests,
        v30.terminal_endpoint_test_module.SourceReconciliationTests,
        v30.endpoint_profile_test_module.EndpointTypedProfileTests,
        registry_test_module.OperationTimingProfileRegistryTests,
    ]
    suite = unittest.TestSuite()
    for test_class in test_classes:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_class))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    snapshot = {
        "study": "RDINP V3-B0 endpoint-typed, per-operation timing registry and planned-block reconciliation candidate",
        "version": "operation-block-plan-aggregation-check-v31",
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
        },
        "inputCount": len(delta),
        "inputs": {name: sha256_file(path) for name, path in delta.items()},
        "registryCoverage": registry["coverageSummary"],
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "scope": "The v30 parent preserves the prior synthetic baseline; this v31 delta binds the current endpoint-typed timing candidate, current preregistration/interface, and exact 12-family candidate RTO/deadline inventory. D/R host bounds and D11 remain unresolved; no formal experiment or qualification is authorized.",
        "runtime": {"pythonVersion": sys.version.split()[0]},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "parent": snapshot["parentSnapshot"]["version"],
                      "deltaInputCount": snapshot["inputCount"], "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
