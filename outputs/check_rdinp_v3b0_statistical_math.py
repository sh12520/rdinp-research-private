#!/usr/bin/env python3
"""Check exact sample-size boundaries and Clopper-Pearson implementation."""
from __future__ import print_function

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from scipy.stats import beta
import scipy

import rdinp_v3b0_statistical_math as timing_stats


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-statistical-math-check-v1-20260924.json"


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)

    cases = []

    def record(name, passed, details):
        cases.append({"case": name, "passed": bool(passed), "details": details})

    expected = {
        (12, 990000): 546,
        (12, 999000): 5478,
        (24, 990000): 615,
        (24, 999000): 6171,
    }
    for (multiplicity, target_ppm), expected_n in expected.items():
        actual_n = timing_stats.minimum_n_zero_fail(target_ppm, 950000, multiplicity)
        bound_at_n = timing_stats.clopper_pearson_upper(0, actual_n, 950000, multiplicity)
        bound_before_n = timing_stats.clopper_pearson_upper(0, actual_n - 1, 950000, multiplicity)
        target_failure = 1.0 - target_ppm / 1000000.0
        record("minimum-zero-failure-n-M%d-p%d" % (multiplicity, target_ppm),
               actual_n == expected_n and bound_at_n <= target_failure and bound_before_n > target_failure,
               {"M": multiplicity, "targetPassPpm": target_ppm, "expectedN": expected_n,
                "computedN": actual_n, "upperAtN": bound_at_n,
                "upperAtNMinusOne": bound_before_n, "targetFailureProbability": target_failure})

    reference_cases = [(0, 299, 950000, 1), (1, 9, 950000, 1),
                       (3, 36, 950000, 12), (13, 36, 900000, 24),
                       (99, 1000, 950000, 12)]
    for failures, trials, confidence, multiplicity in reference_cases:
        alpha = (1000000 - confidence) / float(1000000 * multiplicity)
        expected_upper = beta.ppf(1.0 - alpha, failures + 1, trials - failures)
        actual_upper = timing_stats.clopper_pearson_upper(failures, trials, confidence, multiplicity)
        record("independent-scipy-reference-k%d-n%d-M%d" % (failures, trials, multiplicity),
               abs(actual_upper - expected_upper) <= 2e-12,
               {"failures": failures, "trials": trials, "confidencePpm": confidence,
                "M": multiplicity, "implementationUpper": actual_upper,
                "scipyBetaQuantile": float(expected_upper),
                "absoluteDifference": abs(actual_upper - expected_upper)})

    q_low = timing_stats.clopper_pearson_upper(2, 100, 950000, 12)
    q_more_failures = timing_stats.clopper_pearson_upper(3, 100, 950000, 12)
    q_more_units = timing_stats.clopper_pearson_upper(2, 200, 950000, 12)
    q_more_claims = timing_stats.clopper_pearson_upper(2, 100, 950000, 24)
    record("upper-bound-monotonicity", q_more_failures > q_low and q_more_units < q_low and q_more_claims > q_low,
           {"base": q_low, "moreFailures": q_more_failures, "moreUnits": q_more_units,
            "moreClaims": q_more_claims})

    rounded = timing_stats.upper_failure_probability_ppm(1, 25, 950000, 12)
    exact = timing_stats.clopper_pearson_upper(1, 25, 950000, 12)
    record("ppm-rounding-is-conservative", rounded >= exact * 1000000.0 and
           rounded - 1 < exact * 1000000.0 + 1.000001,
           {"upperPpm": rounded, "unroundedPpm": exact * 1000000.0})

    invalid_rejected = []
    for call in (
        lambda: timing_stats.clopper_pearson_upper(True, 10, 950000, 1),
        lambda: timing_stats.clopper_pearson_upper(1, 0, 950000, 1),
        lambda: timing_stats.clopper_pearson_upper(11, 10, 950000, 1),
        lambda: timing_stats.minimum_n_zero_fail(1000000, 950000, 1),
        lambda: timing_stats.minimum_n_zero_fail(990000, 1000000, 1),
    ):
        try:
            call()
        except ValueError:
            invalid_rejected.append(True)
        else:
            invalid_rejected.append(False)
    record("invalid-arguments-fail-closed", all(invalid_rejected),
           {"cases": len(invalid_rejected), "rejected": sum(1 for item in invalid_rejected if item)})

    failures = [case["case"] for case in cases if not case["passed"]]
    module_path = ROOT / "rdinp_v3b0_statistical_math.py"
    result = {
        "study": "RDINP V3-B0 statistical timing math",
        "version": "statistical-math-check-v1",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "caseCount": len(cases),
        "passedCases": len(cases) - len(failures),
        "failures": failures,
        "scope": "Mathematical helper verification only; no host data, profile, or qualification report is evaluated.",
        "hostEvidenceQualified": False,
        "inputs": {
            "implementation": module_path.name,
            "implementationSha256": sha256_file(module_path),
            "checkerSha256": sha256_file(Path(__file__).resolve()),
            "scipyVersion": scipy.__version__,
        },
        "cases": cases,
    }
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": result["valid"], "passedCases": result["passedCases"],
                      "caseCount": result["caseCount"], "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
