#!/usr/bin/env python3
"""Exercise the non-binding V3-B0 timing-report schema with synthetic fixtures only."""
from __future__ import print_function

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

import rdinp_v3b0_statistical_math as timing_stats


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-timing-qualification-report-candidate.schema.json"
INVENTORY_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
PROFILE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
PROFILE_SCHEMA_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json"
PREREG_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"
STATISTICAL_MATH_PATH = ROOT / "rdinp_v3b0_statistical_math.py"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-report-schema-check-v8-20260924.json"
SYNTHETIC_MANIFEST = b"SYNTHETIC_FIXTURE_ONLY; no host evidence is represented"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(path.read_bytes())


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_fixture(claim_basis, inventory, verifier_sha256):
    operation_claims = []
    statistical_results = []
    external_guarantees = []
    for operation in inventory["operationFamilies"]:
        operation_id = operation["operationClassId"]
        claim_id = operation_id + ":synthetic-stratum:joint"
        operation_claims.append({
            "claimId": claim_id,
            "operationClassId": operation_id,
            "runtimeStratumId": "SYNTHETIC_FIXTURE_ONLY",
            "claimMetric": "JOINT_D_AND_RMAX",
            "initiator": "CLIENT" if operation["initiator"] == "client_to_server" else "SERVER",
            "rtoNs": "80000000",
            "maxRetryDispatchLagNs": "100000",
            "maxSuccessfulResponseLatencyNs": "70000000",
            "strictA9MarginNs": "9200000",
        })
        statistical_results.append({
            "claimId": claim_id,
            "plannedIndependentUnits": 546,
            "observedIndependentUnits": 2,
            "violationUnits": 1,
            "upperFailureProbabilityPpm": timing_stats.upper_failure_probability_ppm(
                1, 2, 950000, len(inventory["operationFamilies"])
            ),
            "failureUnitIds": ["SYNTHETIC_FAIL_UNIT_1"],
        })
        for component in ("RETRY_DISPATCH_LAG", "SUCCESSFUL_RESPONSE_LATENCY"):
            external_guarantees.append({
                "claimId": claim_id,
                "component": component,
                "sourceId": "SYNTHETIC_FIXTURE_ONLY",
                "sourceSha256": "0" * 64,
                "applicabilityScope": "SYNTHETIC_FIXTURE_ONLY; not a real platform guarantee",
                "preconditions": ["synthetic schema fixture only"],
                "enforcementAndMonitoring": "not applicable; synthetic schema fixture only",
                "invalidationConditions": ["always unqualified: fixture contains no external guarantee"],
                "independentReviewerId": "SYNTHETIC_FIXTURE_ONLY",
                "reviewedAtUtc": "2026-09-24T00:00:00Z",
                "reviewAttestationSha256": "0" * 64,
            })

    report = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://rdinp.example/reports/v3b0-timing-qualification-report-v1.json",
        "reportVersion": "v3b0-timing-qualification-report-v1",
        "reportId": "SYNTHETIC-FIXTURE-REPORT-V1",
        "study": "RDINP V3-B0 cross-host composable clock implementation qualification",
        "protocolVersion": "v3b0q-qualification-v3",
        "claimBasis": claim_basis,
        "evidenceClass": "SYNTHETIC_FIXTURE",
        "qualificationStatus": "NOT_QUALIFIED",
        "generatedAtUtc": "2026-09-24T00:00:00Z",
        "bindings": {
            "preregistrationSha256": sha256_file(PREREG_PATH),
            "timingProfileSha256": sha256_file(PROFILE_PATH),
            "timingProfileSchemaSha256": sha256_file(PROFILE_SCHEMA_PATH),
            "operationInventorySha256": sha256_file(INVENTORY_PATH),
            "evidenceManifestSha256": sha256_bytes(SYNTHETIC_MANIFEST),
            "verifierSourceSha256": verifier_sha256,
            "verifierBuildSha256": verifier_sha256,
        },
        "runtimeDomain": {
            "domainId": "SYNTHETIC_FIXTURE_ONLY",
            "client": {
                "hostClass": "SYNTHETIC_FIXTURE_ONLY",
                "hardwareClass": "SYNTHETIC_FIXTURE_ONLY",
                "osBuild": "SYNTHETIC_FIXTURE_ONLY",
                "kernelBuild": "SYNTHETIC_FIXTURE_ONLY",
                "runtimeBuild": "SYNTHETIC_FIXTURE_ONLY",
                "monotonicClockSource": "SYNTHETIC_FIXTURE_ONLY",
                "monotonicResolutionNs": "1",
                "schedulerPowerPolicy": "SYNTHETIC_FIXTURE_ONLY",
            },
            "server": {
                "hostClass": "SYNTHETIC_FIXTURE_ONLY",
                "hardwareClass": "SYNTHETIC_FIXTURE_ONLY",
                "osBuild": "SYNTHETIC_FIXTURE_ONLY",
                "kernelBuild": "SYNTHETIC_FIXTURE_ONLY",
                "runtimeBuild": "SYNTHETIC_FIXTURE_ONLY",
                "monotonicClockSource": "SYNTHETIC_FIXTURE_ONLY",
                "monotonicResolutionNs": "1",
                "schedulerPowerPolicy": "SYNTHETIC_FIXTURE_ONLY",
            },
            "networkPathAndInterface": "SYNTHETIC_FIXTURE_ONLY",
            "backgroundLoadProfile": "SYNTHETIC_FIXTURE_ONLY",
            "faultInjectionProfile": "SYNTHETIC_FIXTURE_ONLY",
            "collectionStartUtc": "2026-09-24T00:00:00Z",
            "collectionEndUtc": "2026-09-24T00:00:01Z",
        },
        "claimUnits": operation_claims,
        "analysis": {
            "method": "BONFERRONI_ONE_SIDED_CLOPPER_PEARSON",
            "targetPassProbabilityPpm": 990000,
            "familyWiseConfidencePpm": 950000,
            "simultaneousClaimCount": len(operation_claims),
            "independentUnitDefinition": "SYNTHETIC_FIXTURE_ONLY; no statistical unit or host evidence is claimed",
            "fixedSampleRule": "FIXED_N_NO_OPTIONAL_STOPPING_NO_POST_HOC_EXCLUSIONS",
            "results": statistical_results,
        } if claim_basis == "STATISTICAL_OPERATING_DOMAIN" else {
            "guaranteeEvidence": external_guarantees,
            "reviewScope": "SYNTHETIC_FIXTURE_ONLY; no external contract was reviewed",
        },
        "limitations": [
            "Synthetic schema/semantic fixture only; it contains no host timing observation or external guarantee.",
            "No report status other than NOT_QUALIFIED is permitted for this fixture.",
        ],
    }
    return report


