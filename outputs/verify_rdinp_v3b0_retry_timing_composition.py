#!/usr/bin/env python3
"""Compose bounded-loss retry words with a strict end-to-end deadline.

This is a finite abstract model, not runtime or host qualification. It reuses
the loss-word abstraction and ACK-to-attempt over-approximation in
rdinp-v3b0-retry-idempotency-model.py, then assigns integer-nanosecond upper
bounds to retry dispatch lag and fully validated response completion.
"""
from __future__ import print_function

import argparse
import hashlib
import itertools
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
LOSS_MODEL_SOURCE = HERE / "rdinp-v3b0-retry-idempotency-model.py"
LOSS_MODEL_RESULT = HERE / "rdinp-v3b0-clock-qualification-v3-retry-idempotency-model-result-20260923.json"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-clock-qualification-v3-timed-loss-composition-v1-20260923.json"
BURST_BOUND = 2
RTO_NS = 80_000_000
MAX_ATTEMPTS = 9


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def legal_loss_words(length, burst_bound):
    """Enumerate D/L words with no run of L longer than burst_bound."""
    words = []

    def visit(prefix, loss_run):
        if len(prefix) == length:
            words.append(prefix)
            return
        visit(prefix + "D", 0)
        if loss_run < burst_bound:
            visit(prefix + "L", loss_run + 1)

    visit("", 0)
    return words


def summarize_attempt_count(attempts, profile):
    rto_ns = profile["rtoNs"]
    dispatch_lag_ns = profile["maxRetryDispatchLagNs"]
    response_bound_ns = profile["maxValidatedResponseCompletionNs"]
    operation_deadline_ns = attempts * rto_ns
    request_words = legal_loss_words(attempts, BURST_BOUND)

    pair_count = 0
    no_ack_pairs = 0
    success_pairs = 0
    mapping_count = 0
    timely_mapping_count = 0
    not_sent_mapping_count = 0
    deadline_equal_or_late_count = 0
    attempt_cutoff_equal_or_late_count = 0
    first_ack_histogram = Counter()
    latest_completion_ns = None
    latest_case = None
    minimum_deadline_margin_ns = None
    minimum_attempt_cutoff_margin_ns = None

    for request_word in request_words:
        delivered_attempts = tuple(
            index + 1 for index, outcome in enumerate(request_word)
            if outcome == "D"
        )
        response_words = legal_loss_words(len(delivered_attempts), BURST_BOUND)

        for response_word in response_words:
            pair_count += 1
            successful_positions = sum(1 for outcome in response_word if outcome == "D")
            if successful_positions == 0:
                no_ack_pairs += 1
                continue

            success_pairs += 1
            # The old model permits arbitrary server receive order. Therefore,
            # for a response word with c delivered ACKs, every c-element subset
            # of received request attempt IDs is a possible ACK identity set.
            for ack_set in itertools.combinations(delivered_attempts, successful_positions):
                mapping_count += 1
                first_possible_success = min(ack_set)
                first_ack_histogram[str(first_possible_success)] += 1

                # With no earlier accepted ACK, attempt i can be dispatched no
                # later than (i-1) * (RTO + D). The absolute operation deadline
                # never moves when a retry occurs.
                send_offset_ns = (first_possible_success - 1) * (rto_ns + dispatch_lag_ns)
                response_completion_ns = send_offset_ns + response_bound_ns
                attempt_cutoff_ns = min(send_offset_ns + rto_ns, operation_deadline_ns)
                deadline_margin_ns = operation_deadline_ns - response_completion_ns
                attempt_cutoff_margin_ns = attempt_cutoff_ns - response_completion_ns
                attempt_was_sent = send_offset_ns < operation_deadline_ns
                accepted = (
                    attempt_was_sent
                    and response_completion_ns < operation_deadline_ns
                    and response_completion_ns < attempt_cutoff_ns
                )

                if not attempt_was_sent:
                    not_sent_mapping_count += 1
                if response_completion_ns >= operation_deadline_ns:
                    deadline_equal_or_late_count += 1
                if response_completion_ns >= attempt_cutoff_ns:
                    attempt_cutoff_equal_or_late_count += 1
                if accepted:
                    timely_mapping_count += 1

                if (minimum_deadline_margin_ns is None
                        or deadline_margin_ns < minimum_deadline_margin_ns):
                    minimum_deadline_margin_ns = deadline_margin_ns
                if (minimum_attempt_cutoff_margin_ns is None
                        or attempt_cutoff_margin_ns < minimum_attempt_cutoff_margin_ns):
                    minimum_attempt_cutoff_margin_ns = attempt_cutoff_margin_ns
                if (latest_completion_ns is None
                        or response_completion_ns > latest_completion_ns):
                    latest_completion_ns = response_completion_ns
                    latest_case = {
                        "requestOutcomes": request_word,
                        "responseOutcomesForDeliveredRequests": response_word,
                        "deliveredRequestAttempts": list(delivered_attempts),
                        "possibleAckAttemptSet": list(ack_set),
                        "firstPossibleSuccessAttempt": first_possible_success,
                        "attemptSendOffsetNs": send_offset_ns,
                        "responseCompletionUpperBoundNs": response_completion_ns,
                        "perAttemptCutoffNs": attempt_cutoff_ns,
                        "operationDeadlineNs": operation_deadline_ns,
                        "deadlineMarginNs": deadline_margin_ns,
                        "acceptedBeforeBothCutoffs": accepted,
                    }

    if pair_count == 0:
        raise AssertionError("loss enumeration unexpectedly produced no pairs")
    last_attempt_send_offset_ns = (attempts - 1) * (rto_ns + dispatch_lag_ns)
    return {
        "attempts": attempts,
        "requestLossWordCount": len(request_words),
        "directionalLossTracePairs": pair_count,
        "noAckPairs": no_ack_pairs,
        "pairsWithAtLeastOneDeliveredAck": success_pairs,
        "possibleAckIdentityMappings": mapping_count,
        "timelyAckIdentityMappings": timely_mapping_count,
        "allPossibleAckMappingsStrictlyTimely": mapping_count == timely_mapping_count,
        "attemptNotDispatchedMappings": not_sent_mapping_count,
        "operationDeadlineEqualOrLateMappings": deadline_equal_or_late_count,
        "perAttemptCutoffEqualOrLateMappings": attempt_cutoff_equal_or_late_count,
        "firstPossibleSuccessAttemptHistogram": dict(sorted(first_ack_histogram.items(), key=lambda item: int(item[0]))),
        "operationDeadlineNs": operation_deadline_ns,
        "lastPlannedAttemptSendOffsetNs": last_attempt_send_offset_ns,
        "allPlannedAttemptsCanBeSentBeforeDeadline": last_attempt_send_offset_ns < operation_deadline_ns,
        "latestResponseCompletionUpperBoundNs": latest_completion_ns,
        "minimumDeadlineMarginNs": minimum_deadline_margin_ns,
        "minimumPerAttemptCutoffMarginNs": minimum_attempt_cutoff_margin_ns,
        "latestCase": latest_case,
    }


