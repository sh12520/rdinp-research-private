#!/usr/bin/env python3
"""Create a content-bound synthetic regression snapshot for V3-B0 v30."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

try:
    from importlib import metadata as package_metadata
except ImportError:
    package_metadata = None

import jsonschema

import test_rdinp_v3b0_block_plan_aggregator as test_module
import test_rdinp_v3b0_block_builder as builder_test_module
import test_rdinp_v3b0_qualification_candidate_profile as candidate_profile_test_module
import test_rdinp_v3b0_attempt_accounting as attempt_accounting_test_module
import test_rdinp_v3b0_message_attempt_reference_map as attempt_reference_map_test_module
import test_rdinp_v3b0_terminal_latch_timing_endpoint as terminal_endpoint_test_module
import test_rdinp_v3b0_endpoint_typed_timing_profile as endpoint_profile_test_module


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v30-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suites = [
        test_module.PlannedBlockAggregatorTests,
        builder_test_module.RawLedgerBlockBuilderTests,
        candidate_profile_test_module.QualificationCandidateProfileTests,
        attempt_accounting_test_module.AttemptAccountingTests,
        attempt_reference_map_test_module.MessageAttemptReferenceMapTests,
        terminal_endpoint_test_module.StrictA9EndpointArithmeticTests,
        terminal_endpoint_test_module.SourceReconciliationTests,
        endpoint_profile_test_module.EndpointTypedProfileTests,
    ]
    suite = unittest.TestSuite()
    for test_case in suites:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_case))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    source_inputs = {
        "schemaSha256": ROOT / "rdinp-v3b0-operation-block-plan.schema.json",
        "claimRegistrySchemaSha256": ROOT / "rdinp-v3b0-registered-claim-registry.schema.json",
        "blockEvidenceSchemaSha256": ROOT / "rdinp-v3b0-operation-timing-block-evidence.schema.json",
        "eventLedgerSchemaSha256": ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json",
        "evidenceManifestSchemaSha256": ROOT / "rdinp-v3b0-timing-evidence-manifest.schema.json",
        "timingProfileSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json",
        "timingProfileSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json",
        "endpointTypedTimingProfileSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-v2.schema.json",
        "endpointTypedTimingProfileSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json",
        "endpointTypedTimingValidatorSha256": ROOT / "validate_rdinp_v3b0_endpoint_typed_timing_profile.py",
        "endpointTypedTimingProfileTestSha256": Path(endpoint_profile_test_module.__file__).resolve(),
        "endpointTypedTimingProfileCheckSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-check-v1-20260924.json",
        "endpointTypedTimingDesignNoteSha256": ROOT / "rdinp-v3b0-endpoint-typed-timing-profile-design-note-v1-20260924.md",
        "terminalLatchEndpointAuditSha256": ROOT / "audit_rdinp_v3b0_terminal_latch_timing_endpoint.py",
        "terminalLatchEndpointAuditTestSha256": Path(terminal_endpoint_test_module.__file__).resolve(),
        "terminalLatchEndpointAuditResultSha256": ROOT / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.json",
        "terminalLatchEndpointAuditNoteSha256": ROOT / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.md",
        "claimInventorySha256": ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json",
        "preregistrationDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "interfaceDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md",
        "d11ReviewMatrixSha256": ROOT / "rdinp-v3b0-d11-review-matrix-v1-20260924.md",
        "d11LinearizationAnalyzerSha256": ROOT / "analyze_rdinp_v3b0_d11_linearization_races.py",
        "d11LinearizationResultSha256": ROOT / "rdinp-v3b0-d11-linearization-race-analysis-v1-20260924.json",
        "finishVisibilityAnalyzerSha256": ROOT / "analyze_rdinp_v3b0_finish_visibility_interleavings_v2.py",
        "finishVisibilityTestSha256": ROOT / "test_rdinp_v3b0_finish_visibility_interleavings_v2.py",
        "finishVisibilityResultSha256": ROOT / "rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json",
        "qualificationCandidateProfileSchemaSha256": ROOT / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.schema.json",
        "qualificationCandidateProfileSha256": ROOT / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.json",
        "qualificationCandidateValidatorSha256": ROOT / "validate_rdinp_v3b0_qualification_candidate_profile.py",
        "qualificationCandidateProfileTestSha256": Path(candidate_profile_test_module.__file__).resolve(),
        "retryAttemptAccountingModelSha256": ROOT / "rdinp_v3b0_attempt_accounting.py",
        "retryAttemptAccountingTestSha256": Path(attempt_accounting_test_module.__file__).resolve(),
        "messageAttemptReferenceMapSha256": attempt_reference_map_test_module.MAP_PATH,
        "messageAttemptReferenceMapTestSha256": Path(attempt_reference_map_test_module.__file__).resolve(),
        "startProbeMessageSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json",
        "controlMessageSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json",
        "lifecycleMessageSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-lifecycle-messages.schema.json",
        "finalizeSampleMessageSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-finalize-sample-message.schema.json",
        "finalizeSampleAckSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-finalize-sample-ack.schema.json",
        "transferChunkMessageSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-transfer-chunk.schema.json",
        "transferChunkAckSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-transfer-chunk-ack.schema.json",
        "completionMessageSchemaSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json",
        "implementationSha256": ROOT / "aggregate_rdinp_v3b0_block_plan.py",
        "blockBuilderSha256": ROOT / "build_rdinp_v3b0_operation_timing_block.py",
        "blockVerifierSha256": ROOT / "verify_rdinp_v3b0_operation_timing_block.py",
        "manifestVerifierSha256": ROOT / "verify_rdinp_v3b0_timing_evidence_manifest.py",
        "eventLedgerVerifierSha256": ROOT / "verify_rdinp_v3b0_timing_event_ledger.py",
        "operationReducerSha256": ROOT / "reduce_rdinp_v3b0_operation_timing_ledger.py",
        "endpointJoinerSha256": ROOT / "join_rdinp_v3b0_endpoint_operation_ledgers.py",
        "testSha256": Path(test_module.__file__).resolve(),
        "blockBuilderTestSha256": Path(builder_test_module.__file__).resolve(),
        "snapshotGeneratorV29Sha256": ROOT / "check_rdinp_v3b0_block_plan_aggregator.py",
        "snapshotGeneratorV30Sha256": Path(__file__).resolve(),
    }
    missing = [str(path) for path in source_inputs.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing content-bound inputs: " + ", ".join(missing))
    snapshot = {
        "study": "RDINP V3-B0 endpoint-typed timing profile and planned operation/block reconciliation candidate",
        "version": "operation-block-plan-aggregation-check-v30",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
        "protocolDecisionFrozen": False,
        "scope": "Synthetic closed-profile schema/semantic validation, separate timing-claim and protocol-completion A=9 gates, strict endpoint/latch budget boundaries, prior content-binding and raw relay-attempt regression suite only. D11 remains open; no host qualification, hard timing bound, preregistration approval, or formal-run authorization is produced.",
        "runtime": {
            "pythonVersion": sys.version.split()[0],
            "jsonschemaVersion": (package_metadata.version("jsonschema")
                                  if package_metadata is not None
                                  else getattr(jsonschema, "__version__", "unknown")),
        },
        "inputs": {name: sha256_file(path) for name, path in source_inputs.items()},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "inputCount": len(snapshot["inputs"]),
                      "hostEvidenceQualified": False, "result": str(output)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
