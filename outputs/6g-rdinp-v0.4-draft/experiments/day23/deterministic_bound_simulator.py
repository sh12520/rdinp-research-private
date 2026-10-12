"""Finite-domain executable semantics for the RDINP directional bound."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, Iterable


@dataclass(frozen=True)
class BoundProfile:
    max_consecutive_losses: int
    retry_interval_ms: int
    max_one_way_delay_ms: int
    max_processing_ms: int
    max_clock_skew_ms: int

    def validate(self) -> None:
        if self.max_consecutive_losses < 0:
            raise ValueError("max_consecutive_losses must be non-negative")
        if self.retry_interval_ms <= 0:
            raise ValueError("retry_interval_ms must be positive")
        if min(self.max_one_way_delay_ms, self.max_processing_ms, self.max_clock_skew_ms) < 0:
            raise ValueError("delay, processing and clock skew must be non-negative")


def directional_bound_ms(profile: BoundProfile) -> int:
    profile.validate()
    return (
        profile.max_consecutive_losses * profile.retry_interval_ms
        + profile.max_one_way_delay_ms
        + profile.max_processing_ms
        + 2 * profile.max_clock_skew_ms
    )


def evaluate_path(
    *,
    profile: BoundProfile,
    consecutive_losses: int,
    one_way_delay_ms: int,
    processing_ms: int,
    total_clock_uncertainty_ms: int,
    guard_ms: int | None = None,
    case_class: str = "in-bound",
) -> Dict[str, object]:
    """Evaluate one message path under a local deadline guard.

    An assumption violation never becomes a protocol success. The receiver or
    sender times out at the admitted guard, giving a deterministic terminal
    result even when the environment exceeds the guaranteed model.
    """

    profile.validate()
    if min(consecutive_losses, one_way_delay_ms, processing_ms, total_clock_uncertainty_ms) < 0:
        raise ValueError("case values must be non-negative")
    bound = directional_bound_ms(profile)
    guard = bound if guard_ms is None else guard_ms
    admitted = guard >= bound

    if not admitted:
        outcome = "REJECTED_BEFORE_SEND"
        reason = "INSUFFICIENT_TIME_BUDGET"
        completion = ""
        terminal_time = 0
        within = (
            consecutive_losses <= profile.max_consecutive_losses
            and one_way_delay_ms <= profile.max_one_way_delay_ms
            and processing_ms <= profile.max_processing_ms
            and total_clock_uncertainty_ms <= 2 * profile.max_clock_skew_ms
        )
        violation_class = ""
    else:
        violations = []
        if consecutive_losses > profile.max_consecutive_losses:
            violations.append("LOSS_BOUND_EXCEEDED")
        if one_way_delay_ms > profile.max_one_way_delay_ms:
            violations.append("DELAY_BOUND_EXCEEDED")
        if processing_ms > profile.max_processing_ms:
            violations.append("PROCESSING_BOUND_EXCEEDED")
        if total_clock_uncertainty_ms > 2 * profile.max_clock_skew_ms:
            violations.append("CLOCK_SKEW_BOUND_EXCEEDED")
        within = not violations
        if violations:
            outcome = "TERMINATED_AT_GUARD"
            reason = "ASSUMPTION_BOUND_EXCEEDED"
            violation_class = ";".join(violations)
            completion = "" if consecutive_losses > profile.max_consecutive_losses else (
                consecutive_losses * profile.retry_interval_ms
                + one_way_delay_ms + processing_ms + total_clock_uncertainty_ms
            )
            terminal_time = guard
        else:
            violation_class = ""
            completion = (
                consecutive_losses * profile.retry_interval_ms
                + one_way_delay_ms + processing_ms + total_clock_uncertainty_ms
            )
            if completion <= guard:
                outcome = "DELIVERED_AND_PROCESSED"
                reason = "BOUND_SATISFIED"
                terminal_time = completion
            else:
                outcome = "TERMINATED_AT_GUARD"
                reason = "TIME_BUDGET_EXCEEDED"
                terminal_time = guard

    result = {
        **asdict(profile),
        "caseClass": case_class,
        "consecutiveLosses": consecutive_losses,
        "oneWayDelayMs": one_way_delay_ms,
        "processingMs": processing_ms,
        "totalClockUncertaintyMs": total_clock_uncertainty_ms,
        "calculatedBoundMs": bound,
        "guardMs": guard,
        "withinAssumptions": int(within),
        "admitted": int(admitted),
        "completionMs": completion,
        "terminalTimeMs": terminal_time,
        "outcome": outcome,
        "reasonCode": reason,
        "injectedViolationClass": violation_class,
        "successClaim": int(outcome == "DELIVERED_AND_PROCESSED"),
        "deadlineViolation": int(terminal_time > guard),
    }
    return result


def unique_points(maximum: int) -> tuple[int, ...]:
    return tuple(sorted({0, maximum // 2, maximum}))


def enumerate_in_bound(profile: BoundProfile) -> Iterable[Dict[str, object]]:
    for losses in range(profile.max_consecutive_losses + 1):
        for delay in unique_points(profile.max_one_way_delay_ms):
            for processing in unique_points(profile.max_processing_ms):
                for clock in unique_points(2 * profile.max_clock_skew_ms):
                    yield evaluate_path(
                        profile=profile,
                        consecutive_losses=losses,
                        one_way_delay_ms=delay,
                        processing_ms=processing,
                        total_clock_uncertainty_ms=clock,
                        case_class="in-bound-grid",
                    )


def boundary_cases(profile: BoundProfile) -> list[Dict[str, object]]:
    b = profile.max_consecutive_losses
    d = profile.max_one_way_delay_ms
    p = profile.max_processing_ms
    e2 = 2 * profile.max_clock_skew_ms
    h = directional_bound_ms(profile)
    return [
        evaluate_path(profile=profile, consecutive_losses=b, one_way_delay_ms=d, processing_ms=p, total_clock_uncertainty_ms=e2, guard_ms=h, case_class="exact-bound"),
        evaluate_path(profile=profile, consecutive_losses=b, one_way_delay_ms=d, processing_ms=p, total_clock_uncertainty_ms=e2, guard_ms=h-1, case_class="short-by-1ms"),
        evaluate_path(profile=profile, consecutive_losses=b+1, one_way_delay_ms=d, processing_ms=p, total_clock_uncertainty_ms=e2, guard_ms=h, case_class="loss-B-plus-1"),
        evaluate_path(profile=profile, consecutive_losses=b, one_way_delay_ms=d+1, processing_ms=p, total_clock_uncertainty_ms=e2, guard_ms=h, case_class="delay-D-plus-1ms"),
        evaluate_path(profile=profile, consecutive_losses=b, one_way_delay_ms=d, processing_ms=p+1, total_clock_uncertainty_ms=e2, guard_ms=h, case_class="processing-P-plus-1ms"),
        evaluate_path(profile=profile, consecutive_losses=b, one_way_delay_ms=d, processing_ms=p, total_clock_uncertainty_ms=e2+1, guard_ms=h, case_class="clock-2E-plus-1ms"),
    ]
