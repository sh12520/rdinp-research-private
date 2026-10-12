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


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v29-20260924.json"


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(test_module.PlannedBlockAggregatorTests),
        unittest.defaultTestLoader.loadTestsFromTestCase(builder_test_module.RawLedgerBlockBuilderTests),
        unittest.defaultTestLoader.loadTestsFromTestCase(
            candidate_profile_test_module.QualificationCandidateProfileTests),
        unittest.defaultTestLoader.loadTestsFromTestCase(
            attempt_accounting_test_module.AttemptAccountingTests),
        unittest.defaultTestLoader.loadTestsFromTestCase(
            attempt_reference_map_test_module.MessageAttemptReferenceMapTests),
    ])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    schema_path = ROOT / "rdinp-v3b0-operation-block-plan.schema.json"
    registry_schema_path = ROOT / "rdinp-v3b0-registered-claim-registry.schema.json"
    block_evidence_schema_path = ROOT / "rdinp-v3b0-operation-timing-block-evidence.schema.json"
    event_schema_path = ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json"
    manifest_schema_path = ROOT / "rdinp-v3b0-timing-evidence-manifest.schema.json"
    profile_schema_path = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json"
    profile_path = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
    inventory_path = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
    preregistration_path = ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"
    implementation_path = ROOT / "aggregate_rdinp_v3b0_block_plan.py"
    builder_path = ROOT / "build_rdinp_v3b0_operation_timing_block.py"
    snapshot = {
        "study": "RDINP V3-B0 planned operation/block key-set reconciliation candidate",
        "version": "operation-block-plan-aggregation-check-v29",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
        "scope": "Synthetic frozen-registry content-binding, registered-claim builder integration, exact key-set accounting, closed candidate-profile schema/authorization checks, planned-fault-versus-observed-retry accounting, and schema-pinned message-attempt reference mapping only; the candidate profile is unapproved and this computes no statistical claim or host qualification.",
        "runtime": {
            "pythonVersion": sys.version.split()[0],
            "jsonschemaVersion": (package_metadata.version("jsonschema")
                                  if package_metadata is not None
                                  else getattr(jsonschema, "__version__", "unknown")),
        },
        "inputs": {
            "schemaSha256": sha256_file(schema_path),
            "claimRegistrySchemaSha256": sha256_file(registry_schema_path),
            "blockEvidenceSchemaSha256": sha256_file(block_evidence_schema_path),
            "eventLedgerSchemaSha256": sha256_file(event_schema_path),
            "evidenceManifestSchemaSha256": sha256_file(manifest_schema_path),
            "timingProfileSchemaSha256": sha256_file(profile_schema_path),
            "timingProfileSha256": sha256_file(profile_path),
            "claimInventorySha256": sha256_file(inventory_path),
            "preregistrationDraftSha256": sha256_file(preregistration_path),
            "interfaceDraftSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md"),
            "d11ReviewMatrixSha256": sha256_file(ROOT / "rdinp-v3b0-d11-review-matrix-v1-20260924.md"),
            "d11LinearizationAnalyzerSha256": sha256_file(ROOT / "analyze_rdinp_v3b0_d11_linearization_races.py"),
            "d11LinearizationResultSha256": sha256_file(ROOT / "rdinp-v3b0-d11-linearization-race-analysis-v1-20260924.json"),
            "finishVisibilityAnalyzerSha256": sha256_file(ROOT / "analyze_rdinp_v3b0_finish_visibility_interleavings_v2.py"),
            "finishVisibilityTestSha256": sha256_file(ROOT / "test_rdinp_v3b0_finish_visibility_interleavings_v2.py"),
            "finishVisibilityResultSha256": sha256_file(ROOT / "rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json"),
            "qualificationCandidateProfileSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.schema.json"),
            "qualificationCandidateProfileSha256": sha256_file(ROOT / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.json"),
            "qualificationCandidateValidatorSha256": sha256_file(ROOT / "validate_rdinp_v3b0_qualification_candidate_profile.py"),
            "qualificationCandidateProfileTestSha256": sha256_file(Path(candidate_profile_test_module.__file__).resolve()),
            "retryAttemptAccountingModelSha256": sha256_file(ROOT / "rdinp_v3b0_attempt_accounting.py"),
            "retryAttemptAccountingTestSha256": sha256_file(Path(attempt_accounting_test_module.__file__).resolve()),
            "messageAttemptReferenceMapSha256": sha256_file(attempt_reference_map_test_module.MAP_PATH),
            "messageAttemptReferenceMapTestSha256": sha256_file(Path(attempt_reference_map_test_module.__file__).resolve()),
            "startProbeMessageSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json"),
            "controlMessageSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"),
            "lifecycleMessageSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-lifecycle-messages.schema.json"),
            "finalizeSampleMessageSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-finalize-sample-message.schema.json"),
            "finalizeSampleAckSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-finalize-sample-ack.schema.json"),
            "transferChunkMessageSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-transfer-chunk.schema.json"),
            "transferChunkAckSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-transfer-chunk-ack.schema.json"),
            "completionMessageSchemaSha256": sha256_file(ROOT / "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json"),
            "implementationSha256": sha256_file(implementation_path),
            "blockBuilderSha256": sha256_file(builder_path),
            "blockVerifierSha256": sha256_file(ROOT / "verify_rdinp_v3b0_operation_timing_block.py"),
            "manifestVerifierSha256": sha256_file(ROOT / "verify_rdinp_v3b0_timing_evidence_manifest.py"),
            "eventLedgerVerifierSha256": sha256_file(ROOT / "verify_rdinp_v3b0_timing_event_ledger.py"),
            "operationReducerSha256": sha256_file(ROOT / "reduce_rdinp_v3b0_operation_timing_ledger.py"),
            "endpointJoinerSha256": sha256_file(ROOT / "join_rdinp_v3b0_endpoint_operation_ledgers.py"),
            "testSha256": sha256_file(Path(test_module.__file__).resolve()),
            "blockBuilderTestSha256": sha256_file(Path(builder_test_module.__file__).resolve()),
            "snapshotGeneratorSha256": sha256_file(Path(__file__).resolve()),
        },
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
