#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import collections


VERSION = "retry-qualification-v3a2"
PROTOCOL = "6G-RDINP"

FROZEN_TOP_LEVEL = {
    "protocol": PROTOCOL,
    "version": VERSION,
    "study": "RDINP cross-host bounded-retry qualification V3-A2",
    "evidenceClass": "CROSS_HOST_APPLICATION_GATEWAY_QUALIFICATION_NOT_KERNEL_LOSS",
    "burstBound": 2,
    "maxAttempts": 9,
    "attemptBudgetDerivation": "(B+1)^2",
    "attemptTimeoutMs": 250,
    "trialDeadlineMs": 5000,
    "matrixDeadlineMs": 120000,
    "controlAttempts": 9,
    "abortAttempts": 9,
    "abortTimeoutMs": 250,
    "sampleTargetPerTrial": 25,
    "faultTargetSequence": 13,
    "interSampleSpacingMs": 5,
    "externalUdpPort": 46061,
    "backendUdpPort": 46062,
    "serverReadyTimeoutMs": 600000,
    "hostSessionTimeoutMs": 180000,
    "serverFinalLingerMs": 3500,
    "relayFinalLingerMs": 4000,
    "repetitionsPerScenario": 3,
    "trialCount": 24,
    "maximumFreshRunAttempts": 3,
    "runSelectionRule": "FIRST_FULL_RUN_PASSING_ALL_ELIGIBILITY_AND_INSTRUMENT_FIDELITY_GATES",
    "identityComparison": "MULTISET_PLUS_ADJACENT_PAYLOAD_SHA256",
    "instrumentFidelityRequired": True,
    "explicitAbortMessage": "QUAL_MATRIX_ABORT",
    "priorRunDisposition": "V3A_RUN1_INVALID_UNCONTROLLED_CLIENT_TO_RELAY_INGRESS_GAP",
}

FROZEN_SCENARIOS = {
    "NO_LOSS": ([], [], "ROUND_TRIP_BOUND_SATISFIED", 1),
    "REQUEST_DROP_1": ([1], [], "ROUND_TRIP_BOUND_SATISFIED", 2),
    "RESPONSE_DROP_1": ([], [1], "ROUND_TRIP_BOUND_SATISFIED", 2),
    "REQUEST_DROP_2": ([1, 2], [], "ROUND_TRIP_BOUND_SATISFIED", 3),
    "RESPONSE_DROP_2": ([], [1, 2], "ROUND_TRIP_BOUND_SATISFIED", 3),
    "B2_COMPOSED_WORST": ([1, 2, 4, 5, 7, 8], [3, 6],
                           "ROUND_TRIP_BOUND_SATISFIED", 9),
    "REQUEST_EXHAUST_9": (list(range(1, 10)), [],
                           "ASSUMPTION_BOUND_EXCEEDED", None),
    "RESPONSE_EXHAUST_9": ([], list(range(1, 10)),
                            "ASSUMPTION_BOUND_EXCEEDED", None),
}

FROZEN_ORDERS = {
    1: ["NO_LOSS", "REQUEST_DROP_1", "RESPONSE_DROP_1", "REQUEST_DROP_2",
        "RESPONSE_DROP_2", "B2_COMPOSED_WORST", "REQUEST_EXHAUST_9",
        "RESPONSE_EXHAUST_9"],
    2: ["B2_COMPOSED_WORST", "RESPONSE_DROP_1", "REQUEST_EXHAUST_9", "NO_LOSS",
        "RESPONSE_DROP_2", "REQUEST_DROP_1", "RESPONSE_EXHAUST_9", "REQUEST_DROP_2"],
    3: ["RESPONSE_EXHAUST_9", "REQUEST_DROP_2", "NO_LOSS", "B2_COMPOSED_WORST",
        "REQUEST_DROP_1", "RESPONSE_DROP_2", "REQUEST_EXHAUST_9", "RESPONSE_DROP_1"],
}


