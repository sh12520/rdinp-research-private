#!/usr/bin/env python3
"""Finite trace enumerator for the draft stop-and-wait B=2 retry claim.

This is a research model, not a unit test, protocol implementation, or network
experiment. It exhaustively enumerates per-operation directional loss words
under the explicitly stated bounded-burst assumptions and prints candidate
timing arithmetic. It intentionally does not model process crashes, arbitrary
delay, unbounded scheduler pauses, concurrent transfers, or host shutdown.
"""

from __future__ import print_function

import json


BURST_BOUND = 2
MAX_ATTEMPTS_FORMULA = (BURST_BOUND + 1) ** 2
ORDINARY_RTO_MS = 250
FRESHNESS_RTO_MS = 80
FRESHNESS_GUARD_MS = 200
EXPIRY_CONFIRMATION_GUARD_MS = 200
RELATIVE_DRIFT_PPB = 100000
STATE_GUARD_MS = 1000
CERTIFICATE_VALIDITY_MS = 10000
V3B_MIN_REMAINING_MS = 8000
SAMPLE_COUNT = 25
SAMPLE_SPACING_MS = 5
MAX_CANDIDATE_CHUNKS = 16
LIFECYCLE_TARGET_AGES_MS = [1000, 7000, 11000]
FRESHNESS_RTO_SENSITIVITY_MS = [60, 70, 80, 85, 88, 89, 90, 250]
MAX_CANDIDATE_BYTES = 8192
RAW_CHUNK_BYTES = 512
MAX_UDP_PAYLOAD_BYTES = 1000


def legal_loss_words(length, burst_bound):
    """Return every D/L word of length with at most burst_bound consecutive L."""
    words = []

    def visit(prefix, current_loss_run):
        if len(prefix) == length:
            words.append(prefix)
            return
        visit(prefix + "D", 0)
        if current_loss_run < burst_bound:
            visit(prefix + "L", current_loss_run + 1)

    visit("", 0)
    return words


def evaluate_attempt_count(attempts, burst_bound):
    request_words = legal_loss_words(attempts, burst_bound)
    trace_pairs = 0
    successful_pairs = 0
    first_counterexample = None
    minimum_requests_delivered = attempts

    for request_word in request_words:
        delivered_request_attempts = [
            index + 1 for index, outcome in enumerate(request_word)
            if outcome == "D"
        ]
        minimum_requests_delivered = min(
            minimum_requests_delivered, len(delivered_request_attempts)
        )
        response_words = legal_loss_words(
            len(delivered_request_attempts), burst_bound
        )
        for response_word in response_words:
            trace_pairs += 1
            successful_attempt = None
            for request_attempt, response_outcome in zip(
                    delivered_request_attempts, response_word):
                if response_outcome == "D":
                    successful_attempt = request_attempt
                    break
            if successful_attempt is not None:
                successful_pairs += 1
            elif first_counterexample is None:
                first_counterexample = {
                    "requestOutcomes": request_word,
                    "responseOutcomesForDeliveredRequests": response_word,
                    "deliveredRequestAttempts": delivered_request_attempts,
                }

    return {
        "attempts": attempts,
        "legalRequestWords": len(request_words),
        "legalDirectionalTracePairs": trace_pairs,
        "successfulTracePairs": successful_pairs,
        "failedTracePairs": trace_pairs - successful_pairs,
        "minimumDeliveredRequests": minimum_requests_delivered,
        "guaranteedUnderModel": first_counterexample is None,
        "firstCounterexample": first_counterexample,
    }


