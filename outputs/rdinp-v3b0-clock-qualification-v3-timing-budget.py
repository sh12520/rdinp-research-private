#!/usr/bin/env python3
"""Print draft V3-B0 timing bounds; arithmetic aid only, not a test oracle."""

from __future__ import print_function

import json
import argparse
import sys


BURST_BOUND = 2
MAX_ATTEMPTS = (BURST_BOUND + 1) ** 2
BASE_RTO_MS = 250
ACTIVATION_RTO_CANDIDATE_MS = 80
ATTEMPT_SCHEDULING_GUARD_MS = 200
RELATIVE_DRIFT_PPB = 100000
STATE_COMMIT_GUARD_MS = 1000
EXPIRY_CONFIRMATION_GUARD_MS = 200
MAX_ACTIVATION_SENDTO_RETURN_DELAY_MS = 25
SAMPLE_COUNT = 25
SAMPLE_SPACING_MS = 5
MAX_CANDIDATE_CHUNKS = 16
CERTIFICATE_VALIDITY_MS = 10000
V3B_MIN_REMAINING_MS = 8000
LEGACY_TARGET_AGES_MS = [0, 1000, 9200, 10200]
CANDIDATE_TARGET_AGES_MS = [1000, 7000, 11000]
MAX_OBSERVATION_SEND_JITTER_MS = 25


def retry_bound_ms(rto_ms):
    return MAX_ATTEMPTS * rto_ms


def drift_pad_ns(age_ns):
    return (age_ns * RELATIVE_DRIFT_PPB + 999999999) // 1000000000


def ceil_ns_to_ms(value_ns):
    return (value_ns + 999999) // 1000000


