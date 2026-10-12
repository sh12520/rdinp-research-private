"""Finite-domain executable semantics for the RDINP security-inclusive bound."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, Iterable


@dataclass(frozen=True)
class SecureBoundProfile:
    max_consecutive_losses: int
    retry_interval_ms: int
    max_one_way_delay_ms: int
    max_processing_ms: int
    max_clock_skew_ms: int
    max_security_processing_ms: int
    max_canonical_message_bytes: int

    def validate(self) -> None:
        if self.max_consecutive_losses < 0 or self.retry_interval_ms <= 0:
            raise ValueError("invalid loss/retry bound")
        if min(
            self.max_one_way_delay_ms,
            self.max_processing_ms,
            self.max_clock_skew_ms,
            self.max_security_processing_ms,
        ) < 0:
            raise ValueError("time bounds must be non-negative")
        if self.max_canonical_message_bytes <= 0:
            raise ValueError("message-size bound must be positive")


def transport_bound_ms(profile: SecureBoundProfile) -> int:
    profile.validate()
    return (
        profile.max_consecutive_losses * profile.retry_interval_ms
        + profile.max_one_way_delay_ms
        + profile.max_processing_ms
        + 2 * profile.max_clock_skew_ms
    )


def secure_bound_ms(profile: SecureBoundProfile) -> int:
    return profile.max_security_processing_ms + transport_bound_ms(profile)


def evaluate_path(
    *,
    profile: SecureBoundProfile,
    security_processing_ms: int,
    canonical_message_bytes: int,
    consecutive_losses: int,
    one_way_delay_ms: int,
    processing_ms: int,
    total_clock_uncertainty_ms: int,
    guard_ms: int | None = None,
    admission_formula: str = "secure",
    case_class: str = "in-bound",
) -> Dict[str, object]:
    """Evaluate one path from signing start to receiver processing completion."""
    profile.validate()
    values = (
        security_processing_ms, canonical_message_bytes, consecutive_losses,
        one_way_delay_ms, processing_ms, total_clock_uncertainty_ms,
    )
    if min(values) < 0:
        raise ValueError("case values must be non-negative")
    old_h = transport_bound_ms(profile)
    secure_h = secure_bound_ms(profile)
    guard = secure_h if guard_ms is None else guard_ms
    required = secure_h if admission_formula == "secure" else old_h

    violations = []
    if security_processing_ms > profile.max_security_processing_ms:
        violations.append("SECURITY_PROCESSING_BOUND_EXCEEDED")
    if canonical_message_bytes > profile.max_canonical_message_bytes:
        violations.append("MESSAGE_SIZE_LIMIT_EXCEEDED")
    if consecutive_losses > profile.max_consecutive_losses:
        violations.append("LOSS_BOUND_EXCEEDED")
    if one_way_delay_ms > profile.max_one_way_delay_ms:
        violations.append("DELAY_BOUND_EXCEEDED")
    if processing_ms > profile.max_processing_ms:
        violations.append("PROCESSING_BOUND_EXCEEDED")
    if total_clock_uncertainty_ms > 2 * profile.max_clock_skew_ms:
        violations.append("CLOCK_SKEW_BOUND_EXCEEDED")
    within = not violations

    if canonical_message_bytes > profile.max_canonical_message_bytes:
        admitted = False
        outcome = "REJECTED_BEFORE_CANONICALIZATION"
        reason = "MESSAGE_SIZE_LIMIT_EXCEEDED"
        completion: int | str = ""
        terminal_time = 0
    else:
        admitted = guard >= required
        if not admitted:
            outcome = "REJECTED_BEFORE_SIGN"
            reason = "INSUFFICIENT_TIME_BUDGET"
            completion = ""
            terminal_time = 0
        elif violations:
            outcome = "TERMINATED_AT_GUARD"
            reason = "ASSUMPTION_BOUND_EXCEEDED"
            completion = "" if consecutive_losses > profile.max_consecutive_losses else (
                security_processing_ms
                + consecutive_losses * profile.retry_interval_ms
                + one_way_delay_ms + processing_ms + total_clock_uncertainty_ms
            )
            terminal_time = guard
        else:
            completion = (
                security_processing_ms
                + consecutive_losses * profile.retry_interval_ms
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

    return {
        **asdict(profile),
        "caseClass": case_class,
        "admissionFormula": admission_formula,
        "securityProcessingMs": security_processing_ms,
        "canonicalMessageBytes": canonical_message_bytes,
        "consecutiveLosses": consecutive_losses,
        "oneWayDelayMs": one_way_delay_ms,
        "processingMs": processing_ms,
        "totalClockUncertaintyMs": total_clock_uncertainty_ms,
        "transportBoundMs": old_h,
        "secureBoundMs": secure_h,
        "guardMs": guard,
        "withinAssumptions": int(within),
        "admitted": int(admitted),
        "completionMs": completion,
        "terminalTimeMs": terminal_time,
        "outcome": outcome,
        "reasonCode": reason,
        "injectedViolationClass": ";".join(violations),
        "successClaim": int(outcome == "DELIVERED_AND_PROCESSED"),
        "deadlineViolation": int(terminal_time > guard),
    }


def component_scan(profile: SecureBoundProfile) -> Iterable[Dict[str, object]]:
    """Cover zero, half, maximum and each single-component maximum."""
    m = profile.max_canonical_message_bytes
    maxima = (
        profile.max_security_processing_ms, m, profile.max_consecutive_losses,
        profile.max_one_way_delay_ms, profile.max_processing_ms,
        2 * profile.max_clock_skew_ms,
    )
    points = {(0, min(1, m), 0, 0, 0, 0), maxima}
    points.add(tuple(value // 2 if index != 1 else max(1, value // 2) for index, value in enumerate(maxima)))
    for index in range(len(maxima)):
        point = [0, 1, 0, 0, 0, 0]
        point[index] = maxima[index]
        points.add(tuple(point))
    for s, size, loss, delay, processing, clock in sorted(points):
        yield evaluate_path(
            profile=profile, security_processing_ms=s, canonical_message_bytes=size,
            consecutive_losses=loss, one_way_delay_ms=delay, processing_ms=processing,
            total_clock_uncertainty_ms=clock, case_class="in-bound-component-scan",
        )


def boundary_cases(profile: SecureBoundProfile) -> list[Dict[str, object]]:
    s = profile.max_security_processing_ms
    m = profile.max_canonical_message_bytes
    b = profile.max_consecutive_losses
    d = profile.max_one_way_delay_ms
    p = profile.max_processing_ms
    e2 = 2 * profile.max_clock_skew_ms
    old_h = transport_bound_ms(profile)
    h = secure_bound_ms(profile)
    common = dict(
        profile=profile, canonical_message_bytes=m, consecutive_losses=b,
        one_way_delay_ms=d, processing_ms=p, total_clock_uncertainty_ms=e2,
    )
    return [
        evaluate_path(**common, security_processing_ms=s, guard_ms=h, case_class="secure-exact-bound"),
        evaluate_path(**common, security_processing_ms=s, guard_ms=h - 1, case_class="secure-short-by-1ms"),
        evaluate_path(**common, security_processing_ms=s, guard_ms=old_h, admission_formula="legacy", case_class="legacy-H-guard"),
        evaluate_path(**common, security_processing_ms=s + 1, guard_ms=h, case_class="security-S-plus-1ms"),
        evaluate_path(**common, security_processing_ms=s, guard_ms=h, case_class="size-M-exact"),
        evaluate_path(**(common | {"canonical_message_bytes": m + 1}), security_processing_ms=s, guard_ms=h, case_class="size-M-plus-1B"),
        evaluate_path(**(common | {"consecutive_losses": b + 1}), security_processing_ms=s, guard_ms=h, case_class="loss-B-plus-1"),
        evaluate_path(**(common | {"one_way_delay_ms": d + 1}), security_processing_ms=s, guard_ms=h, case_class="delay-D-plus-1ms"),
        evaluate_path(**(common | {"processing_ms": p + 1}), security_processing_ms=s, guard_ms=h, case_class="processing-P-plus-1ms"),
        evaluate_path(**(common | {"total_clock_uncertainty_ms": e2 + 1}), security_processing_ms=s, guard_ms=h, case_class="clock-2E-plus-1ms"),
    ]
