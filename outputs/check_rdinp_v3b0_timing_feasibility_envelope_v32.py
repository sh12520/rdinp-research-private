#!/usr/bin/env python3
"""Run v31's synthetic regression suite plus strict A=9 feasibility tests."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_timing_profile_registry_v31 as v31
import test_rdinp_v3b0_timing_feasibility_envelope as envelope_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v31-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v32-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def current_delta_inputs():
    return {
        "parentSnapshotV31Sha256": PARENT,
        "snapshotGeneratorV31Sha256": ROOT / "check_rdinp_v3b0_timing_profile_registry_v31.py",
        "snapshotGeneratorV32Sha256": Path(__file__).resolve(),
        "operationTimingProfileRegistrySha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-v2-20260924.json",
        "operationTimingProfileRegistrySchemaSha256": ROOT / "rdinp-v3b0-operation-timing-profile-registry-v2.schema.json",
        "operationTimingProfileRegistryTestSha256": Path(v31.registry_test_module.__file__).resolve(),
        "preregistrationDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "interfaceDraftSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md",
        "timingEnvelopeCalculatorSha256": ROOT / "analyze_rdinp_v3b0_timing_feasibility_envelope.py",
        "timingEnvelopeTestsSha256": Path(envelope_test_module.__file__).resolve(),
        "timingEnvelopeOutputSha256": ROOT / "rdinp-v3b0-clock-qualification-v3-timing-feasibility-envelope-v1-20260924.json",
        "timingEnvelopeDesignNoteSha256": ROOT / "rdinp-v3b0-timing-feasibility-envelope-design-note-v1-20260924.md",
    }


def test_classes():
    return [
        v31.v30.test_module.PlannedBlockAggregatorTests,
        v31.v30.builder_test_module.RawLedgerBlockBuilderTests,
        v31.v30.candidate_profile_test_module.QualificationCandidateProfileTests,
        v31.v30.attempt_accounting_test_module.AttemptAccountingTests,
        v31.v30.attempt_reference_map_test_module.MessageAttemptReferenceMapTests,
        v31.v30.terminal_endpoint_test_module.StrictA9EndpointArithmeticTests,
        v31.v30.terminal_endpoint_test_module.SourceReconciliationTests,
        v31.v30.endpoint_profile_test_module.EndpointTypedProfileTests,
        v31.registry_test_module.OperationTimingProfileRegistryTests,
        envelope_test_module.StrictA9TimingEnvelopeTests,
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v32 snapshot: " + str(output))
    if not PARENT.is_file():
        raise SystemExit("parent v31 snapshot is missing")
    parent = json.loads(PARENT.read_text(encoding="utf-8"))
    if parent.get("valid") is not True or parent.get("version") != "operation-block-plan-aggregation-check-v31":
        raise SystemExit("parent v31 snapshot is missing or invalid")

    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v32 inputs: " + ", ".join(missing))

    registry_path = delta["operationTimingProfileRegistrySha256"]
    envelope_path = delta["timingEnvelopeOutputSha256"]
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    if envelope.get("sourceRegistrySha256") != sha256_file(registry_path):
        raise SystemExit("timing envelope does not bind the current operation registry")
    if envelope.get("qualificationEligible") is not False or envelope.get("formalHostRunAllowed") is not False:
        raise SystemExit("conditional arithmetic output must not enable qualification or a formal host run")
    if sum(row.get("operationFamilyCount", 0) for row in envelope.get("rtoProfileResults", [])) != 12:
        raise SystemExit("timing envelope does not cover exactly the 12 registered operation families")

    suite = unittest.TestSuite()
    for test_class in test_classes():
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_class))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)

    snapshot = {
        "study": "RDINP V3-B0 endpoint-typed timing registry and strict A=9 conditional feasibility envelope",
        "version": "operation-block-plan-aggregation-check-v32",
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
        "timingEnvelope": {
            "status": envelope["status"],
            "candidateRtoProfiles": len(envelope["rtoProfileResults"]),
            "operationFamilies": sum(row["operationFamilyCount"] for row in envelope["rtoProfileResults"]),
            "allHostBoundsUnproven": envelope["allHostBoundsUnproven"],
            "protocolDecisionFrozen": envelope["protocolDecisionFrozen"],
            "qualificationEligible": envelope["qualificationEligible"],
        },
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "scope": "The v31 parent preserves the endpoint-typed 12-family candidate registry. This v32 delta adds exact integer-nanosecond A=9 sensitivity arithmetic only; D/R bounds and D11 remain unresolved, no host timing guarantee is established, and no formal experiment or qualification is authorized.",
        "runtime": {"pythonVersion": sys.version.split()[0]},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": snapshot["valid"],
        "testsRun": snapshot["testsRun"],
        "failureCount": snapshot["failureCount"],
        "parent": snapshot["parentSnapshot"]["version"],
        "deltaInputCount": snapshot["inputCount"],
        "hostEvidenceQualified": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