def canonical_json(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def plan_digest(document):
    material = dict(document)
    material.pop("planSha256", None)
    return hashlib.sha256(canonical_json(material)).hexdigest()


def _build_trial(order, repetition, scenario):
    request_drops, response_drops, terminal, successful_attempt = FROZEN_SCENARIOS[scenario]
    target_sends = successful_attempt if successful_attempt is not None else 9
    forwarded = [attempt for attempt in range(1, target_sends + 1)
                 if attempt not in request_drops]
    active_response_drops = [attempt for attempt in response_drops if attempt in forwarded]
    responses = len(forwarded)
    return {
        "order": order,
        "trialId": "V3A2-%s-R%d" % (scenario, repetition),
        "repetition": repetition,
        "scenario": scenario,
        "sampleTarget": 25,
        "targetSequence": 13,
        "burstBound": 2,
        "maxAttempts": 9,
        "requestDropAttempts": list(request_drops),
        "responseDropAttempts": list(response_drops),
        "expectedTerminal": terminal,
        "expectedSuccessfulAttempt": successful_attempt,
        "expectedCompletedSequences": 25 if successful_attempt is not None else 12,
        "expectedClientProbeSends": ((24 + target_sends) if successful_attempt is not None
                                     else (12 + 9)),
        "expectedRequestDrops": len([value for value in request_drops
                                     if value <= target_sends]),
        "expectedForwardedRequests": ((24 + len(forwarded))
                                      if successful_attempt is not None
                                      else (12 + len(forwarded))),
        "expectedServerResponses": ((24 + responses)
                                    if successful_attempt is not None
                                    else (12 + responses)),
        "expectedResponseDrops": len(active_response_drops),
        "expectedDeliveredResponses": ((24 + responses - len(active_response_drops))
                                       if successful_attempt is not None
                                       else (12 + responses - len(active_response_drops))),
    }


def build_frozen_plan():
    trials = []
    order = 0
    for repetition in (1, 2, 3):
        for scenario in FROZEN_ORDERS[repetition]:
            order += 1
            trials.append(_build_trial(order, repetition, scenario))
    document = dict(FROZEN_TOP_LEVEL)
    document["trials"] = trials
    document["planSha256"] = plan_digest(document)
    return document


def validate_plan(document):
    errors = []
    expected = build_frozen_plan()
    if not isinstance(document, dict):
        return ["document-not-object"]
    if set(document) != set(expected):
        errors.append("top-level-fields")
    for key in sorted(FROZEN_TOP_LEVEL):
        if document.get(key) != expected[key]:
            errors.append("frozen-top-level:" + key)
    trials = document.get("trials")
    if not isinstance(trials, list):
        errors.append("trials-not-array")
    else:
        if len(trials) != len(expected["trials"]):
            errors.append("trial-count")
        for index, expected_trial in enumerate(expected["trials"]):
            if index >= len(trials) or trials[index] != expected_trial:
                errors.append("frozen-trial:%d" % (index + 1))
    if document.get("planSha256") != plan_digest(document):
        errors.append("plan-sha256")
    if document.get("planSha256") != expected["planSha256"]:
        errors.append("frozen-plan-sha256")
    return errors


def load_plan(path):
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    errors = validate_plan(document)
    if errors:
        raise ValueError("invalid qualification plan: " + ",".join(errors))
    return document


def expected_probe_key_sets(trial, study_run_id, probe_id):
    """Return the exact five-part identities required at every probe layer."""
    terminal_success = trial["expectedSuccessfulAttempt"] is not None
    last_sequence = trial["sampleTarget"] if terminal_success else trial["targetSequence"]
    client_send = set()
    for sequence in range(1, last_sequence + 1):
        if sequence == trial["targetSequence"]:
            attempts = (range(1, trial["expectedSuccessfulAttempt"] + 1)
                        if terminal_success else range(1, trial["maxAttempts"] + 1))
        else:
            attempts = (1,)
        for attempt in attempts:
            client_send.add((study_run_id, trial["trialId"], probe_id, sequence, attempt))
    server_receive = set(
        key for key in client_send
        if not (key[3] == trial["targetSequence"] and
                key[4] in trial["requestDropAttempts"]))
    client_response = set(
        key for key in server_receive
        if not (key[3] == trial["targetSequence"] and
                key[4] in trial["responseDropAttempts"]))
    return {
        "clientSend": client_send,
        "relayRequest": set(client_send),
        "serverReceive": server_receive,
        "serverResponse": set(server_receive),
        "relayResponse": set(server_receive),
        "clientResponse": client_response,
    }


def expected_probe_key_multisets(trial, study_run_id, probe_id):
    """Return exact per-layer identity multiplicities for the frozen plan.

    The current plan assigns multiplicity one to every key.  Returning Counter
    objects is nevertheless required so a duplicated datagram cannot be hidden
    by set projection during live or offline qualification.
    """
    return dict((name, collections.Counter(values))
                for name, values in expected_probe_key_sets(
                    trial, study_run_id, probe_id).items())


def trial_by_id(document):
    return dict((trial["trialId"], trial) for trial in document["trials"])
