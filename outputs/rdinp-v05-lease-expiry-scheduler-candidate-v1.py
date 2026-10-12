"""Arithmetic-only audit for a candidate server-local lease cleanup bound.

This is not a production scheduler, resource controller, or qualification tool.
All timing values use one server-local monotonic millisecond domain.
"""

MAX_SAFE_INTEGER = 9007199254740991


def _safe_nonnegative(value):
    return (type(value) is int and 0 <= value <= MAX_SAFE_INTEGER)


def audit_release_schedule(plan, lease_anchor_ms,
                           max_expiry_to_release_start_ms,
                           release_transaction_bound_ms):
    """Check whether declared scheduler/transaction bounds fit the plan lease.

    ``max_expiry_to_release_start_ms`` is the claimed upper bound from lease
    expiry to the release transaction's start. It must include scheduler poll
    phase, dispatch/run-queue delay, process wake/restart delay, and any other
    delay before release work begins. ``release_transaction_bound_ms`` must
    cover completion of the release's authoritative resource-state transition.

    The result is candidate arithmetic only: it cannot establish that any
    supplied bound is real, that a worker is actually scheduled, or that an
    external controller shares the database transaction.
    """
    errors = []
    if not isinstance(plan, dict):
        plan = {}
    lease_ms = plan.get("resourceLeaseMs")
    budget_ms = plan.get("resourceReleaseBudgetMs")
    declared_relative_deadline_ms = plan.get("resourceReleaseDeadlineMs")

    for name, value in (
        ("leaseAnchorMs", lease_anchor_ms),
        ("resourceLeaseMs", lease_ms),
        ("resourceReleaseBudgetMs", budget_ms),
        ("maxExpiryToReleaseStartMs", max_expiry_to_release_start_ms),
        ("releaseTransactionBoundMs", release_transaction_bound_ms),
    ):
        if not _safe_nonnegative(value):
            errors.append(name + " must be a nonnegative safe integer")
    if _safe_nonnegative(lease_ms) and lease_ms == 0:
        errors.append("resourceLeaseMs must be positive")
    if _safe_nonnegative(budget_ms) and budget_ms == 0:
        errors.append("resourceReleaseBudgetMs must be positive")
    if not _safe_nonnegative(declared_relative_deadline_ms):
        errors.append("resourceReleaseDeadlineMs must be a nonnegative safe integer")

    if errors:
        return _result(errors)

    relative_deadline = lease_ms + budget_ms
    if relative_deadline > MAX_SAFE_INTEGER:
        errors.append("lease plus release budget exceeds the cross-runtime exact integer limit")
    elif declared_relative_deadline_ms != relative_deadline:
        errors.append("plan release deadline must equal lease plus release budget")

    expiry_ms = lease_anchor_ms + lease_ms
    absolute_release_deadline_ms = lease_anchor_ms + declared_relative_deadline_ms
    release_work_ms = max_expiry_to_release_start_ms + release_transaction_bound_ms
    worst_case_release_ms = expiry_ms + release_work_ms
    for label, value in (
        ("absolute lease expiry", expiry_ms),
        ("absolute release deadline", absolute_release_deadline_ms),
        ("expiry-to-release work", release_work_ms),
        ("worst-case release completion", worst_case_release_ms),
    ):
        if value > MAX_SAFE_INTEGER:
            errors.append(label + " exceeds the cross-runtime exact integer limit")

    if release_work_ms > budget_ms:
        errors.append("scheduler wakeup plus release transaction must fit resourceReleaseBudgetMs")

    remaining_ms = (budget_ms - release_work_ms
                    if release_work_ms <= budget_ms else None)
    return _result(
        errors,
        lease_expires_server_monotonic_ms=(expiry_ms if expiry_ms <= MAX_SAFE_INTEGER else None),
        release_deadline_server_monotonic_ms=(absolute_release_deadline_ms
                                              if absolute_release_deadline_ms <= MAX_SAFE_INTEGER
                                              else None),
        worst_case_release_complete_server_monotonic_ms=(worst_case_release_ms
                                                         if worst_case_release_ms <= MAX_SAFE_INTEGER
                                                         else None),
        remaining_release_margin_ms=remaining_ms,
    )


def _result(errors, **values):
    result = {
        "arithmeticallyConsistent": not errors,
        "errors": errors,
        "resourceLeaseProofStatus": "OPEN",
        "schedulerBoundEvidenceStatus": "UNVERIFIED_INPUT",
        "qualificationStatus": "SYNTHETIC_ONLY",
        "fullProtocolQualified": False,
    }
    result.update(values)
    return result
