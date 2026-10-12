#!/usr/bin/env python3
"""Check how retry-timer dispatch lag interacts with A*RTO fixed deadlines.

Pure integer arithmetic over the registered A=9/B=2 worst loss word. This is
not a network, timer, endpoint, or scheduler measurement. Writes a new snapshot
and refuses to overwrite it.
"""
from __future__ import print_function

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-retry-dispatch-slack-check-v3-20260923.json"
RETRY_RESULT = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-retry-idempotency-model-result-20260923.json"
RETRY_SOURCE = ROOT / "outputs" / "rdinp-v3b0-retry-idempotency-model.py"
BUDGET_RESULT = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-observation-window-model-result-v3-20260923.json"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def max_loss_run(word):
    run = best = 0
    for symbol in word:
        if symbol == "L":
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def completion_offset_ns(attempts, rto_ns, lag_per_retry_ns, response_slack_ns):
    # Worst trace consumes attempts 1..A and needs a response on attempt A.
    retry_transitions = attempts - 1
    return retry_transitions * rto_ns + retry_transitions * lag_per_retry_ns + (rto_ns - response_slack_ns)


def max_lag_for_strict_deadline(attempts, response_slack_ns, extra_deadline_reserve_ns):
    # Completion offset must be strictly less than A*RTO + reserve.
    numerator = extra_deadline_reserve_ns + response_slack_ns - 1
    return max(-1, numerator // (attempts - 1))


def main():
    if OUTPUT.exists():
        raise SystemExit("refusing to overwrite {}".format(OUTPUT))

    retry = read_json(RETRY_RESULT)
    budget = read_json(BUDGET_RESULT)
    loss = retry["lossMatrix"]
    a8 = next(item for item in loss if item["attempts"] == 8)
    a9 = next(item for item in loss if item["attempts"] == 9)
    assumptions = retry["assumptions"]
    attempts = int(assumptions["maximumAttempts"])
    rto_ns = int(assumptions["rtoNs"])
    deadline_ns = int(assumptions["operationDeadlineNs"])
    burst = int(assumptions["maximumConsecutiveDropsPerDirection"])
    if attempts != 9 or deadline_ns != attempts * rto_ns:
        raise SystemExit("retry model and fixed A*RTO deadline disagree")

    request_word = "LLDLLDLLD"
    response_word = "LLD"  # response outcomes only for delivered requests 3, 6, 9
    checks = {
        "requestLossTraceRespectsBurstBound": max_loss_run(request_word) <= burst,
        "responseLossTraceRespectsBurstBound": max_loss_run(response_word) <= burst,
        "registeredA9ModelHasNoLossWordFailures": a9["failedPairs"] == 0,
        "registeredA8CounterexampleStillPresent": a8["failedPairs"] > 0,
    }

    one_ns_slack = 1
    zero_lag_completion = completion_offset_ns(attempts, rto_ns, 0, one_ns_slack)
    one_ns_lag_completion = completion_offset_ns(attempts, rto_ns, 1, one_ns_slack)
    checks["zeroTimerLagWithOneNsResponseSlackFinishesBeforeDeadline"] = zero_lag_completion < deadline_ns
    checks["oneNsPerRetryLagWithOneNsResponseSlackMissesDeadline"] = one_ns_lag_completion >= deadline_ns

    # A bounded successful RTT, not a whole extra RTO, is all the final attempt
    # needs before the immutable operation deadline. Check the exact residual
    # budget at every scheduled attempt for a nontrivial passing boundary case.
    example_slack_ns = 1000000
    example_lag_ns = max_lag_for_strict_deadline(attempts, example_slack_ns, 0)
    example_rmax_ns = rto_ns - example_slack_ns
    attempt_budget_rows = []
    for attempt in range(1, attempts + 1):
        send_offset_ns = (attempt - 1) * (rto_ns + example_lag_ns)
        remaining_ns = deadline_ns - send_offset_ns
        required_after_send_ns = (attempts - attempt) * (rto_ns + example_lag_ns) + example_rmax_ns
        attempt_budget_rows.append({
            "attempt": attempt,
            "sendOffsetFromOperationStartNs": send_offset_ns,
            "remainingUntilOperationDeadlineNs": remaining_ns,
            "worstCaseRemainingToSuccessNs": required_after_send_ns,
            "strictCompletionMarginNs": remaining_ns - required_after_send_ns,
            "remainingBudgetIsStrictlySufficient": remaining_ns > required_after_send_ns,
        })
    retry_dispatch_budget_rows = []
    for next_attempt in range(2, attempts + 1):
        previous_send_offset_ns = (next_attempt - 2) * (rto_ns + example_lag_ns)
        previous_timeout_offset_ns = previous_send_offset_ns + rto_ns
        available_before_dispatch_ns = deadline_ns - previous_timeout_offset_ns
        required_before_dispatch_ns = (
            example_lag_ns +
            (attempts - next_attempt) * (rto_ns + example_lag_ns) +
            example_rmax_ns
        )
        retry_dispatch_budget_rows.append({
            "nextAttempt": next_attempt,
            "timeoutOffsetFromOperationStartNs": previous_timeout_offset_ns,
            "availableUntilOperationDeadlineNs": available_before_dispatch_ns,
            "worstCaseRemainingIncludingThisDispatchNs": required_before_dispatch_ns,
            "strictCompletionMarginNs": available_before_dispatch_ns - required_before_dispatch_ns,
            "remainingBudgetIsStrictlySufficient": available_before_dispatch_ns > required_before_dispatch_ns,
        })
    checks["worstCaseResidualBudgetIsStrictlySufficientAtEveryAttempt"] = all(
        row["remainingBudgetIsStrictlySufficient"] for row in attempt_budget_rows
    )
    checks["retryDispatchReserveIsStrictlySufficientAtEveryTimeout"] = all(
        row["remainingBudgetIsStrictlySufficient"] for row in retry_dispatch_budget_rows
    )
    final_attempt_row = attempt_budget_rows[-1]
    checks["boundedResponseFitsFinalAttemptWithoutFullRto"] = (
        final_attempt_row["remainingUntilOperationDeadlineNs"] > example_rmax_ns and
        final_attempt_row["remainingUntilOperationDeadlineNs"] < rto_ns
    )
    checks["residualMarginEqualsResponseSlackMinusEightDispatchLags"] = all(
        row["strictCompletionMarginNs"] == example_slack_ns - (attempts - 1) * example_lag_ns
        for row in attempt_budget_rows
    )

    freshness = budget["freshness"]
    candidate_extra_reserve_ns = int(freshness["midAdmissionMarginOver8000msNs"])
    target_age_ns = int(budget["candidateLifecycleSchedule"]["observations"][0]["targetMs"]) * 1000000
    start_window_ns = int(freshness["maxObservationOperationStartDelayMs"]) * 1000000
    base_client_age_ns = target_age_ns + start_window_ns + attempts * rto_ns
    validity_ns = int(freshness["certificateValidityMs"]) * 1000000
    minimum_remaining_ns = int(freshness["v3bMinimumRemainingMs"]) * 1000000
    rho_ppb = int(freshness["maximumRelativeDriftPpb"])
    guard_ns = 200000000

    def remaining_for_age_reserve(extra_ns):
        age_ns = base_client_age_ns + extra_ns
        drift_ns = (age_ns * rho_ppb + 999999999) // 1000000000
        return validity_ns - age_ns - drift_ns - guard_ns

    if remaining_for_age_reserve(0) != int(freshness["midRemainingAfter200msGuardNs"]):
        raise SystemExit("independent MID base-age recomputation disagrees with saved timing model")
    low, high = 0, validity_ns
    while low < high:
        middle = (low + high + 1) // 2
        if remaining_for_age_reserve(middle) >= minimum_remaining_ns:
            low = middle
        else:
            high = middle - 1
    max_age_reserve_ns = low
    reserve_rows = []
    for response_slack_ns, deadline_reserve_ns, label in (
        (1, 0, "only strict-before-RTO, no response slack and no deadline extension"),
        (1000000, 0, "1 ms guaranteed response slack, no deadline extension"),
        (10000000, 0, "10 ms guaranteed response slack, no deadline extension"),
        (1, 1000000, "1 ns response slack and 1 ms operation reserve"),
        (1, 10000000, "1 ns response slack and 10 ms operation reserve"),
        (1, max_age_reserve_ns, "1 ns response slack and all remaining MID reserve (arithmetic ceiling only)"),
    ):
        lag = max_lag_for_strict_deadline(attempts, response_slack_ns, deadline_reserve_ns)
        if lag >= 0:
            actual_offset = completion_offset_ns(attempts, rto_ns, lag, response_slack_ns)
            next_offset = completion_offset_ns(attempts, rto_ns, lag + 1, response_slack_ns)
            passes_at_lag = actual_offset < deadline_ns + deadline_reserve_ns
            fails_next = next_offset >= deadline_ns + deadline_reserve_ns
        else:
            actual_offset = None
            next_offset = completion_offset_ns(attempts, rto_ns, 0, response_slack_ns)
            passes_at_lag = False
            fails_next = next_offset >= deadline_ns + deadline_reserve_ns
        reserve_rows.append({
            "case": label,
            "guaranteedResponseSlackNs": response_slack_ns,
            "additionalOperationDeadlineReserveNs": deadline_reserve_ns,
            "maxConstantTimerDispatchLagPerRetryNs": lag,
            "completionOffsetAtMaxLagNs": actual_offset,
            "completionOffsetAtNextLagNs": next_offset,
            "maxLagStrictlyPasses": passes_at_lag,
            "nextLagFails": fails_next,
        })
    checks["strictBoundaryRowsAreMaximal"] = all(
        row["maxLagStrictlyPasses"] and row["nextLagFails"] for row in reserve_rows
    )
    checks["noPositiveUniversalLagWithoutFixedResponseSlack"] = reserve_rows[0]["maxConstantTimerDispatchLagPerRetryNs"] == 0
    checks["midReserveMatchesCandidateArithmetic"] = (
        candidate_extra_reserve_ns == 54825500 and max_age_reserve_ns == 54820017 and
        remaining_for_age_reserve(max_age_reserve_ns) == minimum_remaining_ns and
        remaining_for_age_reserve(max_age_reserve_ns + 1) < minimum_remaining_ns
    )

    if not all(checks.values()):
        raise SystemExit("retry dispatch slack check failed: {}".format(checks))

    result = {
        "status": "PASS_INTEGER_SENSITIVITY_CHECK_NOT_RUNTIME_EVIDENCE",
        "generatedOn": "2026-09-23",
        "scope": "Isolated retry-timer dispatch-lag sensitivity on the registered worst A=9 loss trace; no endpoint, timer, network, or scheduler was executed.",
        "inputs": {
            "retryModelResultSha256": sha256(RETRY_RESULT),
            "retryModelSourceSha256": sha256(RETRY_SOURCE),
            "candidateTimingResultSha256": sha256(BUDGET_RESULT),
            "checkerSha256": sha256(Path(__file__).resolve()),
        },
        "registeredRetryModel": {
            "burstBoundPerDirection": burst,
            "maxAttempts": attempts,
            "rtoNs": rto_ns,
            "fixedOperationDeadlineNs": deadline_ns,
            "a9LossWordPairs": a9["directionalLossTracePairs"],
            "a9FailedPairs": a9["failedPairs"],
            "a8Counterexample": a8["firstCounterexample"],
        },
        "worstRegisteredTrace": {
            "requestOutcomesByAttempt": request_word,
            "responseOutcomesForDeliveredRequests": response_word,
            "deliveredRequestAttempts": [3, 6, 9],
            "lostResponseAttempts": [3, 6],
            "lastSuccessfulResponseAttempt": 9,
            "retryTimerTransitionsBeforeAttempt9": attempts - 1,
            "responseLatencyBound": "strictly less than RTO, with no positive minimum slack stated",
        },
        "residualAttemptBudgetExample": {
            "rtoNs": rto_ns,
            "maxAttempts": attempts,
            "guaranteedResponseSlackNs": example_slack_ns,
            "maxRetryDispatchLagNs": example_lag_ns,
            "maxSuccessfulResponseLatencyNs": example_rmax_ns,
            "attempts": attempt_budget_rows,
            "retryDispatches": retry_dispatch_budget_rows,
            "interpretation": "At the registered strict boundary, attempt 9 has enough time for the bounded successful response but less than a full RTO. The global operation deadline therefore takes precedence over the last attempt's per-attempt RTO deadline.",
        },
        "timingEquation": {
            "completionOffsetNs": "A*RTO + (A-1)*dispatchLagPerRetry - responseSlack",
            "worstCaseCompletionFromOperationStartNs": "(A-1)*(RTO+D)+Rmax",
            "strictDeadlineConditionWithReserve": "(A-1)*(RTO+D)+Rmax < A*RTO + E; equivalently (A-1)*D + Rmax < RTO + E",
            "strictSuccessCondition": "(A-1)*dispatchLagPerRetry < responseSlack + extraOperationDeadlineReserve",
            "requiredRemainingAfterAttemptJSend": "(A-j)*(RTO + D) + Rmax; the completion must remain strictly before the fixed operation deadline",
            "requiredRemainingAtTimeoutBeforeRetryJ": "D + (A-j)*(RTO + D) + Rmax; D is the bounded timeout-to-next-sendto-return interval",
            "perAttemptDeadline": "min(sendtoReturn + RTO, operationDeadline)",
            "dispatchLagNsAllowedWithoutExtraDeadlineReserveWhenOnlyResponseIsStrictlyBeforeRto": 0,
            "interpretation": "Because 'response < RTO' permits a response arbitrarily close to RTO, no positive per-retry dispatch lag is guaranteed to preserve the fixed A*RTO deadline unless a quantitative response slack or deadline reserve is added.",
        },
        "boundaryRows": reserve_rows,
        "midFreshnessHeadroom": {
            "publishedMarginOver8000msNs": candidate_extra_reserve_ns,
            "maxOneTimeExtraAgeReserveAfterDriftRoundingNs": max_age_reserve_ns,
            "warning": "The latter is an arithmetic ceiling for one total added age reserve, not a recommended retry lag; spending all of it leaves zero admission margin and ignores other unmodeled work.",
        },
        "checks": checks,
        "limitations": [
            "The dispatch-lag model assumes the same nonnegative lag on each of the eight retry-timer transitions and a separately bounded successful-response slack; other lag distributions need their own model.",
            "This does not establish a host scheduler bound or show that any measured Day55 jitter applies to V3-B0.",
            "The registered loss-word result remains conditional; this check exposes a timing precondition that must be added to the theorem/plan or handled by a larger operation deadline.",
        ],
    }
    with OUTPUT.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"status": result["status"], "checks": checks,
                      "output": str(OUTPUT), "sha256": sha256(OUTPUT)},
                     ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
