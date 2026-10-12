#!/usr/bin/env python3
"""Check V3 lifecycle decision-code vectors against themselves and V2 evidence.

This is a local, read-only compatibility check. It does not implement the
V3 protocol, rerun the clock oracle, or qualify a network/clock implementation.
Compatible with Python 3.6+.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parent
VECTOR_DEFAULT = ROOT / "rdinp-v3b0-clock-qualification-v3-lifecycle-decision-code-vectors.json"
TRIALS_DEFAULT = (
    ROOT / "rdinp-v3b0-clock-qualification-v2-attempt3" /
    "data" / "client" / "client-trials.jsonl"
)
PLAN_DEFAULT = (
    ROOT / "rdinp-v3b0-clock-qualification-v2-attempt3" /
    "qualification-plan.json"
)


class InconsistentOracle(ValueError):
    pass


def read_json(path):
    with open(str(path), "r", encoding="utf-8") as source:
        return json.load(source)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def project_decision(temporal_valid, profile_admissible, temporal_reasons,
                     admission_reasons):
    """Validate full-oracle consistency then derive the compact V3 code."""
    if not isinstance(temporal_valid, bool) or not isinstance(profile_admissible, bool):
        raise InconsistentOracle("oracle flags must be booleans")
    if not isinstance(temporal_reasons, list) or not isinstance(admission_reasons, list):
        raise InconsistentOracle("reason collections must be arrays")
    if any(not isinstance(reason, str) or not reason for reason in
           temporal_reasons + admission_reasons):
        raise InconsistentOracle("reason codes must be nonempty strings")
    if len(set(temporal_reasons)) != len(temporal_reasons):
        raise InconsistentOracle("duplicate temporal reason")
    if len(set(admission_reasons)) != len(admission_reasons):
        raise InconsistentOracle("duplicate admission reason")
    if temporal_valid != (len(temporal_reasons) == 0):
        raise InconsistentOracle("temporalValid disagrees with temporalReasons")
    if profile_admissible != (len(admission_reasons) == 0):
        raise InconsistentOracle("profileAdmissible disagrees with admissionReasons")
    if not set(temporal_reasons).issubset(set(admission_reasons)):
        raise InconsistentOracle("temporal reasons must also be admission reasons")

    temporal = set(temporal_reasons)
    admission = set(admission_reasons)
    if not temporal_valid:
        if "CERTIFICATE_EXPIRED" in temporal:
            return "CERTIFICATE_EXPIRED"
        if "CERTIFICATE_NOT_YET_VALID" in temporal:
            return "CERTIFICATE_NOT_YET_VALID"
        return "TEMPORAL_INVALID_OTHER"
    if not profile_admissible:
        if "INSUFFICIENT_REMAINING_VALIDITY" not in admission:
            raise InconsistentOracle(
                "temporal-valid profile rejection lacks the only defined admission code"
            )
        return "INSUFFICIENT_REMAINING_VALIDITY"
    return "ADMISSIBLE"


def check_vectors(document):
    passed = []
    for case in document["cases"]:
        actual = project_decision(
            case["temporalValid"], case["profileAdmissibleIfQualified"],
            case["temporalReasons"], case["admissionReasons"])
        if actual != case["expectedDecisionCode"]:
            raise ValueError("%s: expected %s, got %s" %
                             (case["caseId"], case["expectedDecisionCode"], actual))
        passed.append(case["caseId"])

    rejected = []
    for case in document["failClosedCases"]:
        try:
            project_decision(
                case["temporalValid"], case["profileAdmissibleIfQualified"],
                case["temporalReasons"], case["admissionReasons"])
        except InconsistentOracle:
            rejected.append(case["caseId"])
        else:
            raise ValueError("%s: inconsistent oracle input was accepted" % case["caseId"])
    return passed, rejected


def load_jsonl(path):
    records = []
    with open(str(path), "r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except ValueError as error:
                raise ValueError("%s:%d: invalid JSON: %s" %
                                 (path, line_number, error))
            if not isinstance(value, dict):
                raise ValueError("%s:%d: record is not an object" % (path, line_number))
            records.append(value)
    return records


def check_v2_evidence(trials_path, plan_path):
    records = load_jsonl(trials_path)
    plan = read_json(plan_path)
    planned = {}
    for trial in plan["trials"]:
        planned[trial["trialId"]] = dict(
            (item["name"], item) for item in trial["observations"])

    observed = 0
    code_counts = {}
    trial_counts = {}
    for record in records:
        trial_id = record.get("trialId")
        if trial_id not in planned:
            raise ValueError("unplanned V2 trial in evidence: %r" % trial_id)
        observations = record.get("lifecycleObservations")
        if not isinstance(observations, list):
            raise ValueError("%s: lifecycleObservations is not an array" % trial_id)
        expected_by_name = planned[trial_id]
        seen = set()
        for entry in observations:
            name = entry.get("name")
            if name not in expected_by_name or name in seen:
                raise ValueError("%s: unexpected/duplicate observation %r" %
                                 (trial_id, name))
            seen.add(name)
            decision = entry.get("decision")
            if not isinstance(decision, dict):
                raise ValueError("%s/%s: missing full oracle decision" % (trial_id, name))
            code = project_decision(
                decision.get("temporalValid"),
                decision.get("profileAdmissibleIfQualified"),
                decision.get("temporalReasons"), decision.get("admissionReasons"))
            expected = expected_by_name[name]
            expected_primary = expected["expectedPrimaryReason"]
            expected_code = {
                "ACCEPT": "ADMISSIBLE",
                "INSUFFICIENT_REMAINING_VALIDITY": "INSUFFICIENT_REMAINING_VALIDITY",
                "CERTIFICATE_EXPIRED": "CERTIFICATE_EXPIRED",
                "CERTIFICATE_NOT_YET_VALID": "CERTIFICATE_NOT_YET_VALID",
            }.get(expected_primary)
            if expected_code is None:
                raise ValueError("unsupported V2 plan reason: %r" % expected_primary)
            if code != expected_code:
                raise ValueError("%s/%s: projected %s, plan expects %s" %
                                 (trial_id, name, code, expected_code))
            if decision["temporalValid"] != expected["expectedTemporalValid"]:
                raise ValueError("%s/%s: temporal flag disagrees with plan" %
                                 (trial_id, name))
            if (decision["profileAdmissibleIfQualified"] !=
                    expected["expectedProfileAdmissibleIfQualified"]):
                raise ValueError("%s/%s: admission flag disagrees with plan" %
                                 (trial_id, name))
            code_counts[code] = code_counts.get(code, 0) + 1
            trial_counts[trial_id] = trial_counts.get(trial_id, 0) + 1
            observed += 1
        if seen != set(expected_by_name):
            raise ValueError("%s: missing planned lifecycle observations" % trial_id)

    if len(records) != len(planned):
        raise ValueError("V2 evidence trial count does not match its plan")
    if observed != sum(len(items) for items in planned.values()):
        raise ValueError("V2 evidence observation count does not match its plan")
    return {
        "evidenceClass": "V2_FULL_ORACLE_TO_V3_CODE_PROJECTION_COMPATIBILITY_ONLY",
        "trialCount": len(records),
        "observationCount": observed,
        "projectedDecisionCodeCounts": dict(sorted(code_counts.items())),
        "observationsPerTrial": dict(sorted(trial_counts.items())),
        "allPlanFlagsAndPrimaryReasonsMatched": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors", default=str(VECTOR_DEFAULT))
    parser.add_argument("--v2-trials", default=str(TRIALS_DEFAULT))
    parser.add_argument("--v2-plan", default=str(PLAN_DEFAULT))
    parser.add_argument("--output", help="optional new JSON report path; refuses overwrite")
    args = parser.parse_args()

    vectors = read_json(args.vectors)
    vector_passed, fail_closed_passed = check_vectors(vectors)
    evidence = check_v2_evidence(args.v2_trials, args.v2_plan)
    result = {
        "status": "PASS_LOCAL_PROJECTION_COMPATIBILITY_CHECK",
        "checkerSha256": sha256_file(__file__),
        "inputSha256": {
            "vectors": sha256_file(args.vectors),
            "v2Trials": sha256_file(args.v2_trials),
            "v2Plan": sha256_file(args.v2_plan),
        },
        "vectorCasesPassed": len(vector_passed),
        "failClosedCasesRejected": len(fail_closed_passed),
        "vectorCaseIds": vector_passed,
        "failClosedCaseIds": fail_closed_passed,
        "v2Evidence": evidence,
        "scopeLimitations": [
            "V2 logs contain full oracle outputs; they do not test V3 wire messages or V3 retries.",
            "This check does not rerun evaluate_lifecycle or establish a V3 implementation.",
            "This check provides no new network, clock, or kernel-loss qualification.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError) as error:
        sys.stderr.write("lifecycle projection check failed: %s\n" % error)
        sys.exit(1)