def round_up(value, quantum):
    return ((value + quantum - 1) // quantum) * quantum


def drift_pad_ns(age_ns):
    return (age_ns * RELATIVE_DRIFT_PPB + 999999999) // 1000000000


def ceil_ns_to_ms(value_ns):
    return (value_ns + 999999) // 1000000


def main():
    attempts = [
        evaluate_attempt_count(count, BURST_BOUND)
        for count in range(1, MAX_ATTEMPTS_FORMULA + 1)
    ]
    sufficient = [
        entry["attempts"] for entry in attempts
        if entry["guaranteedUnderModel"]
    ]

    normal_operation_ms = MAX_ATTEMPTS_FORMULA * ORDINARY_RTO_MS
    freshness_operation_ms = MAX_ATTEMPTS_FORMULA * FRESHNESS_RTO_MS
    freshness_operation_ns = freshness_operation_ms * 1000000
    activation_anchor_lag_ns = freshness_operation_ns
    certificate_validity_ns = CERTIFICATE_VALIDITY_MS * 1000000
    freshness_guard_ns = FRESHNESS_GUARD_MS * 1000000
    lifecycle = []
    for target_age_ms in LIFECYCLE_TARGET_AGES_MS:
        client_send_age_ns = target_age_ms * 1000000
        client_completion_age_ns = client_send_age_ns + freshness_operation_ns
        latest_request_arrival_age_ns = (
            client_completion_age_ns + drift_pad_ns(client_completion_age_ns)
        )
        earliest_request_arrival_age_ns = max(
            0,
            client_send_age_ns - activation_anchor_lag_ns -
            drift_pad_ns(client_send_age_ns),
        )
        latest_response_completion_age_ms = target_age_ms + freshness_operation_ms
        remaining_after_guard_ms = (
            certificate_validity_ns - latest_request_arrival_age_ns -
            freshness_guard_ns
        ) // 1000000
        required_expired_age_ns = (
            certificate_validity_ns + EXPIRY_CONFIRMATION_GUARD_MS * 1000000
        )
        lifecycle.append({
            "targetAgeMs": target_age_ms,
            "serverDecisionAgeLowerBoundNs": earliest_request_arrival_age_ns,
            "serverDecisionAgeLowerBoundMs": earliest_request_arrival_age_ns // 1000000,
            "serverDecisionAgeUpperBoundNs": latest_request_arrival_age_ns,
            "serverDecisionAgeUpperBoundMs": ceil_ns_to_ms(latest_request_arrival_age_ns),
            "responseCompletionAgeUpperBoundMs": latest_response_completion_age_ms,
            "remainingValidityAfterGuardMs": remaining_after_guard_ms,
            "atOrAboveV3BAdmissionThreshold": (
                remaining_after_guard_ms >= V3B_MIN_REMAINING_MS
            ),
            "serverMayBeExpiredAtDecision": (
                latest_request_arrival_age_ns >= certificate_validity_ns
            ),
            "serverGuaranteedExpiredAtDecision": (
                earliest_request_arrival_age_ns >= certificate_validity_ns
            ),
            "serverGuaranteedExpiredWithGuard": (
                earliest_request_arrival_age_ns >= required_expired_age_ns
            ),
        })

    freshness_rto_sensitivity = []
    for rto_ms in FRESHNESS_RTO_SENSITIVITY_MS:
        age_ns = (
            LIFECYCLE_TARGET_AGES_MS[0] + MAX_ATTEMPTS_FORMULA * rto_ms
        ) * 1000000
        server_decision_age_ns = age_ns + drift_pad_ns(age_ns)
        remaining_ms = (
            certificate_validity_ns - server_decision_age_ns - freshness_guard_ns
        ) // 1000000
        freshness_rto_sensitivity.append({
            "rtoMs": rto_ms,
            "midServerDecisionAgeUpperBoundNs": server_decision_age_ns,
            "midServerDecisionAgeUpperBoundMsRoundedUp": ceil_ns_to_ms(server_decision_age_ns),
            "remainingAfterGuardMs": remaining_ms,
            "marginOverAdmissionFloorMs": remaining_ms - V3B_MIN_REMAINING_MS,
            "meetsAdmissionFloor": remaining_ms >= V3B_MIN_REMAINING_MS,
        })

    safe_integer_rtos = [
        rto_ms for rto_ms in range(1, 1000)
        if (
            certificate_validity_ns -
            (LIFECYCLE_TARGET_AGES_MS[0] + MAX_ATTEMPTS_FORMULA * rto_ms) * 1000000 -
            drift_pad_ns(
                (LIFECYCLE_TARGET_AGES_MS[0] + MAX_ATTEMPTS_FORMULA * rto_ms) * 1000000
            ) - freshness_guard_ns
        ) >= V3B_MIN_REMAINING_MS * 1000000
    ]

    evidence_operations = 1 + SAMPLE_COUNT + 1  # BEGIN + samples + COMMIT/RESULT
    download_operations = 1 + MAX_CANDIDATE_CHUNKS + 1  # GET + chunks/ACK + RECEIVED
    evidence_bound_ms = evidence_operations * normal_operation_ms
    download_bound_ms = download_operations * normal_operation_ms
    pre_activation_stages_ms = (
        normal_operation_ms +  # CERT_START
        SAMPLE_COUNT * normal_operation_ms +
        (SAMPLE_COUNT - 1) * SAMPLE_SPACING_MS +
        normal_operation_ms +  # FINALIZE_BEGIN
        SAMPLE_COUNT * normal_operation_ms +  # SAMPLE + ACK
        normal_operation_ms +  # COMMIT / RESULT
        normal_operation_ms +  # CANDIDATE_GET / ACK
        MAX_CANDIDATE_CHUNKS * normal_operation_ms +
        normal_operation_ms  # CANDIDATE_RECEIVED / ACK
    )
    last_lifecycle_completion_age_ms = (
        LIFECYCLE_TARGET_AGES_MS[-1] + freshness_operation_ms
    )
    last_server_decision_age_upper_ms = lifecycle[-1]["serverDecisionAgeUpperBoundMs"]
    candidate_state_from_commit_ms = (
        normal_operation_ms +  # COMMIT/RESULT delivery after server acceptance
        download_bound_ms +
        last_server_decision_age_upper_ms +
        normal_operation_ms +  # TRIAL_FINISH
        STATE_GUARD_MS
    )
    candidate_trials_bound_ms = (
        pre_activation_stages_ms +
        last_lifecycle_completion_age_ms +
        normal_operation_ms +
        STATE_GUARD_MS
    )
    candidate_trial_deadline_ms = 190000
    candidate_matrix_bound_ms = (
        3 * candidate_trial_deadline_ms +
        normal_operation_ms +  # matrix FINISH
        30000  # startup/capture drain/state flush allowance
    )

    report = {
        "status": "DRAFT_MODEL_ONLY_NOT_IMPLEMENTED_NOT_TESTED_NOT_FROZEN",
        "modelScope": "one stop-and-wait logical message/ACK operation",
        "assumptions": {
            "burstBoundPerDirection": BURST_BOUND,
            "maxConsecutiveDroppedDatagramsPerDirection": BURST_BOUND,
            "maxAttemptsFormula": "(B+1)^2",
            "successfulRoundTripCompletesWithinConfiguredRto": True,
            "responseMustArriveStrictlyBeforeAttemptDeadline": True,
            "equalityAtRtoDeadlineCountsAsTimeout": True,
            "attemptsAreSequentialStopAndWait": True,
            "eachDeliveredRequestProducesOneResponse": True,
            "responseLossWordRangesOverResponsesToDeliveredRequests": True,
            "noProcessCrashOrUnboundedSchedulerPause": True,
            "serverActivationAnchorLagBoundedByClientOperationDeadline": True,
            "relativeMonotonicDriftIncludedInServerAgeBounds": True,
        },
        "attemptEnumeration": attempts,
        "minimumSufficientAttemptCountInEnumeratedRange": (
            min(sufficient) if sufficient else None
        ),
        "eightAttemptCounterexample": {
            "requestOutcomes": "LLDLLDLL",
            "deliveredRequestAttempts": [3, 6],
            "responseOutcomesForDeliveredRequests": "LL",
            "operationCompletes": False,
        },
        "candidateTiming": {
            "ordinaryRtoMs": ORDINARY_RTO_MS,
            "ordinaryOperationUpperBoundMs": normal_operation_ms,
            "freshnessCriticalRtoMs": FRESHNESS_RTO_MS,
            "freshnessCriticalOperationUpperBoundMs": freshness_operation_ms,
            "freshnessGuardMs": FRESHNESS_GUARD_MS,
            "expiryConfirmationGuardMs": EXPIRY_CONFIRMATION_GUARD_MS,
            "maximumRelativeDriftPpb": RELATIVE_DRIFT_PPB,
            "maximumActivationAnchorLagMs": freshness_operation_ms,
            "certificateValidityMs": CERTIFICATE_VALIDITY_MS,
            "v3bMinimumRemainingMs": V3B_MIN_REMAINING_MS,
            "midObservationTargetAgeMs": LIFECYCLE_TARGET_AGES_MS[0],
            "maximumRtoDenominator": MAX_ATTEMPTS_FORMULA,
            "maximumSafeIntegerRtoMsWithDrift": max(safe_integer_rtos),
            "firstFailingIntegerRtoMsWithDrift": max(safe_integer_rtos) + 1,
            "rtoSensitivity": freshness_rto_sensitivity,
            "lifecycleObservations": lifecycle,
            "postExpiryTargetAgeMs": LIFECYCLE_TARGET_AGES_MS[-1],
            "postExpiryMinimumServerAgeNs": lifecycle[-1]["serverDecisionAgeLowerBoundNs"],
            "postExpiryRequiredServerAgeWithGuardNs": (
                certificate_validity_ns + EXPIRY_CONFIRMATION_GUARD_MS * 1000000
            ),
            "postExpiryMarginBeyondGuardNs": (
                lifecycle[-1]["serverDecisionAgeLowerBoundNs"] -
                certificate_validity_ns - EXPIRY_CONFIRMATION_GUARD_MS * 1000000
            ),
            "postExpiryGuaranteedExpiredWithGuard": lifecycle[-1]["serverGuaranteedExpiredWithGuard"],
            "oldPostExpiryTargetAgeMs": 10200,
            "oldPostExpiryMinimumServerAgeNs": max(
                0,
                10200 * 1000000 - activation_anchor_lag_ns -
                drift_pad_ns(10200 * 1000000),
            ),
            "oldPostExpiryGuaranteedExpired": (
                max(
                    0,
                    10200 * 1000000 - activation_anchor_lag_ns -
                    drift_pad_ns(10200 * 1000000),
                ) >= certificate_validity_ns
            ),
        },
        "candidateResourceDeadlines": {
            "evidenceOperations": evidence_operations,
            "evidenceTransferLowerBoundMs": evidence_bound_ms,
            "evidenceTtlWithGuardMs": evidence_bound_ms + STATE_GUARD_MS,
            "evidenceTtlRoundedTo1sMs": round_up(
                evidence_bound_ms + STATE_GUARD_MS, 1000
            ),
            "downloadOperations": download_operations,
            "candidateDownloadLowerBoundMs": download_bound_ms,
            "candidateDownloadTtlWithGuardMs": download_bound_ms + STATE_GUARD_MS,
            "candidateDownloadTtlRoundedTo1sMs": round_up(
                download_bound_ms + STATE_GUARD_MS, 1000
            ),
            "candidateStateRetentionFromCommitLowerBoundMs": (
                candidate_state_from_commit_ms
            ),
            "candidateStateRetentionProposedMs": 60000,
            "candidateStateRetentionMarginMs": (
                60000 - candidate_state_from_commit_ms
            ),
            "candidateTrialBoundMs": candidate_trials_bound_ms,
            "preActivationStagesMs": pre_activation_stages_ms,
            "lastLifecycleCompletionAgeMs": last_lifecycle_completion_age_ms,
            "candidateTrialDeadlineMs": candidate_trial_deadline_ms,
            "candidateTrialDeadlineMarginMs": (
                candidate_trial_deadline_ms - candidate_trials_bound_ms
            ),
            "candidateMatrixBoundMs": candidate_matrix_bound_ms,
            "candidateMatrixDeadlineMs": 630000,
            "candidateHostSessionTimeoutMs": 660000,
        },
        "candidateWireBudget": {
            "maxCandidateBytes": MAX_CANDIDATE_BYTES,
            "rawChunkBytes": RAW_CHUNK_BYTES,
            "maxChunkCount": MAX_CANDIDATE_BYTES // RAW_CHUNK_BYTES,
            "base64CharsPerFullChunk": ((RAW_CHUNK_BYTES + 2) // 3) * 4,
            "maxUdpPayloadBytes": MAX_UDP_PAYLOAD_BYTES,
            "measuredWorstEnvelopeBytes": 972,
            "remainingEnvelopeMarginBytes": 28,
            "wireSizeValueRequiresRuntimeReassertion": True,
        },
        "notModeled": [
            "cross-operation state-machine transition races",
            "late request arrival after local operation deadline",
            "process crash/restart and boot-id change",
            "TTL cleanup scheduling and filesystem durability",
            "concurrent transfers or pipelined selective repeat",
            "relay/capture process shutdown and tcpdump PID supervision",
            "cross-host terminal common knowledge under partition",
            "actual wireless-network delay/loss distribution",
        ],
    }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