def semantic_errors(report, expected_operations, expected_bindings):
    errors = []
    classes = [item.get("operationClassId") for item in report.get("claimUnits", [])]
    expected = set(expected_operations)
    if len(classes) != len(set(classes)) or set(classes) != expected:
        errors.append("claimUnits must cover each inventory operation exactly once for this one-stratum joint fixture")
    claims = report.get("claimUnits", [])
    claim_ids = [item.get("claimId") for item in claims]
    if len(claim_ids) != len(set(claim_ids)):
        errors.append("duplicate claimId")
    for item in claims:
        operation = expected_operations.get(item.get("operationClassId"))
        if operation is not None:
            expected_initiator = "CLIENT" if operation["initiator"] == "client_to_server" else "SERVER"
            if item.get("initiator") != expected_initiator:
                errors.append("initiator mismatch for %s" % item.get("claimId"))
    for item in claims:
        try:
            rto = int(item["rtoNs"])
            dispatch = int(item["maxRetryDispatchLagNs"])
            response = int(item["maxSuccessfulResponseLatencyNs"])
            margin = int(item["strictA9MarginNs"])
            derived = rto - 8 * dispatch - response
            if derived <= 0 or derived != margin:
                errors.append("invalid A9 strict margin for %s" % item.get("claimId"))
        except (KeyError, TypeError, ValueError):
            errors.append("invalid integer timing value for %s" % item.get("claimId"))

    basis = report.get("claimBasis")
    analysis = report.get("analysis", {})
    bindings = report.get("bindings", {})
    for name, digest in expected_bindings.items():
        if bindings.get(name) != digest:
            errors.append("unresolved or mismatched binding: %s" % name)
    if report.get("evidenceClass") != "SYNTHETIC_FIXTURE":
        errors.append("this fixture checker refuses host/external evidence classification")
    if basis == "STATISTICAL_OPERATING_DOMAIN":
        results = analysis.get("results", [])
        result_ids = [item.get("claimId") for item in results]
        if len(result_ids) != len(set(result_ids)) or set(result_ids) != set(claim_ids):
            errors.append("statistical results must have exactly one result for each claimId")
        if analysis.get("simultaneousClaimCount") != len(claim_ids):
            errors.append("simultaneousClaimCount must equal the frozen claimUnit count")
        confidence = analysis.get("familyWiseConfidencePpm")
        multiplicity = analysis.get("simultaneousClaimCount")
        target_pass = analysis.get("targetPassProbabilityPpm")
        if (not isinstance(confidence, int) or isinstance(confidence, bool) or
                not isinstance(multiplicity, int) or isinstance(multiplicity, bool) or multiplicity < 1 or
                not isinstance(target_pass, int) or isinstance(target_pass, bool)):
            errors.append("statistical confidence, claim multiplicity, or target is not an integer")
        for item in results:
            planned = item.get("plannedIndependentUnits", -1)
            observed = item.get("observedIndependentUnits", -1)
            violations = item.get("violationUnits", -1)
            failure_ids = item.get("failureUnitIds", [])
            if observed > planned or violations > observed or violations != len(failure_ids):
                errors.append("inconsistent independent-unit accounting for %s" % item.get("claimId"))
            if (isinstance(confidence, int) and not isinstance(confidence, bool) and
                    isinstance(multiplicity, int) and not isinstance(multiplicity, bool) and multiplicity >= 1 and
                    isinstance(observed, int) and not isinstance(observed, bool) and observed >= 1 and
                    isinstance(violations, int) and not isinstance(violations, bool) and 0 <= violations <= observed):
                try:
                    expected_upper_ppm = timing_stats.upper_failure_probability_ppm(
                        violations, observed, confidence, multiplicity
                    )
                    if item.get("upperFailureProbabilityPpm") != expected_upper_ppm:
                        errors.append("exact family-adjusted upper bound mismatch for %s: expected %d ppm" %
                                      (item.get("claimId"), expected_upper_ppm))
                    if (report.get("qualificationStatus") == "QUALIFIED_WITHIN_REGISTERED_SCOPE" and
                            (observed != planned or expected_upper_ppm > 1000000 - target_pass)):
                        errors.append("statistical qualification threshold or fixed sample count not met for %s" %
                                      item.get("claimId"))
                except ValueError as error:
                    errors.append("cannot recompute exact upper bound for %s: %s" %
                                  (item.get("claimId"), error))
        if report.get("evidenceClass") == "SYNTHETIC_FIXTURE" and report.get("qualificationStatus") != "NOT_QUALIFIED":
            errors.append("synthetic fixtures cannot be qualified")
    elif basis == "CONDITIONAL_EXTERNAL_HARD_BOUND":
        guarantees = analysis.get("guaranteeEvidence", [])
        expected_keys = set((claim_id, component) for claim_id in claim_ids
                            for component in ("RETRY_DISPATCH_LAG", "SUCCESSFUL_RESPONSE_LATENCY"))
        actual_keys = set((item.get("claimId"), item.get("component")) for item in guarantees)
        if actual_keys != expected_keys or len(guarantees) != len(actual_keys):
            errors.append("external guarantee evidence must cover each claim's D and Rmax once")
        if report.get("evidenceClass") == "SYNTHETIC_FIXTURE" and report.get("qualificationStatus") != "NOT_QUALIFIED":
            errors.append("synthetic fixtures cannot be qualified")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)

    schema = load_json(SCHEMA_PATH)
    inventory = load_json(INVENTORY_PATH)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    operations = {row["operationClassId"]: row for row in inventory["operationFamilies"]}
    verifier_sha = sha256_file(Path(__file__).resolve())
    expected_bindings = {
        "preregistrationSha256": sha256_file(PREREG_PATH),
        "timingProfileSha256": sha256_file(PROFILE_PATH),
        "timingProfileSchemaSha256": sha256_file(PROFILE_SCHEMA_PATH),
        "operationInventorySha256": sha256_file(INVENTORY_PATH),
        "evidenceManifestSha256": sha256_bytes(SYNTHETIC_MANIFEST),
        "verifierSourceSha256": verifier_sha,
        "verifierBuildSha256": verifier_sha,
    }
    cases = []

    def record(name, passed, details):
        cases.append({"case": name, "passed": bool(passed), "details": details})

    statistical = build_fixture("STATISTICAL_OPERATING_DOMAIN", inventory, verifier_sha)
    stat_schema_errors = list(validator.iter_errors(statistical))
    stat_semantic_errors = semantic_errors(statistical, operations, expected_bindings)
    record("synthetic-statistical-envelope-is-closed-and-explicitly-unqualified",
           not stat_schema_errors and not stat_semantic_errors,
           {"schemaErrors": [error.message for error in stat_schema_errors],
            "semanticErrors": stat_semantic_errors,
            "evidenceClass": statistical["evidenceClass"],
            "qualificationStatus": statistical["qualificationStatus"]})

    external = build_fixture("CONDITIONAL_EXTERNAL_HARD_BOUND", inventory, verifier_sha)
    external_schema_errors = list(validator.iter_errors(external))
    external_semantic_errors = semantic_errors(external, operations, expected_bindings)
    record("synthetic-external-bound-envelope-is-closed-but-unqualified",
           not external_schema_errors and not external_semantic_errors,
           {"schemaErrors": [error.message for error in external_schema_errors],
            "semanticErrors": external_semantic_errors,
            "evidenceClass": external["evidenceClass"],
            "qualificationStatus": external["qualificationStatus"]})

    mutations = []
    changed = copy.deepcopy(statistical)
    changed["unregistered"] = True
    mutations.append(("unknown-root-property-rejected", changed, "schema"))
    changed = copy.deepcopy(statistical)
    del changed["bindings"]["preregistrationSha256"]
    mutations.append(("missing-preregistration-binding-rejected", changed, "schema"))
    changed = copy.deepcopy(statistical)
    changed["qualificationStatus"] = "QUALIFIED_WITHIN_REGISTERED_SCOPE"
    mutations.append(("synthetic-fixture-promotion-rejected", changed, "schema"))
    changed = copy.deepcopy(statistical)
    changed["analysis"] = copy.deepcopy(external["analysis"])
    mutations.append(("claim-basis-analysis-branch-mismatch-rejected", changed, "schema"))
    changed = copy.deepcopy(statistical)
    changed["claimUnits"].pop()
    mutations.append(("incomplete-operation-inventory-rejected", changed, "schema"))
    for name, report, mode in mutations:
        errors = list(validator.iter_errors(report))
        record(name, bool(errors), {"schemaErrorCount": len(errors)})

    changed = copy.deepcopy(statistical)
    changed["claimUnits"][-1]["operationClassId"] = changed["claimUnits"][0]["operationClassId"]
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("duplicate-family-hidden-at-array-length-rejected-semantically",
           bool(sem_errors), {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["analysis"]["simultaneousClaimCount"] = 11
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("multiplicity-mismatch-rejected-semantically", bool(sem_errors), {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["claimUnits"][0]["strictA9MarginNs"] = "9200001"
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("derived-timing-margin-mismatch-rejected-semantically", bool(sem_errors), {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["analysis"]["results"][0]["observedIndependentUnits"] = 547
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("impossible-sample-accounting-rejected-semantically", bool(sem_errors), {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["analysis"]["results"][0]["upperFailureProbabilityPpm"] = 0
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("reported-exact-upper-bound-mismatch-rejected-semantically", bool(sem_errors),
           {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["analysis"]["familyWiseConfidencePpm"] = 900000
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("reported-confidence-change-requires-bound-recomputation", bool(sem_errors),
           {"semanticErrors": sem_errors})
    changed = copy.deepcopy(external)
    changed["analysis"]["guaranteeEvidence"].pop()
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("external-guarantee-coverage-gap-rejected-semantically", bool(sem_errors), {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["bindings"]["timingProfileSha256"] = "0" * 64
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("profile-binding-mismatch-rejected-semantically", bool(sem_errors), {"semanticErrors": sem_errors})
    changed = copy.deepcopy(statistical)
    changed["evidenceClass"] = "HOST_OBSERVATION"
    changed["qualificationStatus"] = "REVIEW_REQUIRED"
    schema_errors = list(validator.iter_errors(changed))
    sem_errors = semantic_errors(changed, operations, expected_bindings)
    record("fixture-checker-does-not-accept-host-evidence", not schema_errors and bool(sem_errors),
           {"schemaErrors": [error.message for error in schema_errors], "semanticErrors": sem_errors})

    failures = [case["case"] for case in cases if not case["passed"]]
    result = {
        "study": "RDINP V3-B0 timing qualification report-envelope candidate",
        "version": "timing-report-schema-check-v2",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "checkCount": len(cases),
        "passedChecks": len(cases) - len(failures),
        "failures": failures,
        "scope": "Closed-schema and synthetic envelope-semantic checks only; no report is qualified.",
        "draft202012SchemaValid": True,
        "productionSchemasModified": False,
        "hostEvidenceQualified": False,
        "hostEvidenceFilesResolved": False,
        "exactStatisticalIntervalsRecomputed": False,
        "syntheticFixtureIntervalsRecomputed": True,
        "hostDataIntervalsRecomputed": False,
        "externalGuaranteesSemanticallyReviewed": False,
        "endpointOrNetworkTested": False,
        "inputs": {
            "schema": SCHEMA_PATH.name,
            "schemaSha256": sha256_file(SCHEMA_PATH),
            "operationInventory": INVENTORY_PATH.name,
            "operationInventorySha256": sha256_file(INVENTORY_PATH),
            "profile": PROFILE_PATH.name,
            "profileSha256": sha256_file(PROFILE_PATH),
            "profileSchema": PROFILE_SCHEMA_PATH.name,
            "profileSchemaSha256": sha256_file(PROFILE_SCHEMA_PATH),
            "preregistration": PREREG_PATH.name,
            "preregistrationSha256": sha256_file(PREREG_PATH),
            "statisticalMath": STATISTICAL_MATH_PATH.name,
            "statisticalMathSha256": sha256_file(STATISTICAL_MATH_PATH),
            "checkerSha256": verifier_sha,
        },
        "cases": cases,
    }
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": result["valid"],
        "passedChecks": result["passedChecks"],
        "checkCount": result["checkCount"],
        "hostEvidenceQualified": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