def build_profile(profile_id, dispatch_lag_ns, response_bound_ns, description,
                  analyze_all_attempt_counts):
    profile = {
        "profileId": profile_id,
        "description": description,
        "rtoNs": RTO_NS,
        "maxRetryDispatchLagNs": dispatch_lag_ns,
        "maxValidatedResponseCompletionNs": response_bound_ns,
        "responseBoundStrictlyBelowRto": response_bound_ns < RTO_NS,
        "attemptCounts": list(range(1, MAX_ATTEMPTS + 1)) if analyze_all_attempt_counts else [MAX_ATTEMPTS],
    }
    analyses = [summarize_attempt_count(attempts, profile)
                for attempts in profile["attemptCounts"]]
    profile["attemptAnalyses"] = analyses
    full_budget = analyses[-1]
    profile["A9AllLossPairsHaveAtLeastOneAck"] = full_budget["noAckPairs"] == 0
    profile["A9AllPossibleAckMappingsStrictlyTimely"] = full_budget["allPossibleAckMappingsStrictlyTimely"]
    profile["A9AllNineAttemptsDispatchBeforeDeadline"] = full_budget["allPlannedAttemptsCanBeSentBeforeDeadline"]
    profile["A9StrictTimingGatePass"] = (
        profile["responseBoundStrictlyBelowRto"]
        and profile["A9AllLossPairsHaveAtLeastOneAck"]
        and profile["A9AllPossibleAckMappingsStrictlyTimely"]
        and profile["A9AllNineAttemptsDispatchBeforeDeadline"]
    )
    return profile