def round_up(value, quantum):
    return ((value + quantum - 1) // quantum) * quantum


def serial_observation_bounds(target_ages_ms, rto_ms, first_completion_ms,
                              activation_anchor_lag_ms):
    rows = []
    previous_completion = first_completion_ms
    activation_anchor_lag_ns = activation_anchor_lag_ms * 1000000
    for target_ms in target_ages_ms:
        earliest_operation_start_ms = target_ms
        latest_operation_start_ms = target_ms + MAX_OBSERVATION_SEND_JITTER_MS
        earliest_scheduled_start_ms = max(earliest_operation_start_ms, previous_completion)
        if earliest_scheduled_start_ms > latest_operation_start_ms:
            raise AssertionError("serial observation cannot fit its send window")
        # An attempt may arrive just before its requester-side RTO expires.
        # Therefore attempt A may reach the server as late as send + A*RTO,
        # not merely send + (A-1)*RTO.
        client_operation_start_age_min_ns = earliest_operation_start_ms * 1000000
        client_operation_start_age_max_ns = latest_operation_start_ms * 1000000
        client_completion_age_ns = (
            latest_operation_start_ms + retry_bound_ms(rto_ms)
        ) * 1000000
        server_upper_age_ns = (
            client_completion_age_ns + drift_pad_ns(client_completion_age_ns)
        )
        server_lower_age_ns = max(
            0,
            client_operation_start_age_min_ns - activation_anchor_lag_ns -
            drift_pad_ns(client_operation_start_age_min_ns),
        )
        response_complete_ms = latest_operation_start_ms + MAX_ATTEMPTS * rto_ms
        rows.append({
            "targetMs": target_ms,
            "clientOperationStartAgeWindowMinMs": earliest_operation_start_ms,
            "clientOperationStartAgeWindowMaxMs": latest_operation_start_ms,
            "clientOperationStartAgeWindowMinNs": client_operation_start_age_min_ns,
            "clientOperationStartAgeWindowMaxNs": client_operation_start_age_max_ns,
            "maxClientOperationStartDelayMs": MAX_OBSERVATION_SEND_JITTER_MS,
            "serialScheduleEarliestStartMs": earliest_scheduled_start_ms,
            "serialScheduleFitsWindow": True,
            "serverDecisionAgeLowerBoundNs": server_lower_age_ns,
            "serverDecisionAgeLowerBoundMs": server_lower_age_ns // 1000000,
            "serverDecisionAgeUpperBoundNs": server_upper_age_ns,
            "serverDecisionAgeUpperBoundMs": ceil_ns_to_ms(server_upper_age_ns),
            "clientCompletionAgeUpperBoundNs": client_completion_age_ns,
            "responseCompleteAgeUpperBoundMs": response_complete_ms,
            "remainingAfter200msGuardLowerBoundNs": (
                CERTIFICATE_VALIDITY_MS * 1000000 - server_upper_age_ns -
                ATTEMPT_SCHEDULING_GUARD_MS * 1000000
            ),
            "expiredBeyond200msGuardLowerBoundNs": (
                server_lower_age_ns -
                (CERTIFICATE_VALIDITY_MS + EXPIRY_CONFIRMATION_GUARD_MS) * 1000000
            ),
        })
        previous_completion = response_complete_ms
    return rows


def main():
    base_round_trip = retry_bound_ms(BASE_RTO_MS)
    evidence_operations = 1 + SAMPLE_COUNT + 1  # BEGIN + SAMPLEs + COMMIT
    candidate_operations = 1 + MAX_CANDIDATE_CHUNKS + 1  # GET + chunks + RECEIVED
    evidence_ttl = evidence_operations * base_round_trip + STATE_COMMIT_GUARD_MS
    candidate_ttl = candidate_operations * base_round_trip + STATE_COMMIT_GUARD_MS

    pre_activation_ms = (
        base_round_trip +
        SAMPLE_COUNT * base_round_trip +
        (SAMPLE_COUNT - 1) * SAMPLE_SPACING_MS +
        base_round_trip +
        SAMPLE_COUNT * base_round_trip +
        base_round_trip +
        base_round_trip +
        MAX_CANDIDATE_CHUNKS * base_round_trip +
        base_round_trip
    )

    activation_rto_bound_ms = retry_bound_ms(ACTIVATION_RTO_CANDIDATE_MS)
    activation_candidate_ms = (
        activation_rto_bound_ms + MAX_ACTIVATION_SENDTO_RETURN_DELAY_MS
    )
    lifecycle = serial_observation_bounds(
        CANDIDATE_TARGET_AGES_MS,
        ACTIVATION_RTO_CANDIDATE_MS,
        activation_candidate_ms,
        activation_candidate_ms,
    )
    last_observation_complete = lifecycle[-1]["responseCompleteAgeUpperBoundMs"]
    last_server_age_upper_ms = lifecycle[-1]["serverDecisionAgeUpperBoundMs"]
    trial_bound = (
        pre_activation_ms +
        last_observation_complete +
        base_round_trip +
        STATE_COMMIT_GUARD_MS
    )
    candidate_state_retention = (
        base_round_trip +
        candidate_operations * base_round_trip +
        last_server_age_upper_ms +
        base_round_trip +
        STATE_COMMIT_GUARD_MS
    )
    matrix_bound = 3 * 190000 + base_round_trip + 30000
    freshness_budget = CERTIFICATE_VALIDITY_MS - V3B_MIN_REMAINING_MS
    validity_ns = CERTIFICATE_VALIDITY_MS * 1000000
    freshness_guard_ns = ATTEMPT_SCHEDULING_GUARD_MS * 1000000
    activation_age_ns = activation_candidate_ms * 1000000
    freshness_after_activation = (
        validity_ns - activation_age_ns - drift_pad_ns(activation_age_ns) -
        freshness_guard_ns
    ) // 1000000
    mid_server_age_ns = lifecycle[0]["serverDecisionAgeUpperBoundNs"]
    mid_remaining_ns = lifecycle[0]["remainingAfter200msGuardLowerBoundNs"]
    mid_remaining_with_guard = (
        mid_remaining_ns
    ) // 1000000
    pre_server_age_ns = lifecycle[1]["serverDecisionAgeUpperBoundNs"]
    pre_remaining_with_guard = (
        validity_ns - pre_server_age_ns - freshness_guard_ns
    ) // 1000000
    post_server_age_lower_ns = lifecycle[-1]["serverDecisionAgeLowerBoundNs"]
    post_required_server_age_ns = (
        CERTIFICATE_VALIDITY_MS + EXPIRY_CONFIRMATION_GUARD_MS
    ) * 1000000
    old_post_target_ns = LEGACY_TARGET_AGES_MS[-1] * 1000000
    old_post_anchor_lag_ns = activation_candidate_ms * 1000000
    old_post_server_age_lower_ns = max(
        0,
        old_post_target_ns - old_post_anchor_lag_ns -
        drift_pad_ns(old_post_target_ns),
    )

    def freshness_remaining_ns(rto_ms):
        age_ns = (
            CANDIDATE_TARGET_AGES_MS[0] + MAX_OBSERVATION_SEND_JITTER_MS +
            retry_bound_ms(rto_ms)
        ) * 1000000
        server_age_ns = age_ns + drift_pad_ns(age_ns)
        return validity_ns - server_age_ns - freshness_guard_ns

    safe_freshness_rtos = [
        rto_ms for rto_ms in range(1, BASE_RTO_MS + 1)
        if freshness_remaining_ns(rto_ms) >= V3B_MIN_REMAINING_MS * 1000000
    ]
    max_freshness_rto_ms = max(safe_freshness_rtos)
    first_unsafe_freshness_rto_ms = max_freshness_rto_ms + 1

    result = {
        "status": "DRAFT_ARITHMETIC_ONLY_NOT_FROZEN_NOT_TESTED",
        "assumptions": {
            "burstBound": BURST_BOUND,
            "maxAttempts": MAX_ATTEMPTS,
            "perAttemptTimeoutIncludesSuccessfulResponse": True,
            "lateBeyondAttemptTimeout": "counts as timeout/retry; deadline overflow fails closed",
            "candidateBlueprintTransferDoesNotStartCertificateValidity": True,
            "activationAndLifecycleRtoAreCandidateOnly": ACTIVATION_RTO_CANDIDATE_MS,
            "maximumActivationSendtoReturnDelayMs": MAX_ACTIVATION_SENDTO_RETURN_DELAY_MS,
        },
        "baseOperationRtoMs": BASE_RTO_MS,
        "baseLogicalOperationBoundMs": base_round_trip,
        "freshness": {
            "certificateValidityMs": CERTIFICATE_VALIDITY_MS,
            "v3bMinimumRemainingMs": V3B_MIN_REMAINING_MS,
            "availableAgeBudgetMs": freshness_budget,
            "maximumRelativeDriftPpb": RELATIVE_DRIFT_PPB,
            "activationAckBoundMs": activation_candidate_ms,
            "maxActivationSendtoReturnDelayMs": MAX_ACTIVATION_SENDTO_RETURN_DELAY_MS,
            "activationRemainingAfter200msGuardNs": (
                validity_ns - activation_age_ns - drift_pad_ns(activation_age_ns) -
                freshness_guard_ns
            ),
            "activationRemainingAfter200msGuardMs": freshness_after_activation,
            "maxObservationOperationStartDelayMs": MAX_OBSERVATION_SEND_JITTER_MS,
            "maximumIntegerRtoUnderObservationWindowMs": max_freshness_rto_ms,
            "firstUnsafeIntegerRtoUnderObservationWindowMs": first_unsafe_freshness_rto_ms,
            "rtoSensitivityAfter200msGuardNs": {
                str(rto_ms): freshness_remaining_ns(rto_ms)
                for rto_ms in (60, 70, 80, 85, 86, 87, 88, 89, 90, 250)
            },
            "midServerDecisionAgeBoundNs": mid_server_age_ns,
            "midServerDecisionAgeBoundMsRoundedUp": ceil_ns_to_ms(mid_server_age_ns),
            "midRemainingAfter200msGuardNs": mid_remaining_ns,
            "midRemainingAfter200msGuardMs": mid_remaining_with_guard,
            "midAdmissionMarginOver8000msNs": (
                mid_remaining_ns - V3B_MIN_REMAINING_MS * 1000000
            ),
            "preServerDecisionAgeBoundNs": pre_server_age_ns,
            "preServerDecisionAgeBoundMsRoundedUp": ceil_ns_to_ms(pre_server_age_ns),
            "preRemainingAfter200msGuardMs": pre_remaining_with_guard,
            "postExpiryTargetAgeMs": CANDIDATE_TARGET_AGES_MS[-1],
            "postExpiryMinimumServerDecisionAgeNs": post_server_age_lower_ns,
            "postExpiryRequiredServerAgeWithGuardNs": post_required_server_age_ns,
            "postExpiryGuaranteedExpiredWithGuard": (
                post_server_age_lower_ns >= post_required_server_age_ns
            ),
            "oldPostExpiryTargetAgeMs": LEGACY_TARGET_AGES_MS[-1],
            "oldPostExpiryMinimumServerDecisionAgeNs": old_post_server_age_lower_ns,
            "oldPostExpiryGuaranteedExpired": (
                old_post_server_age_lower_ns >= validity_ns
            ),
        },
        "transferTtlMs": {
            "evidenceLowerBoundPlus1000msGuard": evidence_ttl,
            "evidenceTtlRoundedTo1sMs": round_up(evidence_ttl, 1000),
            "candidateLowerBoundPlus1000msGuard": candidate_ttl,
            "candidateTtlRoundedTo1sMs": round_up(candidate_ttl, 1000),
            "candidateStateRetentionFromCommitLowerBound": candidate_state_retention,
            "candidateStateRetentionProposedMs": 60000,
        },
        "candidateLifecycleSchedule": {
            "issueObservation": "local endpoint checks at activation; no serialized RPC",
            "maximumServerActivationAnchorLagMs": activation_candidate_ms,
            "maxActivationSendtoReturnDelayMs": MAX_ACTIVATION_SENDTO_RETURN_DELAY_MS,
            "clientOperationStartWindowRule": "[targetAgeMs, targetAgeMs + maxClientOperationStartDelayMs]",
            "observations": lifecycle,
        },
        "trialBudgetMs": {
            "preActivationStages": pre_activation_ms,
            "lastLifecycleCompletionAge": last_observation_complete,
            "trialFinishBound": base_round_trip,
            "stateCommitGuard": STATE_COMMIT_GUARD_MS,
            "totalCandidateBound": trial_bound,
            "candidatePerCertificateDeadline": 190000,
            "remainingMargin": 190000 - trial_bound,
        },
        "matrixBudgetMs": {
            "threeTrialsAndFinishAndStartupTeardown": matrix_bound,
            "candidateMatrixDeadline": 630000,
            "candidateHostSessionTimeout": 660000,
        },
        "legacyScheduleCounterexample": {
            "preExpiryTargetMs": LEGACY_TARGET_AGES_MS[2],
            "serverDecisionAgeUpperBoundAt250msRto": (
                LEGACY_TARGET_AGES_MS[2] +
                MAX_ATTEMPTS * BASE_RTO_MS +
                ceil_ns_to_ms(drift_pad_ns(
                    (LEGACY_TARGET_AGES_MS[2] + MAX_ATTEMPTS * BASE_RTO_MS) * 1000000
                ))
            ),
            "wouldCross10sExpiryUnderBound": True,
            "postExpiryTargetMs": LEGACY_TARGET_AGES_MS[-1],
            "postExpiryMinimumServerAgeAt80msRtoNs": old_post_server_age_lower_ns,
            "postExpiryGuaranteedExpiredAt80msRto": (
                old_post_server_age_lower_ns >= validity_ns
            ),
        },
    }
    checks = {
        "activationAdmissionAfterGuard": freshness_after_activation >= V3B_MIN_REMAINING_MS,
        "midAdmissionAfterGuard": mid_remaining_ns >= V3B_MIN_REMAINING_MS * 1000000,
        "preExpiryRemainsValidAfterGuard": (
            lifecycle[1]["remainingAfter200msGuardLowerBoundNs"] > 0
        ),
        "postExpiryGuaranteedPastExpiryGuard": (
            lifecycle[2]["expiredBeyond200msGuardLowerBoundNs"] >= 0
        ),
        "serialObservationWindowsFeasible": all(
            row["serialScheduleFitsWindow"] for row in lifecycle
        ),
        "candidate80msRtoMeetsMidAdmission": (
            freshness_remaining_ns(ACTIVATION_RTO_CANDIDATE_MS) >=
            V3B_MIN_REMAINING_MS * 1000000
        ),
        "firstUnsafe87msRtoFailsMidAdmission": (
            freshness_remaining_ns(first_unsafe_freshness_rto_ms) <
            V3B_MIN_REMAINING_MS * 1000000
        ),
        "trialBudgetFitsCandidateDeadline": trial_bound <= 190000,
        "candidateStateRetentionFits": candidate_state_retention <= 60000,
    }
    if not all(checks.values()):
        raise AssertionError("one or more candidate timing gates do not fit")
    expected_mid_upper_ns = 1745174500
    expected_mid_margin_ns = 54825500
    expected_post_expiry_margin_ns = 53900000
    if mid_server_age_ns != expected_mid_upper_ns:
        raise AssertionError("MID server-age upper bound changed unexpectedly")
    if mid_remaining_ns - V3B_MIN_REMAINING_MS * 1000000 != expected_mid_margin_ns:
        raise AssertionError("MID admission margin changed unexpectedly")
    if lifecycle[2]["expiredBeyond200msGuardLowerBoundNs"] != expected_post_expiry_margin_ns:
        raise AssertionError("POST_EXPIRY confirmation margin changed unexpectedly")
    if max_freshness_rto_ms != 86 or first_unsafe_freshness_rto_ms != 87:
        raise AssertionError("RTO boundary under the candidate send window changed unexpectedly")
    result["candidateTimingChecks"] = checks
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="optional report path; refuses overwrite")
    args = parser.parse_args()
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)


if __name__ == "__main__":
    main()
