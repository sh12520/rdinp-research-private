"""Mechanism ablations and counterexamples for the certified deadline."""
from __future__ import annotations

from replicated_resource_timing import calculate_bounds


ABLATIONS = (
    "A01_NORMAL_ONLY_ADMISSION",
    "A02_DROP_SECOND_PROOF_REPLAY",
    "A03_DROP_TERMINAL_ACK",
    "A04_DROP_CLOCK_MARGIN",
    "A05_OPEN_DEADLINE_BOUNDARY",
    "A06_SPLIT_DATA_ACK_LOSS_BUDGET",
)


def evaluate_ablation(profile: dict, ablation_id: str) -> dict:
    if ablation_id not in ABLATIONS:
        raise ValueError(f"unknown ablation: {ablation_id}")
    bounds = calculate_bounds(profile)
    expected = "COMMIT_BY_DEADLINE"
    flawed = "DEADLINE_MISS"
    impact = "DETERMINISTIC_GUARANTEE_INVALID"
    invariant = "withinCertifiedDeadline"
    category = "BOUND_UNDERESTIMATION"

    if ablation_id == "A01_NORMAL_ONLY_ADMISSION":
        correct_actual = bounds.resource_recovery_ms
        flawed_deadline = bounds.normal_ms
        rationale = "single-fault Profile admitted with the fault-free path only"
    elif ablation_id == "A02_DROP_SECOND_PROOF_REPLAY":
        correct_actual = bounds.resource_recovery_ms
        flawed_deadline = bounds.resource_recovery_ms - bounds.proof_delivery_ms
        rationale = "resource restart counted but complete proof replay omitted"
    elif ablation_id == "A03_DROP_TERMINAL_ACK":
        correct_actual = bounds.normal_ms
        flawed_deadline = bounds.normal_ms - bounds.hop_ms
        rationale = "resource persistence confused with end-to-end terminal acknowledgement"
    elif ablation_id == "A04_DROP_CLOCK_MARGIN":
        correct_actual = bounds.certified_deadline_ms
        without_clock = dict(profile)
        without_clock["clockErrorMs"] = 0
        flawed_deadline = calculate_bounds(without_clock).certified_deadline_ms
        rationale = "clock uncertainty removed while the execution still consumes the signed margin"
    elif ablation_id == "A05_OPEN_DEADLINE_BOUNDARY":
        correct_actual = bounds.certified_deadline_ms
        flawed_deadline = bounds.certified_deadline_ms
        expected = "COMMIT_AT_CLOSED_BOUNDARY"
        flawed = "REJECTED_AT_EQUALITY"
        impact = "VALID_EXECUTION_FALSELY_REJECTED"
        invariant = "closedBoundaryHonored"
        category = "BOUNDARY_SEMANTICS"
        rationale = "implementation tests terminalAtMs < deadlineMs rather than <="
    else:
        b = profile["boundedConsecutiveLosses"]
        retry = profile["retryIntervalMs"]
        fragments = bounds.proof_fragments
        correct_actual = bounds.resource_recovery_ms + (8 + 2 * fragments) * b * retry
        flawed_deadline = bounds.certified_deadline_ms
        rationale = "data and ACK failures each receive B attempts although the Profile declares one shared consecutive-loss budget"
        category = "ASSUMPTION_COMPOSITION"

    if ablation_id == "A05_OPEN_DEADLINE_BOUNDARY":
        counterexample = True
        margin = 0
    else:
        counterexample = correct_actual > flawed_deadline
        margin = max(0, correct_actual - flawed_deadline)
        if not counterexample:
            flawed = "NO_DIVERGENCE_IN_THIS_PROFILE"
    return {
        "ablationId": ablation_id, "category": category,
        "correctCertifiedDeadlineMs": bounds.certified_deadline_ms,
        "flawedDeadlineMs": flawed_deadline, "correctActualMs": correct_actual,
        "failureMarginMs": margin, "counterexampleFound": counterexample,
        "expectedOutcome": expected, "flawedOutcome": flawed,
        "violatedInvariant": invariant, "impact": impact, "rationale": rationale,
        "activation": {
            "clockMarginPositive": profile["clockErrorMs"] > 0,
            "lossBudgetPositive": profile["boundedConsecutiveLosses"] > 0,
        },
    }
