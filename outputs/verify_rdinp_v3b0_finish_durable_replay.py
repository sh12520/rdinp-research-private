#!/usr/bin/env python3
"""Exercise a local SQLite reference model for durable FINISH replay.

This is a synthetic storage model, not the V3 endpoint or a host qualification
test. Temporary databases are created under TemporaryDirectory and removed on
process exit.
"""
from __future__ import print_function

import argparse
import copy
import hashlib
import json
import sqlite3
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CONTROL_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"
COMPLETION_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json"


class SimulatedCrash(Exception):
    pass


class FinishCollision(Exception):
    pass


class SecondFinishId(Exception):
    pass


class InvalidAttempt(Exception):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def open_store(path):
    connection = sqlite3.connect(str(path), timeout=2.0)
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS finish_terminal ("
        "scope TEXT PRIMARY KEY, request_id TEXT NOT NULL, semantic_sha256 TEXT NOT NULL, "
        "terminal_json TEXT NOT NULL)"
    )
    connection.commit()
    return connection


def receive_finish(connection, scope, request, request_id_field, evaluate,
                   crash_point=None):
    attempt = request.get("messageAttempt")
    if not isinstance(attempt, int) or isinstance(attempt, bool) or not 1 <= attempt <= 9:
        raise InvalidAttempt("messageAttempt must be an integer in 1..9")
    request_id = request.get(request_id_field)
    semantic_request = dict(request)
    semantic_request.pop("messageAttempt", None)
    semantic_sha256 = hashlib.sha256(canonical(semantic_request).encode("utf-8")).hexdigest()

    connection.execute("BEGIN IMMEDIATE")
    row = connection.execute(
        "SELECT request_id, semantic_sha256, terminal_json FROM finish_terminal WHERE scope=?",
        (scope,)
    ).fetchone()
    if row is not None:
        connection.rollback()
        stored_id, stored_semantic_sha256, terminal_json = row
        if request_id != stored_id:
            raise SecondFinishId("a different FINISH request ID followed terminal state")
        if semantic_sha256 != stored_semantic_sha256:
            raise FinishCollision("the same FINISH request ID changed semantic content")
        response = json.loads(terminal_json)
        response["responseToAttempt"] = attempt
        response["delivery"] = "CACHED_REPLAY"
        return response

    terminal = evaluate(request)
    encoded_terminal = canonical(terminal)
    connection.execute(
        "INSERT INTO finish_terminal(scope, request_id, semantic_sha256, terminal_json) VALUES (?, ?, ?, ?)",
        (scope, request_id, semantic_sha256, encoded_terminal)
    )
    if crash_point == "before_commit":
        connection.rollback()
        raise SimulatedCrash("simulated process loss before terminal transaction commit")
    connection.commit()
    if crash_point == "after_commit_before_ack":
        raise SimulatedCrash("simulated process loss after commit and before ACK send")
    response = json.loads(encoded_terminal)
    response["responseToAttempt"] = attempt
    response["delivery"] = "FIRST_RESULT"
    return response


def fixture():
    request = {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_TRIAL_FINISH",
        "studyRunId": "v3b0q-durable-run1",
        "attemptOrdinal": 1,
        "trialId": "V3B0Q-NO_LOSS-C1",
        "probeId": "probe-c1",
        "challengeNonce": "a" * 64,
        "clientBootId": "b" * 64,
        "serverBootId": "c" * 64,
        "trialFinishRequestId": "e" * 64,
        "candidateCertificateSha256": "d" * 64,
        "observationIds": ["ISSUE", "MID", "PRE_EXPIRY", "POST_EXPIRY"],
        "messageAttempt": 1,
    }
    terminal = {
        "accepted": True,
        "reason": "NONE",
        "observedProbeAttempts": 79,
        "observedLifecycleEvaluations": 3,
    }
    return request, terminal


def add_case(cases, name, condition, expected, actual):
    cases.append({"case": name, "pass": bool(condition), "expected": expected, "actual": actual})


