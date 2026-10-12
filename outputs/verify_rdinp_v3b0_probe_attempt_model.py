#!/usr/bin/env python3
"""Finite abstract check of PROBE's fresh-anchor attempt semantics.

It combines the registered per-direction B=2 loss-word assumption with the
candidate profile's A/RTO values, but does not open sockets or test endpoints.
"""
from __future__ import print_function

import argparse
import ast
import copy
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROFILE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-20260923.json"
RETRY_MODEL_PATH = ROOT / "rdinp-v3b0-retry-idempotency-model.py"
NS_PER_SECOND = 1000000000
PROTOCOL_RTO_ASSUMPTIONS = {"BURST_BOUND": 2, "MAX_ATTEMPTS": 9}


class ProbeError(Exception):
    pass


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def constants_from_retry_model(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    values = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if isinstance(target, ast.Name) and target.id in PROTOCOL_RTO_ASSUMPTIONS:
            values[target.id] = ast.literal_eval(node.value)
    return values


def legal_loss_words(length, burst_bound):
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


def make_request(identity, sequence, attempt, send_wall_ns, send_mono_ns):
    return {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_PROBE_REQUEST",
        "studyRunId": identity[0],
        "attemptOrdinal": identity[1],
        "trialId": identity[2],
        "probeId": identity[3],
        "challengeNonce": identity[4],
        "clientBootId": identity[5],
        "serverBootId": identity[6],
        "sequence": sequence,
        "messageAttempt": attempt,
        "clientSendWallNs": str(send_wall_ns),
        "clientSendMonotonicNs": str(send_mono_ns),
    }


class ProbeServerCache(object):
    def __init__(self):
        self.records = {}
        self.semantic_evaluations = 0
        self.invalid_trials = set()

    def trial_finish_decision(self, identity):
        if tuple(identity) in self.invalid_trials:
            return {"accepted": False, "reason": "PROBE_ATTEMPT_CONTENT_COLLISION"}
        return {"accepted": True, "reason": "NONE"}

    def receive(self, identity, sequence, request):
        trial_scope = tuple(identity)
        if trial_scope in self.invalid_trials:
            raise ProbeError("TRIAL_INVALID")
        attempt = request.get("messageAttempt")
        if not isinstance(attempt, int) or isinstance(attempt, bool) or not 1 <= attempt <= 9:
            raise ProbeError("MESSAGE_ATTEMPT_INVALID")
        key = tuple(identity) + (sequence, attempt)
        request_bytes = canonical_bytes(request)
        request_hash = sha256(request_bytes)
        previous = self.records.get(key)
        if previous is not None:
            if previous["requestSha256"] != request_hash:
                self.invalid_trials.add(trial_scope)
                raise ProbeError("PROBE_ATTEMPT_CONTENT_COLLISION")
            return copy.deepcopy(previous["response"]), "CACHED_REPLAY"

        self.semantic_evaluations += 1
        server_receive_wall = 1800000000000000000 + attempt * 1000000 + sequence
        server_send_wall = server_receive_wall + 200000
        server_receive_mono = 900000000000000 + attempt * 1000000 + sequence
        server_send_mono = server_receive_mono + 200000
        response = {
            "protocol": "6G-RDINP",
            "version": "v3b0q-qualification-v3",
            "type": "B0_PROBE_RESPONSE",
            "studyRunId": identity[0],
            "attemptOrdinal": identity[1],
            "trialId": identity[2],
            "probeId": identity[3],
            "challengeNonce": identity[4],
            "clientBootId": identity[5],
            "serverBootId": identity[6],
            "sequence": sequence,
            "responseToAttempt": attempt,
            "requestPayloadSha256": request_hash,
            "serverReceiveWallNs": str(server_receive_wall),
            "serverSendWallNs": str(server_send_wall),
            "serverReceiveMonotonicNs": str(server_receive_mono),
            "serverSendMonotonicNs": str(server_send_mono),
        }
        self.records[key] = {"requestSha256": request_hash, "response": copy.deepcopy(response)}
        return response, "FIRST_EVALUATION"


class ProbeClient(object):
    def __init__(self, identity, sequence, absolute_deadline_ns):
        self.identity = tuple(identity)
        self.sequence = sequence
        self.absolute_deadline_ns = absolute_deadline_ns
        self.sent = {}
        self.sample = None

    def send_attempt(self, attempt, wall_ns, mono_ns):
        if not isinstance(attempt, int) or isinstance(attempt, bool) or not 1 <= attempt <= 9:
            raise ProbeError("MESSAGE_ATTEMPT_INVALID")
        request = make_request(self.identity, self.sequence, attempt, wall_ns, mono_ns)
        encoded = canonical_bytes(request)
        existing = self.sent.get(attempt)
        if existing is not None and existing["bytes"] != encoded:
            raise ProbeError("PROBE_ATTEMPT_CONTENT_COLLISION")
        self.sent[attempt] = {"bytes": encoded, "sha256": sha256(encoded), "request": request}
        return request

    def accept_response(self, response, receive_mono_ns):
        if self.sample is not None:
            return None, "TERMINAL_SAMPLE_ALREADY_ACCEPTED"
        if receive_mono_ns >= self.absolute_deadline_ns:
            return None, "DEADLINE_EXCEEDED"
        expected_identity = {
            "protocol": "6G-RDINP",
            "version": "v3b0q-qualification-v3",
            "type": "B0_PROBE_RESPONSE",
            "studyRunId": self.identity[0],
            "attemptOrdinal": self.identity[1],
            "trialId": self.identity[2],
            "probeId": self.identity[3],
            "challengeNonce": self.identity[4],
            "clientBootId": self.identity[5],
            "serverBootId": self.identity[6],
        }
        if any(response.get(field) != value for field, value in expected_identity.items()):
            return None, "RESPONSE_IDENTITY_MISMATCH"
        attempt = response.get("responseToAttempt")
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt not in self.sent:
            return None, "RESPONSE_ATTEMPT_MISMATCH"
        if response.get("sequence") != self.sequence:
            return None, "SAMPLE_SEQUENCE_MISMATCH"
        request = self.sent[attempt]
        response_digest = response.get("requestPayloadSha256")
        if response_digest != request["sha256"]:
            if any(entry["sha256"] == response_digest for entry in self.sent.values()):
                return None, "RESPONSE_ATTEMPT_MISMATCH"
            return None, "EVIDENCE_DIGEST_MISMATCH"
        sample = {
            "sequence": self.sequence,
            "attempt": attempt,
            "clientSendWallNs": request["request"]["clientSendWallNs"],
            "clientSendMonotonicNs": request["request"]["clientSendMonotonicNs"],
            "serverReceiveWallNs": response["serverReceiveWallNs"],
            "serverSendWallNs": response["serverSendWallNs"],
            "serverReceiveMonotonicNs": response["serverReceiveMonotonicNs"],
            "serverSendMonotonicNs": response["serverSendMonotonicNs"],
        }
        self.sample = sample
        return sample, "SAMPLE_ACCEPTED"


def run_loss_enumeration(max_attempts, burst_bound, rto_ns):
    rows = []
    for attempts in range(1, max_attempts + 1):
        request_words = legal_loss_words(attempts, burst_bound)
        trace_count = 0
        construction_failure_count = 0
        unfulfilled_trace_count = 0
        verified = 0
        for request_word in request_words:
            delivered_attempts = [index + 1 for index, symbol in enumerate(request_word)
                                  if symbol == "D"]
            response_words = legal_loss_words(len(delivered_attempts), burst_bound)
            for response_word in response_words:
                trace_count += 1
                client = ProbeClient(
                    ("v3b0-probe-run", 1, "trial", "probe", "a" * 64, "b" * 64, "c" * 64),
                    sequence=7,
                    absolute_deadline_ns=attempts * rto_ns,
                )
                server = ProbeServerCache()
                response_index = 0
                accepted = False
                construction_failed = False
                for attempt, request_status in enumerate(request_word, 1):
                    send_mono = (attempt - 1) * rto_ns
                    send_wall = 1700000000000000000 + send_mono + attempt * 13
                    request = client.send_attempt(attempt, send_wall, send_mono)
                    if request_status == "L":
                        continue
                    response, _ = server.receive(client.identity, client.sequence, request)
                    response_status = response_word[response_index]
                    response_index += 1
                    if response_status == "L":
                        continue
                    received_at = send_mono + 2000000
                    sample, status = client.accept_response(response, received_at)
                    if status != "SAMPLE_ACCEPTED" or sample["attempt"] != attempt:
                        construction_failure_count += 1
                        construction_failed = True
                        break
                    request_entry = client.sent[attempt]
                    if (sample["clientSendWallNs"] != request_entry["request"]["clientSendWallNs"] or
                            sample["clientSendMonotonicNs"] != request_entry["request"]["clientSendMonotonicNs"]):
                        construction_failure_count += 1
                        construction_failed = True
                        break
                    verified += 1
                    accepted = True
                    break
                if not accepted and not construction_failed:
                    unfulfilled_trace_count += 1
        rows.append({
            "attempts": attempts,
            "requestWordCount": len(request_words),
            "tracePairCount": trace_count,
            "sampleConstructionFailures": construction_failure_count,
            "unfulfilledTraceCount": unfulfilled_trace_count,
            "verifiedSuccessfulTraces": verified,
        })
    return rows


def run_semantic_cases(max_attempts, rto_ns):
    cases = []
    identity = ("run", 1, "trial", "probe", "a" * 64, "b" * 64, "c" * 64)
    client = ProbeClient(identity, 4, max_attempts * rto_ns)
    server = ProbeServerCache()

    request1 = client.send_attempt(1, 1000, 100)
    replay1 = client.send_attempt(1, 1000, 100)
    request2 = client.send_attempt(2, 1000 + rto_ns + 13, 100 + rto_ns)
    add_case(cases, "new-attempt-has-fresh-client-anchors-and-new-bytes",
             request1["clientSendMonotonicNs"] != request2["clientSendMonotonicNs"] and
             canonical_bytes(request1) != canonical_bytes(request2),
             {"request1Digest": sha256(canonical_bytes(request1)),
              "request2Digest": sha256(canonical_bytes(request2))})

    first_response, first_status = server.receive(identity, 4, request1)
    replay_response, replay_status = server.receive(identity, 4, replay1)
    add_case(cases, "same-attempt-byte-identical-replay-uses-one-server-evaluation",
             first_status == "FIRST_EVALUATION" and replay_status == "CACHED_REPLAY" and
             first_response == replay_response and server.semantic_evaluations == 1,
             {"firstStatus": first_status, "replayStatus": replay_status,
              "serverEvaluations": server.semantic_evaluations})

    second_response, second_status = server.receive(identity, 4, request2)
    add_case(cases, "new-attempt-has-distinct-response-anchor-and-request-digest",
             second_status == "FIRST_EVALUATION" and
             second_response["responseToAttempt"] == 2 and
             second_response["requestPayloadSha256"] == client.sent[2]["sha256"] and
             second_response["serverReceiveMonotonicNs"] != first_response["serverReceiveMonotonicNs"],
             {"status": second_status, "responseToAttempt": second_response["responseToAttempt"],
              "serverEvaluations": server.semantic_evaluations})

    altered = copy.deepcopy(request1)
    altered["clientSendMonotonicNs"] = "101"
    collision = False
    try:
        server.receive(identity, 4, altered)
    except ProbeError as error:
        collision = str(error) == "PROBE_ATTEMPT_CONTENT_COLLISION"
    finish_decision = server.trial_finish_decision(identity)
    post_collision_replay_rejected = False
    try:
        server.receive(identity, 4, request2)
    except ProbeError as error:
        post_collision_replay_rejected = str(error) == "TRIAL_INVALID"
    add_case(cases, "collision-latches-trial-invalid-and-finish-rejects",
             collision and post_collision_replay_rejected and
             finish_decision == {"accepted": False, "reason": "PROBE_ATTEMPT_CONTENT_COLLISION"} and
             server.semantic_evaluations == 2,
             {"collisionRejected": collision,
              "postCollisionReplayRejected": post_collision_replay_rejected,
              "finishDecision": finish_decision,
              "serverEvaluations": server.semantic_evaluations})

    wrong_attempt = copy.deepcopy(first_response)
    wrong_attempt["responseToAttempt"] = 2
    bad_sample, bad_status = client.accept_response(wrong_attempt, rto_ns + 101)
    add_case(cases, "wrong-responseToAttempt-cannot-borrow-other-attempt-anchor",
             bad_sample is None and bad_status == "RESPONSE_ATTEMPT_MISMATCH",
             {"sample": bad_sample, "status": bad_status})

    unknown_digest = copy.deepcopy(first_response)
    unknown_digest["requestPayloadSha256"] = "0" * 64
    unknown_sample, unknown_status = client.accept_response(unknown_digest, rto_ns + 101)
    add_case(cases, "unknown-original-request-digest-fails-closed",
             unknown_sample is None and unknown_status == "EVIDENCE_DIGEST_MISMATCH",
             {"sample": unknown_sample, "status": unknown_status})

    wrong_identity = copy.deepcopy(first_response)
    wrong_identity["serverBootId"] = "d" * 64
    identity_sample, identity_status = client.accept_response(wrong_identity, rto_ns + 101)
    add_case(cases, "response-from-other-server-boot-is-rejected-before-sample-construction",
             identity_sample is None and identity_status == "RESPONSE_IDENTITY_MISMATCH",
             {"sample": identity_sample, "status": identity_status})

    accepted, accepted_status = client.accept_response(first_response, rto_ns + 102)
    stale_duplicate, stale_status = client.accept_response(first_response, rto_ns + 103)
    add_case(cases, "accepted-response-uses-matching-attempt-anchor-and-terminal-is-absorbing",
             accepted_status == "SAMPLE_ACCEPTED" and accepted["attempt"] == 1 and
             accepted["clientSendMonotonicNs"] == "100" and stale_duplicate is None and
             stale_status == "TERMINAL_SAMPLE_ALREADY_ACCEPTED",
             {"sample": accepted, "lateStatus": stale_status,
              "responseReceivedAfterAttempt2Send":
                  rto_ns + 102 > int(client.sent[2]["request"]["clientSendMonotonicNs"])})

    deadline_client = ProbeClient(identity, 5, max_attempts * rto_ns)
    deadline_request = deadline_client.send_attempt(1, 2000, 200)
    deadline_response, _ = ProbeServerCache().receive(identity, 5, deadline_request)
    at_deadline, at_deadline_status = deadline_client.accept_response(
        deadline_response, max_attempts * rto_ns)
    before_deadline, before_deadline_status = deadline_client.accept_response(
        deadline_response, max_attempts * rto_ns - 1)
    add_case(cases, "absolute-deadline-is-strict-and-predeadline-response-is-accepted",
             at_deadline is None and at_deadline_status == "DEADLINE_EXCEEDED" and
             before_deadline_status == "SAMPLE_ACCEPTED",
             {"atDeadline": at_deadline_status, "oneNsBefore": before_deadline_status})

    too_many_attempts = False
    try:
        deadline_client.send_attempt(10, 3000, 300)
    except ProbeError as error:
        too_many_attempts = str(error) == "MESSAGE_ATTEMPT_INVALID"
    add_case(cases, "attempt-above-profile-cap-rejected", too_many_attempts,
             {"attempt10Rejected": too_many_attempts, "maxAttempts": max_attempts})
    return cases


def add_case(cases, name, passed, actual, expected=None):
    cases.append({"case": name, "pass": bool(passed), "actual": actual,
                  "expected": expected if expected is not None else True})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="write a new result JSON; refuses overwrite")
    args = parser.parse_args()
    profile_document = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    constants = constants_from_retry_model(RETRY_MODEL_PATH)
    profile = profile_document["profile"]
    max_attempts = profile["maxAttempts"]
    rto_ns = int(profile["rtoNs"])
    if constants != PROTOCOL_RTO_ASSUMPTIONS:
        raise ValueError("retry model constants changed: %r" % constants)
    if max_attempts != constants["MAX_ATTEMPTS"]:
        raise ValueError("probe candidate maxAttempts differs from retry model")
    semantic_cases = run_semantic_cases(max_attempts, rto_ns)
    loss_rows = run_loss_enumeration(max_attempts, constants["BURST_BOUND"], rto_ns)
    failures = [case for case in semantic_cases if not case["pass"]]
    max_attempt_row = loss_rows[-1]
    if max_attempt_row["sampleConstructionFailures"] != 0 or max_attempt_row["unfulfilledTraceCount"] != 0:
        failures.append({"case": "all-legal-b2-traces-at-a9-produce-a-sample", "pass": False,
                         "actual": max_attempt_row,
                         "expected": "zero sample construction failures and zero unfulfilled traces"})

    result = {
        "status": "PASS_PROBE_ATTEMPT_REFERENCE_MODEL" if not failures else "FAIL",
        "scope": "finite PROBE fresh-anchor/cache/correlation model combined with per-direction burst-loss words; no endpoint or network",
        "assumptions": {
            "burstBoundPerDirection": constants["BURST_BOUND"],
            "maxAttempts": max_attempts,
            "rtoNs": str(rto_ns),
            "absoluteOperationDeadlineNs": str(max_attempts * rto_ns),
            "timelyResponseNsAfterSend": "2000000",
            "lossDefinition": "separate request-direction and delivered-response-direction loss words; each has no more than B consecutive losses",
        },
        "semanticCaseCount": len(semantic_cases),
        "semanticCasesPassed": sum(1 for case in semantic_cases if case["pass"]),
        "semanticCases": semantic_cases,
        "lossEnumeration": loss_rows,
        "a9TracePairs": max_attempt_row["tracePairCount"],
        "a9VerifiedSuccessfulTraces": max_attempt_row["verifiedSuccessfulTraces"],
        "a9SampleConstructionFailures": max_attempt_row["sampleConstructionFailures"],
        "a9UnfulfilledTraceCount": max_attempt_row["unfulfilledTraceCount"],
        "failures": failures,
        "inputSha256": {
            "candidateAgeProfile": sha256_file(PROFILE_PATH),
            "retryModelSource": sha256_file(RETRY_MODEL_PATH),
        },
        "checkerSha256": sha256_file(Path(__file__).resolve()),
        "limitations": [
            "This model covers one sequence and the registered loss-word abstraction; it does not combine all protocol phases or implement a real timeout scheduler.",
            "Response reordering and absolute-deadline edge cases are checked as focused semantic fixtures, not exhaustively combined with every loss trace.",
            "Server cache persistence, OS/process restart, real sendto timestamps, endpoint byte serialization, and UDP/PCAP behavior are not tested.",
            "The result depends on the per-direction burst-loss and timely-response assumptions stated above; it does not cover arbitrary partition or unconstrained cross-direction loss.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if not failures else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError, SyntaxError) as error:
        sys.stderr.write("probe attempt model failed: %s\n" % error)
        sys.exit(1)