def expected_loss_matrix(saved):
    matrix = saved.get("lossMatrix")
    if matrix is None:
        matrix = saved.get("attemptMatrix")
    if matrix is None:
        matrix = saved.get("matrix")
    if not isinstance(matrix, list):
        raise AssertionError("saved retry result has no attempt matrix")
    by_attempt = dict((row["attempts"], row) for row in matrix)
    if set(by_attempt) != set(range(1, MAX_ATTEMPTS + 1)):
        raise AssertionError("saved retry result does not contain attempts 1..9")
    return by_attempt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new JSON result path; existing paths are refused")
    args = parser.parse_args(argv)
    output_path = Path(args.output).resolve()
    if output_path.exists():
        raise SystemExit("refusing to overwrite result: " + str(output_path))
    if not LOSS_MODEL_SOURCE.is_file() or not LOSS_MODEL_RESULT.is_file():
        raise SystemExit("required prior loss model source/result is missing")

    with open(str(LOSS_MODEL_RESULT), "r", encoding="utf-8") as stream:
        saved = json.load(stream)
    saved_matrix = expected_loss_matrix(saved)

    # Validate the reproduced finite loss matrix against the already-saved
    # idempotency/reordering model before attaching any timing assumptions.
    loss_matrix_crosscheck = []
    for attempts in range(1, MAX_ATTEMPTS + 1):
        request_words = legal_loss_words(attempts, BURST_BOUND)
        pairs = 0
        failures = 0
        min_delivered = attempts
        for request_word in request_words:
            delivered = tuple(index + 1 for index, outcome in enumerate(request_word)
                              if outcome == "D")
            min_delivered = min(min_delivered, len(delivered))
            for response_word in legal_loss_words(len(delivered), BURST_BOUND):
                pairs += 1
                if "D" not in response_word:
                    failures += 1
        prior = saved_matrix[attempts]
        actual = {
            "attempts": attempts,
            "requestLossWords": len(request_words),
            "directionalLossTracePairs": pairs,
            "failedPairs": failures,
            "minimumDeliveredRequests": min_delivered,
        }
        for key, value in actual.items():
            if prior.get(key) != value:
                raise AssertionError("loss matrix cross-check differs at A={}: {}".format(attempts, key))
        loss_matrix_crosscheck.append(actual)

    profiles = [
        build_profile(
            "interior-reserve-example",
            100_000,
            70_000_000,
            "Synthetic interior point: 100 us maximum retry dispatch lag and 70 ms maximum validated response completion; leaves 9.2 ms at the A=9 worst trace.",
            True,
        ),
        build_profile(
            "one-nanosecond-inside-integer-boundary",
            124_999,
            79_000_000,
            "Synthetic integer sensitivity point one nanosecond inside the strict D bound for 1 ms response slack; the A=9 worst trace has only 8 ns margin and is not an operational recommendation.",
            False,
        ),
        build_profile(
            "exact-deadline-equality",
            125_000,
            79_000_000,
            "Synthetic boundary: a worst legal success reaches the absolute operation deadline exactly and must be rejected by the strict cutoff.",
            False,
        ),
        build_profile(
            "eight-nanoseconds-after-deadline",
            125_001,
            79_000_000,
            "Synthetic counter-boundary: a worst legal success is eight nanoseconds beyond the absolute deadline and must fail closed.",
            False,
        ),
        build_profile(
            "response-bound-equals-rto",
            0,
            RTO_NS,
            "Synthetic strictness check: a response completion bound equal to RTO lands on the per-attempt cutoff and is not accepted.",
            False,
        ),
    ]

    interior = profiles[0]["attemptAnalyses"][-1]
    inside_edge = profiles[1]["attemptAnalyses"][0]
    equality_edge = profiles[2]["attemptAnalyses"][0]
    outside_edge = profiles[3]["attemptAnalyses"][0]
    rto_equal_edge = profiles[4]["attemptAnalyses"][0]
    checks = {
        "savedLossMatrixMatchesAllA1ThroughA9": True,
        "A9Has10812LossPairs": interior["directionalLossTracePairs"] == 10812,
        "A9HasNoLossPairWithoutAnAck": interior["noAckPairs"] == 0,
        "interiorProfileSendsAllNineBeforeDeadline": interior["allPlannedAttemptsCanBeSentBeforeDeadline"],
        "interiorProfileAcceptsAllPossibleAckMappings": interior["allPossibleAckMappingsStrictlyTimely"],
        "interiorProfileWorstMarginIs9200000Ns": interior["minimumDeadlineMarginNs"] == 9_200_000,
        "oneNanosecondInsideHasEightNanosecondMargin": inside_edge["minimumDeadlineMarginNs"] == 8,
        "exactDeadlineEqualityIsRejected": equality_edge["operationDeadlineEqualOrLateMappings"] > 0,
        "eightNanosecondsLateBoundaryIsRejected": outside_edge["operationDeadlineEqualOrLateMappings"] > 0,
        "responseEqualToRtoIsRejectedAtAttemptCutoff": rto_equal_edge["perAttemptCutoffEqualOrLateMappings"] > 0,
        "integerStrictBoundIs124999Ns": (RTO_NS - 79_000_000 - 1) // (MAX_ATTEMPTS - 1) == 124_999,
    }
    if not all(checks.values()):
        raise AssertionError("one or more timed composition assertions failed: {}".format(checks))

    result = {
        "study": "RDINP V3-B0 bounded-loss retries with timed response and dispatch composition",
        "status": "PASS_FINITE_TIMED_LOSS_COMPOSITION_NOT_RUNTIME_EVIDENCE",
        "modelBoundary": {
            "kind": "abstract finite loss-word plus timing-bound composition",
            "burstBoundPerDirection": BURST_BOUND,
            "maximumAttempts": MAX_ATTEMPTS,
            "retryTimeoutNs": RTO_NS,
            "fixedOperationDeadlineRule": "A * RTO from operation start; retries never extend it",
            "retryDispatchRule": "attempt i is no later than (i-1)*(RTO+D) when no earlier ACK was accepted",
            "validatedResponseBoundMeaning": "maximum elapsed time from an attempt send to full identity/digest/status/responseToAttempt validation and acceptance under a registered local monotonic clock",
            "strictAcceptanceRule": "response completion < min(attempt send + RTO, immutable operation deadline)",
            "requestReordering": "arbitrary server request order retained from the prior model; response-loss positions may map to any same-cardinality subset of delivered request attempt IDs",
            "notEstablished": [
                "No runtime value or host bound for D or Rmax is measured here.",
                "No Windows/server clock relationship or one-way delay is qualified.",
                "No packet capture or real UDP experiment was performed.",
                "The result is conditional on the prior B=2 finite loss-word model and the stated D/Rmax bounds."
            ]
        },
        "inputs": {
            "lossModelSource": str(LOSS_MODEL_SOURCE),
            "lossModelSourceSha256": sha256_file(LOSS_MODEL_SOURCE),
            "lossModelResult": str(LOSS_MODEL_RESULT),
            "lossModelResultSha256": sha256_file(LOSS_MODEL_RESULT),
            "lossModelPriorStatus": saved.get("status"),
        },
        "lossMatrixCrosscheck": loss_matrix_crosscheck,
        "timedProfiles": profiles,
        "derivedStrictIntegerBoundary": {
            "attempts": MAX_ATTEMPTS,
            "rtoNs": RTO_NS,
            "maxValidatedResponseCompletionNs": 79_000_000,
            "strictCondition": "(A-1)*D + Rmax < RTO",
            "largestIntegerDispatchLagNs": (RTO_NS - 79_000_000 - 1) // (MAX_ATTEMPTS - 1),
            "nextIntegerDispatchLagNs": (RTO_NS - 79_000_000 - 1) // (MAX_ATTEMPTS - 1) + 1,
            "note": "The one-nanosecond-inside point is sensitivity analysis only; its eight-nanosecond margin is too small to recommend as a deployed profile."
        },
        "checks": checks,
        "checkerSha256": sha256_file(Path(__file__)),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(str(output_path), "x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    except FileExistsError:
        raise SystemExit("refusing to overwrite result: " + str(output_path))

    print(json.dumps({
        "status": result["status"],
        "output": str(output_path),
        "a9LossPairs": interior["directionalLossTracePairs"],
        "a9PossibleAckMappings": interior["possibleAckIdentityMappings"],
        "interiorWorstDeadlineMarginNs": interior["minimumDeadlineMarginNs"],
        "checksPassed": sum(1 for value in checks.values() if value),
        "checksTotal": len(checks),
        "checkerSha256": result["checkerSha256"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