def run_cases():
    cases = []
    with tempfile.TemporaryDirectory(prefix="rdinp-finish-durable-") as directory:
        database = Path(directory) / "finish.sqlite3"
        request, accepted_terminal = fixture()
        evaluation_calls = [0]

        def evaluate(_request):
            evaluation_calls[0] += 1
            return copy.deepcopy(accepted_terminal)

        connection = open_store(database)
        first = receive_finish(connection, "trial:run1:1:C1", request,
                               "trialFinishRequestId", evaluate)
        add_case(cases, "first-finish-committed-before-first-result",
                 first["delivery"] == "FIRST_RESULT" and first["accepted"] is True and
                 "responseToAttempt" not in json.loads(connection.execute(
                     "SELECT terminal_json FROM finish_terminal WHERE scope=?",
                     ("trial:run1:1:C1",)).fetchone()[0]),
                 "terminal result commits without transport attempt metadata before ACK is returned",
                 {"response": first, "evaluationCalls": evaluation_calls[0]})
        connection.close()

        # Close/reopen is a process-lifetime boundary; the file remains in the
        # temporary directory for this test, and no project/user data is touched.
        connection = open_store(database)
        retry = copy.deepcopy(request)
        retry["messageAttempt"] = 2
        replay = receive_finish(connection, "trial:run1:1:C1", retry,
                                 "trialFinishRequestId", evaluate)
        add_case(cases, "same-semantic-finish-replays-after-reopen",
                 replay["delivery"] == "CACHED_REPLAY" and replay["responseToAttempt"] == 2 and
                 replay["accepted"] is True and evaluation_calls[0] == 1,
                 "cached terminal result after reopen; responseToAttempt advances; no reevaluation",
                 {"response": replay, "evaluationCalls": evaluation_calls[0]})

        mutated = copy.deepcopy(retry)
        mutated["observationIds"] = ["ISSUE", "PRE_EXPIRY", "MID", "POST_EXPIRY"]
        try:
            receive_finish(connection, "trial:run1:1:C1", mutated,
                           "trialFinishRequestId", evaluate)
            collision = False
        except FinishCollision:
            collision = True
        add_case(cases, "same-request-id-mutated-content-rejected-after-reopen",
                 collision and evaluation_calls[0] == 1,
                 "semantic collision rejected and committed terminal result remains unchanged",
                 {"collisionRejected": collision, "evaluationCalls": evaluation_calls[0]})

        second_id = copy.deepcopy(retry)
        second_id["trialFinishRequestId"] = "f" * 64
        try:
            receive_finish(connection, "trial:run1:1:C1", second_id,
                           "trialFinishRequestId", evaluate)
            second_rejected = False
        except SecondFinishId:
            second_rejected = True
        add_case(cases, "new-request-id-after-terminal-rejected-after-reopen",
                 second_rejected and evaluation_calls[0] == 1,
                 "second request ID cannot replace the stored terminal operation",
                 {"secondIdRejected": second_rejected, "evaluationCalls": evaluation_calls[0]})
        connection.close()

        # Commit-before-ACK crash: no response was emitted, but the durable
        # result is present for the next process.
        request_after_commit_crash = copy.deepcopy(request)
        request_after_commit_crash["trialFinishRequestId"] = "1" * 64
        request_after_commit_crash["trialId"] = "V3B0Q-RESPONSE_DROP_2-C2"
        after_commit_calls = [0]

        def evaluate_after_commit(_request):
            after_commit_calls[0] += 1
            return copy.deepcopy(accepted_terminal)

        connection = open_store(database)
        crash_seen = False
        try:
            receive_finish(connection, "trial:run1:2:C2", request_after_commit_crash,
                           "trialFinishRequestId", evaluate_after_commit,
                           crash_point="after_commit_before_ack")
        except SimulatedCrash:
            crash_seen = True
        connection.close()
        connection = open_store(database)
        retry_after_restart = copy.deepcopy(request_after_commit_crash)
        retry_after_restart["messageAttempt"] = 2
        recovered = receive_finish(connection, "trial:run1:2:C2", retry_after_restart,
                                   "trialFinishRequestId", evaluate_after_commit)
        add_case(cases, "committed-terminal-recovered-after-lost-first-ack",
                 crash_seen and recovered["delivery"] == "CACHED_REPLAY" and
                 recovered["accepted"] is True and after_commit_calls[0] == 1,
                 "ACK loss after commit recovers the identical terminal result without reevaluation",
                 {"simulatedCrash": crash_seen, "response": recovered,
                  "evaluationCalls": after_commit_calls[0]})
        connection.close()

        # Pre-commit crash: transaction rolls back, so a pure evaluator may be
        # rerun; any side effects must share this transaction or be idempotent.
        precommit_request = copy.deepcopy(request)
        precommit_request["trialFinishRequestId"] = "2" * 64
        precommit_request["trialId"] = "V3B0Q-B2_COMPOSED_WORST-C3"
        precommit_calls = [0]

        def evaluate_precommit(_request):
            precommit_calls[0] += 1
            return copy.deepcopy(accepted_terminal)

        connection = open_store(database)
        precommit_crash_seen = False
        try:
            receive_finish(connection, "trial:run1:3:C3", precommit_request,
                           "trialFinishRequestId", evaluate_precommit,
                           crash_point="before_commit")
        except SimulatedCrash:
            precommit_crash_seen = True
        connection.close()
        connection = open_store(database)
        retry_precommit = copy.deepcopy(precommit_request)
        retry_precommit["messageAttempt"] = 2
        precommit_recovered = receive_finish(connection, "trial:run1:3:C3", retry_precommit,
                                              "trialFinishRequestId", evaluate_precommit)
        row_count = connection.execute(
            "SELECT COUNT(*) FROM finish_terminal WHERE scope=?", ("trial:run1:3:C3",)
        ).fetchone()[0]
        add_case(cases, "precommit-crash-rolls-back-before-retry",
                 precommit_crash_seen and precommit_recovered["delivery"] == "FIRST_RESULT" and
                 precommit_recovered["accepted"] is True and precommit_calls[0] == 2 and row_count == 1,
                 "uncommitted result is absent; retry evaluates again and commits one terminal row",
                 {"simulatedCrash": precommit_crash_seen, "response": precommit_recovered,
                  "evaluationCalls": precommit_calls[0], "terminalRows": row_count})
        connection.close()

        # Terminal rejection is durable too; replay must not turn it into pass.
        rejected_request = copy.deepcopy(request)
        rejected_request["trialFinishRequestId"] = "3" * 64
        rejected_request["trialId"] = "V3B0Q-REJECTED-C4"
        rejected_calls = [0]

        def evaluate_rejected(_request):
            rejected_calls[0] += 1
            return {"accepted": False, "reason": "SAMPLE_SET_MISMATCH",
                    "observedProbeAttempts": 78, "observedLifecycleEvaluations": 2}

        connection = open_store(database)
        rejected_first = receive_finish(connection, "trial:run1:4:C4", rejected_request,
                                        "trialFinishRequestId", evaluate_rejected)
        connection.close()
        connection = open_store(database)
        rejected_retry = copy.deepcopy(rejected_request)
        rejected_retry["messageAttempt"] = 2
        rejected_replay = receive_finish(connection, "trial:run1:4:C4", rejected_retry,
                                         "trialFinishRequestId", evaluate_rejected)
        add_case(cases, "rejected-terminal-remains-rejected-after-reopen",
                 rejected_first["accepted"] is False and rejected_replay["accepted"] is False and
                 rejected_replay["reason"] == "SAMPLE_SET_MISMATCH" and
                 rejected_replay["observedLifecycleEvaluations"] == 2 and rejected_calls[0] == 1,
                 "durable rejection is replayed unchanged; no retry reevaluation",
                 {"first": rejected_first, "replay": rejected_replay,
                  "evaluationCalls": rejected_calls[0]})
        connection.close()

        connection = open_store(database)
        invalid_attempt = copy.deepcopy(request)
        invalid_attempt["trialFinishRequestId"] = "4" * 64
        invalid_attempt["trialId"] = "V3B0Q-INVALID-ATTEMPT-C5"
        invalid_attempt["messageAttempt"] = True
        invalid_rejected = False
        try:
            receive_finish(connection, "trial:run1:5:C5", invalid_attempt,
                           "trialFinishRequestId", evaluate)
        except InvalidAttempt:
            invalid_rejected = True
        no_invalid_row = connection.execute(
            "SELECT COUNT(*) FROM finish_terminal WHERE scope=?", ("trial:run1:5:C5",)
        ).fetchone()[0] == 0
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        add_case(cases, "invalid-attempt-rejected-without-row-or-evaluation",
                 invalid_rejected and no_invalid_row and integrity == "ok",
                 "boolean attempt is invalid, no terminal row is written, SQLite integrity is ok",
                 {"invalidRejected": invalid_rejected, "noRow": no_invalid_row,
                  "integrityCheck": integrity})
        connection.close()
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="create a new JSON result file; refuses overwrite")
    args = parser.parse_args()
    cases = run_cases()
    failures = [case for case in cases if not case["pass"]]
    result = {
        "status": "PASS" if not failures else "FAIL",
        "scope": "synthetic SQLite FINISH terminal store; process close/reopen and commit-boundary faults only; no production endpoint or host crash qualification",
        "caseCount": len(cases),
        "passed": sum(1 for case in cases if case["pass"]),
        "cases": cases,
        "failures": failures,
        "inputSha256": {
            "controlSchema": sha256_file(CONTROL_SCHEMA),
            "completionSchema": sha256_file(COMPLETION_SCHEMA),
        },
        "validatorSha256": sha256_file(Path(__file__).resolve()),
        "limitations": [
            "The SQLite store is a local reference model; it is not the remote server database or endpoint code.",
            "Crash points are deterministic exceptions at transaction boundaries, not OS process termination or power loss.",
            "Pre-commit retry reevaluates; evaluation side effects must be transactionally coupled or independently idempotent.",
            "Filesystem durability, concurrent writers, WAL recovery, and actual ACK transmission ordering remain unqualified.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
