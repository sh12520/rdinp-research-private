"""Dependency-free exact-count helpers for preregistered timing claims.

The Clopper-Pearson inversion is evaluated in log space with bisection. The
integer sample-size search is exact for ppm inputs and Bonferroni family size.
This module computes intervals; it does not parse or qualify host evidence.
"""
from __future__ import division

import math


PPM = 1000000


def _require_integer(value, name, minimum=None, maximum=None):
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("%s must be an integer" % name)
    if minimum is not None and value < minimum:
        raise ValueError("%s is below its minimum" % name)
    if maximum is not None and value > maximum:
        raise ValueError("%s exceeds its maximum" % name)


def bonferroni_alpha(familywise_confidence_ppm, simultaneous_claim_count):
    _require_integer(familywise_confidence_ppm, "familywise_confidence_ppm", 1, PPM - 1)
    _require_integer(simultaneous_claim_count, "simultaneous_claim_count", 1)
    return (PPM - familywise_confidence_ppm) / float(PPM * simultaneous_claim_count)


def _log_binomial_cdf(failures, trials, probability):
    """Return log(P[X <= failures]) for X~Binomial(trials, probability)."""
    if probability <= 0.0:
        return 0.0
    if probability >= 1.0:
        return 0.0 if failures >= trials else float("-inf")

    log_q = math.log1p(-probability)
    log_odds = math.log(probability) - log_q
    log_term = trials * log_q
    log_total = log_term
    for count in range(1, failures + 1):
        log_term += math.log(trials - count + 1) - math.log(count) + log_odds
        if log_total == float("-inf"):
            log_total = log_term
        elif log_term > log_total:
            log_total = log_term + math.log1p(math.exp(log_total - log_term))
        else:
            log_total = log_total + math.log1p(math.exp(log_term - log_total))
    return log_total


def clopper_pearson_upper(failure_units, independent_units,
                          familywise_confidence_ppm, simultaneous_claim_count):
    """One-sided family-adjusted exact upper failure probability.

    Returns the probability as a float in [0, 1]. For k<n it solves
    P_q[X <= k] = alpha/M, equivalent to the one-sided Clopper-Pearson upper
    limit Beta^{-1}(1-alpha/M; k+1, n-k).
    """
    _require_integer(independent_units, "independent_units", 1)
    _require_integer(failure_units, "failure_units", 0, independent_units)
    alpha = bonferroni_alpha(familywise_confidence_ppm, simultaneous_claim_count)
    if failure_units == independent_units:
        return 1.0
    if failure_units == 0:
        return -math.expm1(math.log(alpha) / independent_units)

    target_log_cdf = math.log(alpha)
    lower = 0.0
    upper = 1.0
    for unused in range(100):
        midpoint = (lower + upper) / 2.0
        if _log_binomial_cdf(failure_units, independent_units, midpoint) > target_log_cdf:
            lower = midpoint
        else:
            upper = midpoint
    return upper


def upper_failure_probability_ppm(failure_units, independent_units,
                                  familywise_confidence_ppm, simultaneous_claim_count):
    """Conservatively round the exact upper limit upward to integer ppm."""
    probability = clopper_pearson_upper(
        failure_units, independent_units, familywise_confidence_ppm,
        simultaneous_claim_count
    )
    return min(PPM, int(math.ceil(probability * PPM + 1e-7)))


def minimum_n_zero_fail(target_pass_probability_ppm,
                        familywise_confidence_ppm,
                        simultaneous_claim_count):
    """Exact minimum n for zero failures, using integer ppm inputs.

    The test is (alpha/M) >= p**n. Integer cross multiplication avoids
    floating-point/log rounding at the minimum-n boundary.
    """
    _require_integer(target_pass_probability_ppm, "target_pass_probability_ppm", 1, PPM - 1)
    _require_integer(familywise_confidence_ppm, "familywise_confidence_ppm", 1, PPM - 1)
    _require_integer(simultaneous_claim_count, "simultaneous_claim_count", 1)

    alpha_numerator = PPM - familywise_confidence_ppm
    def enough(n):
        return (alpha_numerator * pow(PPM, n - 1) >=
                simultaneous_claim_count * pow(target_pass_probability_ppm, n))

    lower = 0
    upper = 1
    while not enough(upper):
        lower = upper
        upper *= 2
        if upper > 1000000:
            raise ValueError("required sample size exceeds the supported limit")
    while lower + 1 < upper:
        midpoint = (lower + upper) // 2
        if enough(midpoint):
            upper = midpoint
        else:
            lower = midpoint
    return upper
