"""Candidate arithmetic bridge from group time to member local deadlines.

This does not consume or qualify a clock certificate. The caller must first
establish a trusted common anchor and a whole-run bound on
theta = member_local_ms - coordinator_ms, despite unrelated raw monotonic
clock origins. The input interval must already include drift and timestamp
uncertainty over the complete composition interval.
"""

from group_plan import audit_plan


MAX_SAFE = 9007199254740991


def outward_round_interval_ns(lower_ns, upper_ns):
    """Enclose a nanosecond offset interval in whole milliseconds."""
    if (type(lower_ns) is not int or type(upper_ns) is not int or
            not -MAX_SAFE <= lower_ns <= upper_ns <= MAX_SAFE):
        raise ValueError("invalid signed offset interval")
    return lower_ns // 1000000, -((-upper_ns) // 1000000)


def audit_local_deadline_bridge(plan, lower_offset_ms, upper_offset_ms):
    """Check whether a conservative member cutoff preserves timely liveness.

    Safety: member observation y < D+L implies coordinator time x < D for
    all theta=y-x in [L,U]. Timely liveness for x <= G additionally requires
    G+U < D+L. Equality is insufficient because cutoff is strict.
    """
    plan_result = audit_plan(plan)
    if not plan_result["valid"]:
        raise ValueError("group timing plan invalid: " + "; ".join(plan_result["errors"]))
    if (type(lower_offset_ms) is not int or
            type(upper_offset_ms) is not int or
            not -MAX_SAFE <= lower_offset_ms <= upper_offset_ms <= MAX_SAFE):
        raise ValueError("invalid whole-run member-minus-coordinator interval")
    guard = plan_result["terminalGuardMs"]
    deadline = plan["terminalDeadlineMs"]
    cutoff = deadline + lower_offset_ms
    width = upper_offset_ms - lower_offset_ms
    minimum_deadline = guard + width + 1
    if (not 1 <= cutoff <= MAX_SAFE or width > MAX_SAFE or
            minimum_deadline > MAX_SAFE):
        raise ValueError("derived local deadline or required margin outside safe range")
    return {
        "candidateOnly": True,
        "formalClockQualification": False,
        "offsetIntervalSource": "EXTERNAL_WHOLE_RUN_BOUND_REQUIRED",
        "planId": plan["planId"],
        "coordinatorTerminalGuardMs": guard,
        "coordinatorTerminalDeadlineMs": deadline,
        "memberOffsetLowerMs": lower_offset_ms,
        "memberOffsetUpperMs": upper_offset_ms,
        "memberSafeCutoffMs": cutoff,
        "offsetIntervalWidthMs": width,
        "availableCoordinatorMarginMs": deadline - guard,
        "minimumStrictCoordinatorDeadlineMs": minimum_deadline,
        "algebraicTimelySufficient": guard + upper_offset_ms < cutoff,
    }
