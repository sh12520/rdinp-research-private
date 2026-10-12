#!/usr/bin/env python3
"""Local Draft 2020-12 shape and pair-semantics checks for age evidence."""

from __future__ import print_function

import copy
import argparse
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-observation-age-evidence.schema.json"
AGE_VECTORS_PATH = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-20260923.json"
TIMING_PROFILE_PATH = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
TIMING_PROFILE_SCHEMA_PATH = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json"


def sha256_path(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: {}".format(key))
        result[key] = value
    return result


def valid_examples(profile):
    common = {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "studyRunId": "v3b0-age-run1",
        "attemptOrdinal": 1,
        "trialId": "V3B0Q-NO_LOSS-C1",
        "probeId": "probe-c1",
        "clientBootId": "a" * 64,
        "serverBootId": "b" * 64,
        "observationId": "MID",
        "observationRequestId": "c" * 64,
        "candidateCertificateSha256": "d" * 64,
        "retryTimingProfileSha256": profile["retryTimingProfileSha256"],
    }
    client_issue = 1000000000000
    server_issue = 8000000000000
    target = profile["targets"]["MID"]
    client_start = client_issue + target
    server_age = server_age_bounds(target, profile)[0]
    client_issue_wall = 1800000000000000000
    client_wall = client_issue_wall + target
    server_issue_wall = 1800000000000000000
    server_wall = server_issue_wall + server_age
    client = dict(common)
    client.update({
        "recordType": "CLIENT_OBSERVATION_AGE",
        "clientIssueAnchorMonoNs": str(client_issue),
        "clientIssueAnchorWallNs": str(client_issue_wall),
        "targetAgeNs": str(target),
        "firstSendIntentMonoNs": str(client_start),
        "wireClientNowWallNs": str(client_wall),
        "wireClientNowMonotonicNs": str(client_start),
        "operationStartMonoNs": str(client_start),
        "operationDeadlineMonoNs": str(client_start + profile["maxAttempts"] * profile["rtoNs"]),
        "completionMonoNs": str(client_start + 2000),
        "sendAttempts": [{
            "messageAttempt": 1,
            "sendIntentMonoNs": str(client_start),
            "sendtoReturnMonoNs": str(client_start),
            "wireClientNowWallNs": str(client_wall),
            "wireClientNowMonotonicNs": str(client_start),
            "requestPayloadSha256": "e" * 64,
        }],
        "matchedResponseToAttempt": 1,
        "ackServerNowWallNs": str(server_wall),
        "ackServerNowMonotonicNs": str(server_issue + server_age),
        "ackAccepted": True,
        "decisionCode": "ADMISSIBLE",
        "temporalValid": True,
        "profileAdmissibleIfQualified": True,
        "rawClientEventLedgerSha256": "f" * 64,
    })
    server = dict(common)
    server.update({
        "recordType": "SERVER_OBSERVATION_AGE",
        "serverIssueAnchorMonoNs": str(server_issue),
        "serverIssueAnchorWallNs": str(server_issue_wall),
        "firstDecisionMonoNs": str(server_issue + server_age),
        "firstDecisionWallNs": str(server_wall),
        "firstRequestClientNowMonotonicNs": str(client_start),
        "firstRequestClientNowWallNs": str(client_wall),
        "decisionCode": "ADMISSIBLE",
        "temporalValid": True,
        "profileAdmissibleIfQualified": True,
        "duplicateRequestCount": 0,
        "observedMessageAttempts": [1],
        "responseEvents": [{
            "responseToAttempt": 1,
            "responseSendMonoNs": str(server_issue + server_age + 1000),
            "decisionMonoNs": str(server_issue + server_age),
            "decisionWallNs": str(server_wall),
            "decisionCode": "ADMISSIBLE",
            "temporalValid": True,
            "profileAdmissibleIfQualified": True,
            "responsePayloadSha256": "1" * 64,
        }],
        "rawServerEventLedgerSha256": "2" * 64,
    })
    return client, server


def load_candidate_profile():
    with open(str(AGE_VECTORS_PATH), "r") as handle:
        data = json.load(handle, object_pairs_hook=unique_object)
    with open(str(TIMING_PROFILE_PATH), "r") as handle:
        timing = json.load(handle, object_pairs_hook=unique_object)
    raw = data["profile"]
    profile = {
        "maxAttempts": raw["maxAttempts"],
        "rtoNs": int(raw["rtoNs"]),
        "observationWindowNs": int(raw["maxOperationStartDelayNs"]),
        "activationSendtoReturnDelayNs": int(raw["maxActivationSendtoReturnDelayNs"]),
        "maximumActivationAnchorLagNs": int(raw["maximumActivationAnchorLagNs"]),
        "relativeDriftPpb": raw["relativeDriftPpb"],
        "wallMonotonicDivergenceNs": int(raw["wallMonotonicDivergenceNs"]),
        "certificateValidityNs": int(raw["certificateValidityNs"]),
        "minimumRemainingValidityNs": int(raw["minimumRemainingValidityNs"]),
        "freshnessGuardNs": int(raw["freshnessGuardNs"]),
        "expiryConfirmationGuardNs": int(raw["expiryConfirmationGuardNs"]),
        "maxRetryDispatchLagNs": int(timing["maxRetryDispatchLagNs"]),
        "maxSuccessfulResponseLatencyNs": int(timing["maxSuccessfulResponseLatencyNs"]),
        "retryTimingProfileSha256": sha256_path(TIMING_PROFILE_PATH),
        "retryTimingProfileClass": timing["profileClass"],
        "retryTimingQualificationStatus": timing["qualificationStatus"],
        "targets": {key: int(value) for key, value in data["registeredTargetAgeNsByObservation"].items()},
    }
    if not (1 <= profile["maxAttempts"] <= 9):
        raise ValueError("maxAttempts must fit the evidence schema's 1..9 range")
    if profile["rtoNs"] <= 0 or profile["observationWindowNs"] < 0:
        raise ValueError("RTO must be positive and observation window nonnegative")
    if int(timing["rtoNs"]) != profile["rtoNs"] or timing["maxAttempts"] != profile["maxAttempts"]:
        raise ValueError("retry timing profile RTO/attempt count differs from observation-age profile")
    if profile["maxRetryDispatchLagNs"] < 0:
        raise ValueError("retry dispatch lag cap must be nonnegative")
    if not (0 <= profile["maxSuccessfulResponseLatencyNs"] < profile["rtoNs"]):
        raise ValueError("successful response latency cap must be strictly below RTO")
    if ((profile["maxAttempts"] - 1) * profile["maxRetryDispatchLagNs"] +
            profile["maxSuccessfulResponseLatencyNs"] >= profile["rtoNs"]):
        raise ValueError("retry timing profile cannot satisfy the strict fixed-deadline bound")
    derived_completion = (
        (profile["maxAttempts"] - 1) *
        (profile["rtoNs"] + profile["maxRetryDispatchLagNs"]) +
        profile["maxSuccessfulResponseLatencyNs"]
    )
    derived_deadline = profile["maxAttempts"] * profile["rtoNs"]
    if int(timing["derivedA9WorstCaseCompletionNs"]) != derived_completion:
        raise ValueError("timing profile derived worst-case completion is inconsistent")
    if int(timing["derivedA9OperationDeadlineNs"]) != derived_deadline:
        raise ValueError("timing profile derived operation deadline is inconsistent")
    if int(timing["derivedA9DeadlineMarginNs"]) != derived_deadline - derived_completion:
        raise ValueError("timing profile derived deadline margin is inconsistent")
    if timing["profileClass"] == "SYNTHETIC_ONLY" and timing["qualificationStatus"] != "NOT_HOST_QUALIFIED":
        raise ValueError("synthetic timing profile cannot claim host qualification")
    if profile["wallMonotonicDivergenceNs"] < 0:
        raise ValueError("wall/monotonic divergence cap must be nonnegative")
    if any(value <= 0 for value in profile["targets"].values()):
        raise ValueError("registered observation target ages must be positive")
    if set(profile["targets"]) != {"MID", "PRE_EXPIRY", "POST_EXPIRY"}:
        raise ValueError("registered target map must contain exactly the three lifecycle observations")
    derived_anchor_lag = (
        profile["activationSendtoReturnDelayNs"] +
        profile["maxAttempts"] * profile["rtoNs"]
    )
    if derived_anchor_lag != profile["maximumActivationAnchorLagNs"]:
        raise ValueError("activation anchor lag disagrees with sendto + retry budget")
    return profile


def server_age_bounds(target_ns, profile):
    def drift_pad(age_ns):
        return (age_ns * profile["relativeDriftPpb"] + 999999999) // 1000000000

    lag_ns = (
        profile["activationSendtoReturnDelayNs"] +
        profile["maxAttempts"] * profile["rtoNs"]
    )
    earliest = max(0, target_ns - lag_ns - drift_pad(target_ns))
    latest_client_age = (
        target_ns + profile["observationWindowNs"] +
        profile["maxAttempts"] * profile["rtoNs"]
    )
    latest = latest_client_age + drift_pad(latest_client_age)
    return earliest, latest


def semantic_errors(client, server, profile):
    errors = []
    identity_fields = (
        "protocol", "version", "studyRunId", "attemptOrdinal", "trialId", "probeId",
        "clientBootId", "serverBootId", "observationId", "observationRequestId",
        "candidateCertificateSha256", "retryTimingProfileSha256",
    )
    for field in identity_fields:
        if client.get(field) != server.get(field):
            errors.append("CROSS_RECORD_IDENTITY_MISMATCH:" + field)

    attempts = client["sendAttempts"]
    numbers = [item["messageAttempt"] for item in attempts]
    if numbers != list(range(1, len(numbers) + 1)):
        errors.append("CLIENT_ATTEMPTS_NOT_CONTIGUOUS")
    if attempts[0]["sendIntentMonoNs"] != client["firstSendIntentMonoNs"]:
        errors.append("CLIENT_FIRST_SEND_INTENT_MISMATCH")
    if client["wireClientNowMonotonicNs"] != client["firstSendIntentMonoNs"]:
        errors.append("CLIENT_WIRE_ANCHOR_MISMATCH")
    if attempts[0]["wireClientNowMonotonicNs"] != client["wireClientNowMonotonicNs"]:
        errors.append("FIRST_ATTEMPT_WIRE_ANCHOR_MISMATCH")
    if attempts[0]["wireClientNowWallNs"] != client["wireClientNowWallNs"]:
        errors.append("FIRST_ATTEMPT_WIRE_WALL_ANCHOR_MISMATCH")
    previous_return = None
    operation_deadline = int(client["operationDeadlineMonoNs"])
    for item in attempts:
        if item["wireClientNowMonotonicNs"] != client["wireClientNowMonotonicNs"]:
            errors.append("RETRY_CHANGED_LOGICAL_CLIENT_ANCHOR")
        if item["wireClientNowWallNs"] != client["wireClientNowWallNs"]:
            errors.append("RETRY_CHANGED_LOGICAL_CLIENT_WALL_ANCHOR")
        send_intent = int(item["sendIntentMonoNs"])
        send_return = int(item["sendtoReturnMonoNs"])
        if send_return < send_intent:
            errors.append("CLIENT_SENDTO_TIME_ORDER_INVALID")
        if send_return >= operation_deadline:
            errors.append("CLIENT_ATTEMPT_NOT_BEFORE_OPERATION_DEADLINE")
        if previous_return is not None:
            previous_rto_deadline = previous_return + profile["rtoNs"]
            if send_intent < previous_rto_deadline:
                errors.append("CLIENT_RETRY_BEFORE_PREVIOUS_RTO")
            dispatch_lag = send_return - previous_rto_deadline
            if dispatch_lag < 0:
                errors.append("CLIENT_RETRY_DISPATCH_PRECEDES_RTO")
            if dispatch_lag > profile["maxRetryDispatchLagNs"]:
                errors.append("CLIENT_RETRY_DISPATCH_LAG_EXCEEDS_REGISTERED_CAP")
        previous_return = send_return
    if client["operationStartMonoNs"] != attempts[0]["sendtoReturnMonoNs"]:
        errors.append("CLIENT_OPERATION_START_MISMATCH")
    expected_deadline = int(client["operationStartMonoNs"]) + profile["maxAttempts"] * profile["rtoNs"]
    if int(client["operationDeadlineMonoNs"]) != expected_deadline:
        errors.append("CLIENT_FIXED_DEADLINE_MISMATCH")
    if int(client["completionMonoNs"]) >= int(client["operationDeadlineMonoNs"]):
        errors.append("CLIENT_COMPLETION_NOT_BEFORE_DEADLINE")
    if int(client["completionMonoNs"]) < int(client["operationStartMonoNs"]):
        errors.append("CLIENT_COMPLETION_PRECEDES_OPERATION_START")
    if client["matchedResponseToAttempt"] not in numbers:
        errors.append("CLIENT_ACK_REFERENCES_UNSENT_ATTEMPT")
    else:
        matched_attempt = next(
            item for item in attempts
            if item["messageAttempt"] == client["matchedResponseToAttempt"]
        )
        matched_send_return = int(matched_attempt["sendtoReturnMonoNs"])
        matched_response_deadline = min(
            matched_send_return + profile["rtoNs"], operation_deadline
        )
        completion = int(client["completionMonoNs"])
        if completion < matched_send_return:
            errors.append("CLIENT_COMPLETION_PRECEDES_MATCHED_ATTEMPT")
        if completion - matched_send_return > profile["maxSuccessfulResponseLatencyNs"]:
            errors.append("CLIENT_RESPONSE_LATENCY_EXCEEDS_REGISTERED_CAP")
        if completion >= matched_response_deadline:
            errors.append("CLIENT_COMPLETION_NOT_BEFORE_MATCHED_ATTEMPT_DEADLINE")

    phase = client["observationId"]
    target = int(client["targetAgeNs"])
    if profile["targets"].get(phase) != target:
        errors.append("OBSERVATION_TARGET_MISMATCH")
    client_intent_age = int(client["firstSendIntentMonoNs"]) - int(client["clientIssueAnchorMonoNs"])
    client_start_age = int(client["operationStartMonoNs"]) - int(client["clientIssueAnchorMonoNs"])
    client_completion_age = int(client["completionMonoNs"]) - int(client["clientIssueAnchorMonoNs"])
    if not (target <= client_intent_age <= target + profile["observationWindowNs"]):
        errors.append("OBSERVATION_WINDOW_MISSED")
    if not (target <= client_start_age <= target + profile["observationWindowNs"]):
        errors.append("OBSERVATION_WINDOW_MISSED")
    if int(client["operationStartMonoNs"]) - int(client["firstSendIntentMonoNs"]) > profile["observationWindowNs"]:
        errors.append("OBSERVATION_WINDOW_MISSED")
    client_wall_age = int(client["wireClientNowWallNs"]) - int(client["clientIssueAnchorWallNs"])
    if client_wall_age < 0:
        errors.append("CLIENT_WALL_ORDER_INVALID")
    elif abs(client_wall_age - client_intent_age) > profile["wallMonotonicDivergenceNs"]:
        errors.append("CLIENT_WALL_MONOTONIC_DIVERGENCE_EXCEEDED")

    if server["firstRequestClientNowMonotonicNs"] != client["wireClientNowMonotonicNs"]:
        errors.append("SERVER_SAW_DIFFERENT_CLIENT_MONOTONIC_ANCHOR")
    if server["firstRequestClientNowWallNs"] != client["wireClientNowWallNs"]:
        errors.append("SERVER_SAW_DIFFERENT_CLIENT_WALL_ANCHOR")
    observed = server["observedMessageAttempts"]
    if observed != sorted(set(observed)):
        errors.append("SERVER_OBSERVED_ATTEMPTS_NOT_SORTED_SET")
    if client["matchedResponseToAttempt"] not in observed:
        errors.append("CLIENT_ACK_REFERENCES_UNOBSERVED_ATTEMPT")
    if client["ackServerNowMonotonicNs"] != server["firstDecisionMonoNs"]:
        errors.append("CLIENT_ACK_SERVER_MONOTONIC_ANCHOR_MISMATCH")
    if client["ackServerNowWallNs"] != server["firstDecisionWallNs"]:
        errors.append("CLIENT_ACK_SERVER_WALL_ANCHOR_MISMATCH")
    for field in ("decisionCode", "temporalValid", "profileAdmissibleIfQualified"):
        if client[field] != server[field]:
            errors.append("CLIENT_SERVER_DECISION_MISMATCH:" + field)
    if int(server["firstDecisionMonoNs"]) < int(server["serverIssueAnchorMonoNs"]):
        errors.append("SERVER_DECISION_PRECEDES_ISSUANCE")

    earliest_server_age, latest_server_age = server_age_bounds(target, profile)
    server_age = int(server["firstDecisionMonoNs"]) - int(server["serverIssueAnchorMonoNs"])
    server_wall_age = int(server["firstDecisionWallNs"]) - int(server["serverIssueAnchorWallNs"])
    if server_wall_age < 0:
        errors.append("SERVER_WALL_ORDER_INVALID")
    elif abs(server_wall_age - server_age) > profile["wallMonotonicDivergenceNs"]:
        errors.append("SERVER_WALL_MONOTONIC_DIVERGENCE_EXCEEDED")
    if profile["targets"].get(phase) is not None and not (earliest_server_age <= server_age <= latest_server_age):
        errors.append("SERVER_AGE_OUTSIDE_ENVELOPE")
    if phase == "MID":
        client_remaining = profile["certificateValidityNs"] - client_completion_age - profile["freshnessGuardNs"]
        server_remaining = profile["certificateValidityNs"] - server_age - profile["freshnessGuardNs"]
        if min(client_remaining, server_remaining) < profile["minimumRemainingValidityNs"]:
            errors.append("INSUFFICIENT_REMAINING_VALIDITY")
    elif phase == "PRE_EXPIRY":
        client_remaining = profile["certificateValidityNs"] - client_completion_age - profile["freshnessGuardNs"]
        server_remaining = profile["certificateValidityNs"] - server_age - profile["freshnessGuardNs"]
        if min(client_remaining, server_remaining) <= 0:
            errors.append("EXPIRY_OFFSET_BOUND_EXCEEDED")
    elif phase == "POST_EXPIRY":
        expiry_threshold = profile["certificateValidityNs"] + profile["expiryConfirmationGuardNs"]
        if min(client_completion_age, server_age) < expiry_threshold:
            errors.append("EXPIRY_OFFSET_BOUND_EXCEEDED")

    responses = server["responseEvents"]
    if len(responses) != server["duplicateRequestCount"] + 1:
        errors.append("SERVER_DUPLICATE_COUNT_MISMATCH")
    responded_attempts = set()
    for event in responses:
        responded_attempts.add(event["responseToAttempt"])
        if event["responseToAttempt"] not in observed:
            errors.append("SERVER_RESPONDED_TO_UNOBSERVED_ATTEMPT")
        if event["decisionMonoNs"] != server["firstDecisionMonoNs"]:
            errors.append("SERVER_REPLAY_MOVED_DECISION_ANCHOR")
        if event["decisionWallNs"] != server["firstDecisionWallNs"]:
            errors.append("SERVER_REPLAY_MOVED_WALL_ANCHOR")
        for field in ("decisionCode", "temporalValid", "profileAdmissibleIfQualified"):
            if event[field] != server[field]:
                errors.append("SERVER_REPLAY_CHANGED_DECISION:" + field)
        if int(event["responseSendMonoNs"]) < int(event["decisionMonoNs"]):
            errors.append("SERVER_RESPONSE_PRECEDES_DECISION")
    if responded_attempts != set(observed):
        errors.append("SERVER_RESPONSE_ATTEMPT_SET_MISMATCH")
    return sorted(set(errors))


def retry_pair(client, server, profile):
    client = copy.deepcopy(client)
    server = copy.deepcopy(server)
    retry = copy.deepcopy(client["sendAttempts"][0])
    retry_intent = int(client["sendAttempts"][0]["sendtoReturnMonoNs"]) + profile["rtoNs"]
    retry_send_return = retry_intent + profile["maxRetryDispatchLagNs"]
    retry.update({
        "messageAttempt": 2,
        "sendIntentMonoNs": str(retry_intent),
        "sendtoReturnMonoNs": str(retry_send_return),
        "requestPayloadSha256": "9" * 64,
    })
    client["sendAttempts"].append(retry)
    client["matchedResponseToAttempt"] = 2
    client["completionMonoNs"] = str(
        retry_send_return + profile["maxSuccessfulResponseLatencyNs"]
    )
    server["observedMessageAttempts"] = [1, 2]
    server["duplicateRequestCount"] = 1
    replay = copy.deepcopy(server["responseEvents"][0])
    replay["responseToAttempt"] = 2
    replay["responseSendMonoNs"] = str(int(server["firstDecisionMonoNs"]) + profile["rtoNs"] + 1000)
    server["responseEvents"].append(replay)
    return client, server


def attempt_nine_deadline_boundary_pair(client, server, profile):
    """Synthetic legal schedule uses the registered D/Rmax caps on attempt 9."""
    client = copy.deepcopy(client)
    server = copy.deepcopy(server)
    rto_ns = profile["rtoNs"]
    max_attempts = profile["maxAttempts"]
    dispatch_lag_ns = profile["maxRetryDispatchLagNs"]
    rmax_ns = profile["maxSuccessfulResponseLatencyNs"]
    start_ns = int(client["operationStartMonoNs"])
    original = copy.deepcopy(client["sendAttempts"][0])
    attempts = []
    previous_return = start_ns
    for number in range(1, max_attempts + 1):
        if number == 1:
            send_intent = send_return = start_ns
        else:
            timeout_ns = previous_return + rto_ns
            send_intent = timeout_ns
            send_return = timeout_ns + dispatch_lag_ns
        record = copy.deepcopy(original)
        record.update({
            "messageAttempt": number,
            "sendIntentMonoNs": str(send_intent),
            "sendtoReturnMonoNs": str(send_return),
        })
        attempts.append(record)
        previous_return = send_return

    client["sendAttempts"] = attempts
    client["matchedResponseToAttempt"] = max_attempts
    client["completionMonoNs"] = str(previous_return + rmax_ns)
    delivered_attempts = [3, 6, 9]
    server["observedMessageAttempts"] = delivered_attempts
    server["duplicateRequestCount"] = len(delivered_attempts) - 1
    response_events = []
    for index, number in enumerate(delivered_attempts, 1):
        event = copy.deepcopy(server["responseEvents"][0])
        event["responseToAttempt"] = number
        event["responseSendMonoNs"] = str(
            int(server["firstDecisionMonoNs"]) + index * 1000
        )
        response_events.append(event)
    server["responseEvents"] = response_events
    return client, server


def phase_pair(client, server, phase, target_ns, server_age_ns, decision_code, temporal_valid, profile_admissible, profile):
    client = copy.deepcopy(client)
    server = copy.deepcopy(server)
    client_issue = int(client["clientIssueAnchorMonoNs"])
    server_issue = int(server["serverIssueAnchorMonoNs"])
    client_issue_wall = int(client["clientIssueAnchorWallNs"])
    server_issue_wall = int(server["serverIssueAnchorWallNs"])
    intent = client_issue + target_ns
    operation_start = intent
    completion = operation_start + 1000
    decision = server_issue + server_age_ns
    client_now_wall = client_issue_wall + (intent - client_issue)
    server_decision_wall = server_issue_wall + server_age_ns
    client.update({
        "observationId": phase,
        "targetAgeNs": str(target_ns),
        "firstSendIntentMonoNs": str(intent),
        "wireClientNowWallNs": str(client_now_wall),
        "wireClientNowMonotonicNs": str(intent),
        "operationStartMonoNs": str(operation_start),
        "operationDeadlineMonoNs": str(operation_start + profile["maxAttempts"] * profile["rtoNs"]),
        "completionMonoNs": str(completion),
        "ackServerNowMonotonicNs": str(decision),
        "decisionCode": decision_code,
        "temporalValid": temporal_valid,
        "profileAdmissibleIfQualified": profile_admissible,
    })
    client["sendAttempts"][0].update({
        "sendIntentMonoNs": str(intent),
        "sendtoReturnMonoNs": str(operation_start),
        "wireClientNowWallNs": str(client_now_wall),
        "wireClientNowMonotonicNs": str(intent),
    })
    server.update({
        "observationId": phase,
        "firstDecisionMonoNs": str(decision),
        "firstDecisionWallNs": str(server_decision_wall),
        "firstRequestClientNowMonotonicNs": str(intent),
        "firstRequestClientNowWallNs": str(client_now_wall),
        "decisionCode": decision_code,
        "temporalValid": temporal_valid,
        "profileAdmissibleIfQualified": profile_admissible,
    })
    server["responseEvents"][0].update({
        "decisionMonoNs": str(decision),
        "decisionWallNs": str(server_decision_wall),
        "decisionCode": decision_code,
        "temporalValid": temporal_valid,
        "profileAdmissibleIfQualified": profile_admissible,
        "responseSendMonoNs": str(decision + 1000),
    })
    client["ackServerNowWallNs"] = str(server_decision_wall)
    return client, server


def main():
    # Use the selected Python runtime's installed jsonschema. The workspace copy
    # may lack the native rpds extension on Windows and is not a runtime dependency.
    from jsonschema import Draft202012Validator

    profile = load_candidate_profile()
    with open(str(SCHEMA_PATH), "r") as handle:
        schema = json.load(handle, object_pairs_hook=unique_object)
    with open(str(TIMING_PROFILE_SCHEMA_PATH), "r") as handle:
        timing_profile_schema = json.load(handle, object_pairs_hook=unique_object)
    with open(str(TIMING_PROFILE_PATH), "r") as handle:
        timing_profile_document = json.load(handle, object_pairs_hook=unique_object)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    Draft202012Validator.check_schema(timing_profile_schema)
    timing_profile_validator = Draft202012Validator(timing_profile_schema)
    timing_profile_errors = list(timing_profile_validator.iter_errors(timing_profile_document))
    if timing_profile_errors:
        raise ValueError("timing profile schema failures: {}".format(
            [error.message for error in timing_profile_errors]
        ))
    client, server = valid_examples(profile)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", help="Create a new JSON result file; refuses overwrite")
    args = parser.parse_args()

    positive = [
        ("client-shape-valid", client),
        ("server-shape-valid", server),
    ]
    negative = []

    changed = copy.deepcopy(client)
    changed["unexpected"] = True
    negative.append(("client-unknown-property-rejected", changed))

    changed = copy.deepcopy(client)
    changed["targetAgeNs"] = 1.0
    negative.append(("client-floating-point-nanoseconds-rejected", changed))

    changed = copy.deepcopy(client)
    changed["decisionCode"] = "ADMISSIBLE"
    changed["temporalValid"] = False
    negative.append(("client-inconsistent-decision-projection-rejected", changed))

    changed = copy.deepcopy(client)
    changed["sendAttempts"][0]["unrecognized"] = "x"
    negative.append(("nested-attempt-unknown-property-rejected", changed))

    changed = copy.deepcopy(server)
    changed["observedMessageAttempts"] = [1, 1]
    negative.append(("duplicate-observed-attempt-rejected", changed))

    changed = copy.deepcopy(server)
    changed.pop("observationRequestId")
    negative.append(("missing-join-identity-rejected", changed))

    changed = copy.deepcopy(client)
    changed.pop("retryTimingProfileSha256")
    negative.append(("missing-retry-timing-profile-hash-rejected", changed))

    changed = copy.deepcopy(client)
    changed.pop("clientIssueAnchorWallNs")
    negative.append(("missing-client-issuance-wall-anchor-rejected", changed))

    changed = copy.deepcopy(server)
    changed.pop("serverIssueAnchorWallNs")
    negative.append(("missing-server-issuance-wall-anchor-rejected", changed))

    changed = copy.deepcopy(client)
    changed["sendAttempts"] = [copy.deepcopy(client["sendAttempts"][0]) for _ in range(10)]
    negative.append(("more-than-nine-attempt-records-rejected", changed))

    pre_client, pre_server = phase_pair(
        client, server, "PRE_EXPIRY", profile["targets"]["PRE_EXPIRY"],
        server_age_bounds(profile["targets"]["PRE_EXPIRY"], profile)[0],
        "INSUFFICIENT_REMAINING_VALIDITY", True, False, profile
    )
    post_client, post_server = phase_pair(
        client, server, "POST_EXPIRY", profile["targets"]["POST_EXPIRY"],
        server_age_bounds(profile["targets"]["POST_EXPIRY"], profile)[0],
        "CERTIFICATE_EXPIRED", False, False, profile
    )
    retry_valid_client, retry_valid_server = retry_pair(client, server, profile)
    attempt_nine_client, attempt_nine_server = attempt_nine_deadline_boundary_pair(
        client, server, profile
    )
    semantic_positive = [
        ("mid-client-server-pair-valid", client, server),
        ("pre-expiry-client-server-pair-valid", pre_client, pre_server),
        ("post-expiry-client-server-pair-valid", post_client, post_server),
        ("bounded-retry-preserves-request-and-decision-anchors", retry_valid_client, retry_valid_server),
        ("attempt-nine-bounded-response-fits-global-deadline-with-less-than-full-rto", attempt_nine_client, attempt_nine_server),
    ]
    semantic_negative = []

    changed_client = copy.deepcopy(client)
    changed_client["operationStartMonoNs"] = str(int(client["operationStartMonoNs"]) + 1)
    semantic_negative.append(("first-sendto-return-is-operation-start", changed_client, server))

    changed_client = copy.deepcopy(client)
    changed_client["operationDeadlineMonoNs"] = str(int(client["operationDeadlineMonoNs"]) + 1)
    semantic_negative.append(("fixed-operation-deadline-is-not-sliding", changed_client, server))

    changed_client = copy.deepcopy(client)
    changed_client["completionMonoNs"] = changed_client["operationDeadlineMonoNs"]
    semantic_negative.append(("ack-at-absolute-deadline-rejected", changed_client, server))

    changed_client = copy.deepcopy(client)
    changed_client["completionMonoNs"] = str(
        int(changed_client["sendAttempts"][0]["sendtoReturnMonoNs"]) + profile["rtoNs"]
    )
    semantic_negative.append(("ack-at-per-attempt-rto-deadline-rejected", changed_client, server))

    changed_client = copy.deepcopy(client)
    changed_client["completionMonoNs"] = str(int(client["operationStartMonoNs"]) - 1)
    semantic_negative.append(("ack-cannot-precede-operation-start", changed_client, server))

    changed_client = copy.deepcopy(client)
    late_start = (
        int(client["clientIssueAnchorMonoNs"]) + profile["targets"]["MID"] +
        profile["observationWindowNs"] + 1
    )
    changed_client["operationStartMonoNs"] = str(late_start)
    changed_client["sendAttempts"][0]["sendtoReturnMonoNs"] = str(late_start)
    changed_client["operationDeadlineMonoNs"] = str(late_start + profile["maxAttempts"] * profile["rtoNs"])
    changed_client["completionMonoNs"] = str(late_start + 1000)
    semantic_negative.append(("operation-start-one-ns-outside-preregistered-window", changed_client, server))

    retry_client, retry_server = retry_pair(client, server, profile)
    retry_client["sendAttempts"][1]["wireClientNowMonotonicNs"] = str(int(client["wireClientNowMonotonicNs"]) + 1)
    semantic_negative.append(("retry-reuses-original-client-anchor", retry_client, retry_server))

    retry_client, retry_server = retry_pair(client, server, profile)
    retry_client["sendAttempts"][1]["wireClientNowWallNs"] = str(int(client["wireClientNowWallNs"]) + 1)
    semantic_negative.append(("retry-reuses-original-client-wall-anchor", retry_client, retry_server))

    retry_client, retry_server = retry_pair(client, server, profile)
    early_retry_ns = (
        int(retry_client["sendAttempts"][0]["sendtoReturnMonoNs"]) +
        profile["rtoNs"] - 1
    )
    retry_client["sendAttempts"][1]["sendIntentMonoNs"] = str(early_retry_ns)
    retry_client["sendAttempts"][1]["sendtoReturnMonoNs"] = str(early_retry_ns)
    retry_client["completionMonoNs"] = str(early_retry_ns + 2000)
    semantic_negative.append(("retry-before-prior-rto-is-rejected", retry_client, retry_server))

    retry_client, retry_server = retry_pair(client, server, profile)
    prior_return = int(retry_client["sendAttempts"][0]["sendtoReturnMonoNs"])
    retry_client["sendAttempts"][1]["sendtoReturnMonoNs"] = str(
        prior_return + profile["rtoNs"] + profile["maxRetryDispatchLagNs"] + 1
    )
    retry_client["completionMonoNs"] = str(
        int(retry_client["sendAttempts"][1]["sendtoReturnMonoNs"]) + 2000
    )
    semantic_negative.append(("retry-dispatch-lag-one-ns-over-registered-cap-rejected", retry_client, retry_server))

    changed_client = copy.deepcopy(client)
    changed_client["completionMonoNs"] = str(
        int(changed_client["sendAttempts"][0]["sendtoReturnMonoNs"]) +
        profile["maxSuccessfulResponseLatencyNs"] + 1
    )
    semantic_negative.append(("accepted-response-latency-one-ns-over-registered-cap-rejected", changed_client, server))

    retry_client, retry_server = retry_pair(client, server, profile)
    retry_server["responseEvents"][1]["decisionMonoNs"] = str(int(server["firstDecisionMonoNs"]) + 1)
    semantic_negative.append(("idempotent-replay-retains-first-decision-anchor", retry_client, retry_server))

    retry_client, retry_server = retry_pair(client, server, profile)
    retry_server["responseEvents"][1]["decisionWallNs"] = str(int(server["firstDecisionWallNs"]) + 1)
    semantic_negative.append(("idempotent-replay-retains-first-wall-anchor", retry_client, retry_server))

    retry_client, retry_server = retry_pair(client, server, profile)
    retry_server["duplicateRequestCount"] = 0
    semantic_negative.append(("server-duplicate-count-matches-response-ledger", retry_client, retry_server))

    changed_client = copy.deepcopy(client)
    changed_server = copy.deepcopy(server)
    below_envelope = server_age_bounds(profile["targets"]["MID"], profile)[0] - 1
    below_envelope_decision = int(server["serverIssueAnchorMonoNs"]) + below_envelope
    changed_server["firstDecisionMonoNs"] = str(below_envelope_decision)
    changed_server["responseEvents"][0]["decisionMonoNs"] = str(below_envelope_decision)
    changed_server["responseEvents"][0]["responseSendMonoNs"] = str(below_envelope_decision + 1000)
    changed_client["ackServerNowMonotonicNs"] = str(below_envelope_decision)
    semantic_negative.append(("server-age-one-ns-outside-candidate-envelope", changed_client, changed_server))

    changed_client = copy.deepcopy(client)
    changed_client["targetAgeNs"] = str(profile["targets"]["MID"] + 1)
    semantic_negative.append(("plan-target-age-is-bound-to-observation-id", changed_client, server))

    changed_client = copy.deepcopy(client)
    changed_server = copy.deepcopy(server)
    client_wall_delta = profile["wallMonotonicDivergenceNs"] + 1
    changed_client["wireClientNowWallNs"] = str(int(client["wireClientNowWallNs"]) + client_wall_delta)
    changed_client["sendAttempts"][0]["wireClientNowWallNs"] = changed_client["wireClientNowWallNs"]
    changed_server["firstRequestClientNowWallNs"] = changed_client["wireClientNowWallNs"]
    semantic_negative.append(("client-wall-monotonic-divergence-over-profile", changed_client, changed_server))

    changed_client = copy.deepcopy(client)
    changed_server = copy.deepcopy(server)
    server_wall_delta = profile["wallMonotonicDivergenceNs"] + 1
    changed_server["firstDecisionWallNs"] = str(int(server["firstDecisionWallNs"]) + server_wall_delta)
    changed_server["responseEvents"][0]["decisionWallNs"] = changed_server["firstDecisionWallNs"]
    changed_client["ackServerNowWallNs"] = changed_server["firstDecisionWallNs"]
    semantic_negative.append(("server-wall-monotonic-divergence-over-profile", changed_client, changed_server))

    changed_server = copy.deepcopy(server)
    changed_server["observationRequestId"] = "0" * 64
    semantic_negative.append(("cross-host-join-uses-request-identity", client, changed_server))

    changed_server = copy.deepcopy(server)
    changed_server["retryTimingProfileSha256"] = "0" * 64
    semantic_negative.append(("client-server-bind-same-retry-timing-profile", client, changed_server))

    shape_failures = []
    shape_negative_rejected = []
    for label, instance in positive:
        errors = list(validator.iter_errors(instance))
        if errors:
            shape_failures.append({"case": label, "errors": [str(error.message) for error in errors]})
    for label, instance in negative:
        if validator.is_valid(instance):
            shape_failures.append({"case": label, "errors": ["invalid instance was accepted"]})
        else:
            shape_negative_rejected.append(label)
    semantic_failures = []
    semantic_negative_rejected = []
    for label, client_record, server_record in semantic_positive:
        errors = semantic_errors(client_record, server_record, profile)
        if errors:
            semantic_failures.append({"case": label, "errors": errors})
    for label, client_record, server_record in semantic_negative:
        errors = semantic_errors(client_record, server_record, profile)
        if not errors:
            semantic_failures.append({"case": label, "errors": ["invalid pair was accepted"]})
        else:
            semantic_negative_rejected.append(label)
    failures = shape_failures + semantic_failures

    result = {
        "status": "PASS" if not failures else "FAIL",
        "draft202012SchemaValid": True,
        "positiveInstances": len(positive),
        "negativeMutationsRejected": len(negative) - len(shape_failures),
        "negativeMutationCount": len(negative),
        "negativeMutationCasesRejected": shape_negative_rejected,
        "semanticPositivePairs": len(semantic_positive),
        "semanticNegativePairsRejected": len(semantic_negative) - len(semantic_failures),
        "semanticNegativePairCount": len(semantic_negative),
        "semanticPositiveCases": [case[0] for case in semantic_positive],
        "semanticNegativeCasesRejected": semantic_negative_rejected,
        "inputs": {
            "schemaSha256": sha256_path(SCHEMA_PATH),
            "timingProfileSchemaSha256": sha256_path(TIMING_PROFILE_SCHEMA_PATH),
            "timingProfileSha256": sha256_path(TIMING_PROFILE_PATH),
            "candidateVectorsSha256": sha256_path(AGE_VECTORS_PATH),
            "validatorSourceSha256": sha256_path(Path(__file__).resolve()),
            "profile": profile,
        },
        "timingQualificationBoundary": {
            "perAttemptDeadlineRuleTested": "min(sendtoReturnMonoNs + RTO, operationDeadlineMonoNs)",
            "fullRtoRequiredForEveryAttempt": False,
            "observedRetryDispatchLagComparedWithProfileCap": True,
            "observedResponseLatencyComparedWithProfileCap": True,
            "retryTimingProfileClass": profile["retryTimingProfileClass"],
            "retryTimingQualificationStatus": profile["retryTimingQualificationStatus"],
            "hostBoundQualified": False,
            "interpretation": "Synthetic evidence pairs are checked against a hash-bound D/Rmax profile, including over-cap negative cases. The profile class is SYNTHETIC_ONLY; no universal or host timing bound is certified and formal host qualification remains blocked.",
        },
        "failures": failures,
        "claimBoundary": "local evidence-shape and synthetic cross-record semantics only; no endpoint or network qualification",
    }
    serialized = json.dumps(result, sort_keys=True) + "\n"
    if args.output:
        with open(args.output, "x") as handle:
            handle.write(serialized)
        print(json.dumps({"resultPath": args.output, "result": result}, sort_keys=True))
    else:
        print(serialized, end="")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
