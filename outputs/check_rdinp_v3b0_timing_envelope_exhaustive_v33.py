#!/usr/bin/env python3
"""Re-run v32 regressions and add an independent exhaustive integer oracle."""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
import unittest
from pathlib import Path

import check_rdinp_v3b0_timing_feasibility_envelope_v32 as v32
import test_rdinp_v3b0_timing_envelope_exhaustive_v1 as exhaustive_test_module


ROOT = Path(__file__).resolve().parent
PARENT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v32-20260924.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v33-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def current_delta_inputs():
    return {
        "parentSnapshotV32Sha256": PARENT,
        "snapshotGeneratorV32Sha256": ROOT / "check_rdinp_v3b0_timing_feasibility_envelope_v32.py",
        "snapshotGeneratorV33Sha256": Path(__file__).resolve(),
        "exhaustiveTimingOracleTestSha256": Path(exhaustive_test_module.__file__).resolve(),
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


def validate_v32_parent_inputs(parent):
    expected_files = v32.current_delta_inputs()
    if set(parent.get("inputs", {})) != set(expected_files):
        raise SystemExit("v32 parent input inventory differs from its generator")
    mismatches = []
    for name, path in expected_files.items():
        if not path.is_file() or sha256_file(path) != parent["inputs"][name]:
            mismatches.append(name)
    if mismatches:
        raise SystemExit("v32 parent inputs changed: " + ", ".join(mismatches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite v33 snapshot: " + str(output))
    if not PARENT.is_file():
        raise SystemExit("parent v32 snapshot is missing")
    parent = json.loads(PARENT.read_text(encoding="utf-8"))
    if parent.get("valid") is not True or parent.get("version") != "operation-block-plan-aggregation-check-v32":
        raise SystemExit("parent v32 snapshot is missing or invalid")
    validate_v32_parent_inputs(parent)

    delta = current_delta_inputs()
    missing = [str(path) for path in delta.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing v33 inputs: " + ", ".join(missing))

    envelope_path = delta["timingEnvelopeOutputSha256"]
    registry_path = delta["operationTimingProfileRegistrySha256"]
    envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    if envelope.get("sourceRegistrySha256") != sha256_file(registry_path):
        raise SystemExit("timing envelope does not bind the current operation registry")
    if envelope.get("qualificationEligible") is not False or envelope.get("formalHostRunAllowed") is not False:
        raise SystemExit("conditional arithmetic output must not enable qualification or a formal host run")

    suite = unittest.TestSuite()
    for test_class in v32.test_classes():
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_class))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(
        exhaustive_test_module.ExhaustiveStrictIntegerEnvelopeOracleTests
    ))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)

    snapshot = {
        "study": "RDINP V3-B0 A=9 deadline envelope with independent exhaustive integer oracle",
        "version": "operation-block-plan-aggregation-check-v33",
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
        "scope": "The v32 parent preserves the exact 12-family conditional timing envelope. This v33 delta adds an independent direct-deadline oracle over small integer RTO, retry, dispatch, and completion domains; it validates arithmetic only. D/R host bounds and D11 remain unresolved; no formal experiment or qualification is authorized.",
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
        "hostEvidenceQualified": False,
        "formalHostRunAllowed": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
