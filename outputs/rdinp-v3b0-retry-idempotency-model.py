#!/usr/bin/env python3
"""Finite-state checker for bounded-loss retries, ACK correlation and replay.

This is an abstract local model, not a protocol endpoint or network test. It
checks one stop-and-wait logical operation under B=2, A<=9, no process crash,
and the registered timely-round-trip assumption. Request and response
reordering, same-attempt duplicates, semantic collisions, and the absolute
deadline boundary are modeled separately and exhaustively over the finite
attempt domain.
"""
from __future__ import print_function

import argparse
import hashlib
import itertools
import json
import sys


BURST_BOUND = 2
MAX_ATTEMPTS = 9
RTO_NS = 80 * 1000000
FIXED_OPERATION_DIGEST = hashlib.sha256(b"fixed semantic operation").hexdigest()
CONFLICTING_OPERATION_DIGEST = hashlib.sha256(b"changed semantic operation").hexdigest()
REQUEST_ID = "observation-request-fixed"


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


class ServerOperation(object):
    """One idempotency record; messageAttempt is transport, not its key."""

    def __init__(self):
        self.state = "UNSEEN"
        self.semantic_digest = None
        self.evaluations = 0
        self.cached_decision = None

    def receive(self, request_id, attempt, semantic_digest):
        if self.state == "INVALIDATED":
            return {"accepted": False, "reason": "OPERATION_INVALIDATED"}
        if request_id != REQUEST_ID:
            return {"accepted": False, "reason": "REQUEST_ID_MISMATCH"}
        if self.state == "UNSEEN":
            self.state = "EVALUATED"
            self.semantic_digest = semantic_digest
            self.cached_decision = "CACHED_ORACLE_DECISION"
            self.evaluations += 1
        elif semantic_digest != self.semantic_digest:
            self.state = "INVALIDATED"
            return {"accepted": False, "reason": "SEMANTIC_COLLISION"}
        return {
            "accepted": True,
            "responseToAttempt": attempt,
            "decision": self.cached_decision,
            "semanticDigest": self.semantic_digest,
        }


class ClientOperation(object):
    """Client with absorbing result/deadline states and strict cutoff."""

    def __init__(self, attempts):
        self.state = "WAITING"
        self.sent_attempts = set(range(1, attempts + 1))
        self.deadline_ns = attempts * RTO_NS
        self.accepted_attempt = None
        self.accepted_request_id = None

    def expire_if_due(self, now_ns):
        if self.state == "WAITING" and now_ns >= self.deadline_ns:
            self.state = "DEADLINE_EXCEEDED"

    def receive_ack(self, request_id, response_to_attempt, now_ns, valid=True):
        self.expire_if_due(now_ns)
        if self.state != "WAITING":
            return False
        if not valid or request_id != REQUEST_ID:
            return False
        if response_to_attempt not in self.sent_attempts:
            return False
        self.state = "SUCCEEDED"
        self.accepted_attempt = response_to_attempt
        self.accepted_request_id = request_id
        return True


def enumerate_loss_matrix(attempts):
    req_words = legal_loss_words(attempts, BURST_BOUND)
    pairs = 0
    failures = 0
    min_delivered = attempts
    first_failure = None
    possible_ack_sets = set()
    request_order_cases = 0

    for request_word in req_words:
        delivered = tuple(index + 1 for index, outcome in enumerate(request_word)
                          if outcome == "D")
        min_delivered = min(min_delivered, len(delivered))

        # Exhaust every server receive ordering for the delivered attempts.
        # Each retry has one immutable semantic digest/request ID; the attempt
        # number only labels the responseToAttempt value.
        for request_order in itertools.permutations(delivered):
            request_order_cases += 1
            server = ServerOperation()
            emitted = []
            for attempt in request_order:
                response = server.receive(REQUEST_ID, attempt, FIXED_OPERATION_DIGEST)
                if not response["accepted"]:
                    raise AssertionError("same-operation request unexpectedly rejected")
                if response["responseToAttempt"] != attempt:
                    raise AssertionError("responseToAttempt did not echo received attempt")
                emitted.append(response)
            if server.evaluations != (1 if delivered else 0):
                raise AssertionError("server evaluated one logical operation more than once")
            if any(response["decision"] != "CACHED_ORACLE_DECISION" for response in emitted):
                raise AssertionError("retry changed cached semantic decision")

        response_words = legal_loss_words(len(delivered), BURST_BOUND)
        for response_word in response_words:
            pairs += 1
            delivered_positions = tuple(index for index, outcome in enumerate(response_word)
                                        if outcome == "D")
            if not delivered_positions:
                failures += 1
                if first_failure is None:
                    first_failure = {
                        "requestOutcomes": request_word,
                        "responseOutcomesForDeliveredRequests": response_word,
                        "deliveredRequestAttempts": list(delivered),
                    }
            else:
                # Server request processing can reorder arbitrarily. For any
                # fixed response-loss word, its successful positions can map
                # to any subset of the received attempt IDs of the same size.
                success_count = len(delivered_positions)
                for ack_set in itertools.combinations(delivered, success_count):
                    possible_ack_sets.add(tuple(ack_set))

    return {
        "attempts": attempts,
        "requestLossWords": len(req_words),
        "directionalLossTracePairs": pairs,
        "failedPairs": failures,
        "minimumDeliveredRequests": min_delivered,
        "serverRequestOrderingCases": request_order_cases,
        "possibleNonemptyAckAttemptSets": len(possible_ack_sets),
        "possibleAckSets": possible_ack_sets,
        "firstCounterexample": first_failure,
    }


def check_client_reordering_and_deadlines(ack_sets):
    ack_order_cases = 0
    for ack_set in ack_sets:
        for arrival_order in itertools.permutations(ack_set):
            ack_order_cases += 1
            client = ClientOperation(MAX_ATTEMPTS)
            for index, attempt in enumerate(arrival_order):
                accepted = client.receive_ack(
                    REQUEST_ID, attempt, now_ns=index + 1, valid=True
                )
                if accepted:
                    break
            if client.state != "SUCCEEDED" or client.accepted_attempt not in ack_set:
                raise AssertionError("reordered valid ACKs failed to settle the operation")
            first_attempt = client.accepted_attempt
            # A late duplicate or an ACK for another already-sent attempt cannot
            # change the first terminal result.
            client.receive_ack(REQUEST_ID, first_attempt, now_ns=100, valid=True)
            client.receive_ack(REQUEST_ID, MAX_ATTEMPTS, now_ns=101, valid=True)
            if client.state != "SUCCEEDED" or client.accepted_attempt != first_attempt:
                raise AssertionError("post-success ACK changed terminal result")

    # Any sent attempt may return immediately before the absolute deadline,
    # including an old attempt whose per-attempt timer already expired.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        client = ClientOperation(MAX_ATTEMPTS)
        if not client.receive_ack(REQUEST_ID, attempt, client.deadline_ns - 1):
            raise AssertionError("valid pre-deadline old/current ACK was rejected")

    # The exact cutoff wins independent of event ordering; subsequent ACKs do
    # not revive the operation. Unsent attempts and wrong request IDs fail closed.
    exact = ClientOperation(MAX_ATTEMPTS)
    exact.expire_if_due(exact.deadline_ns)
    if exact.state != "DEADLINE_EXCEEDED":
        raise AssertionError("deadline equality was not terminal")
    if exact.receive_ack(REQUEST_ID, 1, exact.deadline_ns):
        raise AssertionError("ACK at exact deadline was accepted")
    if exact.state != "DEADLINE_EXCEEDED":
        raise AssertionError("late ACK revived deadline terminal")

    unsent = ClientOperation(3)
    if unsent.receive_ack(REQUEST_ID, 4, now_ns=1):
        raise AssertionError("ACK for an unsent attempt was accepted")
    wrong_id = ClientOperation(3)
    if wrong_id.receive_ack("other-request", 1, now_ns=1):
        raise AssertionError("ACK for another operation was accepted")
    invalid = ClientOperation(3)
    if invalid.receive_ack(REQUEST_ID, 1, now_ns=1, valid=False):
        raise AssertionError("invalid oracle ACK was accepted")

    return {
        "ackArrivalOrderingsChecked": ack_order_cases,
        "oldAttemptAckJustBeforeDeadlineAccepted": True,
        "ackAtOrAfterDeadlineRejected": True,
        "unsentAttemptRejected": True,
        "wrongRequestIdRejected": True,
        "invalidOracleResultRejected": True,
        "terminalResultAbsorbing": True,
    }


def check_duplicate_and_collision_rules():
    duplicate_responses = 0
    for attempts in range(1, MAX_ATTEMPTS + 1):
        server = ServerOperation()
        for attempt in range(1, attempts + 1):
            first = server.receive(REQUEST_ID, attempt, FIXED_OPERATION_DIGEST)
            duplicate = server.receive(REQUEST_ID, attempt, FIXED_OPERATION_DIGEST)
            if first != duplicate:
                raise AssertionError("identical same-attempt request was not idempotent")
            duplicate_responses += 1
        if server.evaluations != 1:
            raise AssertionError("duplicate transport datagrams caused re-evaluation")

    collision = ServerOperation()
    first = collision.receive(REQUEST_ID, 1, FIXED_OPERATION_DIGEST)
    changed = collision.receive(REQUEST_ID, 2, CONFLICTING_OPERATION_DIGEST)
    replay_after_collision = collision.receive(REQUEST_ID, 3, FIXED_OPERATION_DIGEST)
    if not first["accepted"] or changed.get("reason") != "SEMANTIC_COLLISION":
        raise AssertionError("semantic collision did not fail closed")
    if collision.state != "INVALIDATED" or collision.evaluations != 1:
        raise AssertionError("collision overwrote or re-evaluated cached operation")
    if replay_after_collision.get("reason") != "OPERATION_INVALIDATED":
        raise AssertionError("invalidated operation was revived by replay")
    return {
        "identicalDuplicateDatagramsChecked": duplicate_responses,
        "semanticCollisionFailClosed": True,
        "replayAfterCollisionCannotRevive": True,
        "evaluationsPerLogicalOperation": 1,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="optional new report path; refuses overwrite")
    args = parser.parse_args()

    matrix = [enumerate_loss_matrix(attempts)
              for attempts in range(1, MAX_ATTEMPTS + 1)]
    sufficient = [entry["attempts"] for entry in matrix if entry["failedPairs"] == 0]
    if not sufficient or min(sufficient) != MAX_ATTEMPTS:
        raise AssertionError("unexpected minimum sufficient attempt count")
    if matrix[7]["firstCounterexample"] != {
            "requestOutcomes": "LLDLLDLL",
            "responseOutcomesForDeliveredRequests": "LL",
            "deliveredRequestAttempts": [3, 6],
    }:
        raise AssertionError("A=8 counterexample changed")
    if matrix[8]["failedPairs"] != 0 or matrix[8]["minimumDeliveredRequests"] != 3:
        raise AssertionError("A=9 B=2 guarantee failed")

    ack_sets = set()
    for entry in matrix:
        ack_sets.update(entry.pop("possibleAckSets"))
    client_checks = check_client_reordering_and_deadlines(ack_sets)
    duplicate_checks = check_duplicate_and_collision_rules()
    report = {
        "status": "PASS_ABSTRACT_FINITE_RETRY_IDEMPOTENCY_MODEL",
        "model": "one logical stop-and-wait operation; request/ACK transport attempts; B=2; A=1..9",
        "assumptions": {
            "maximumConsecutiveDropsPerDirection": BURST_BOUND,
            "maximumAttempts": MAX_ATTEMPTS,
            "successfulRoundTripCompletesStrictlyBeforeRto": True,
            "rtoNs": RTO_NS,
            "operationDeadlineNs": MAX_ATTEMPTS * RTO_NS,
            "clientRetriesReuseOperationIdentityAndSemanticFields": True,
            "serverCachesOneSemanticEvaluationPerOperationKey": True,
            "requestAndResponseReorderingAllowedWithinOperation": True,
            "processCrashOrArbitraryDelayModeled": False,
        },
        "lossMatrix": matrix,
        "minimumSufficientAttempts": min(sufficient),
        "allNonemptySuccessfulAckIdentitySets": len(ack_sets),
        "clientReorderingAndDeadlineChecks": client_checks,
        "serverDuplicateAndCollisionChecks": duplicate_checks,
        "limitations": [
            "This is an abstract finite model, not a production client/server implementation test.",
            "The bounded-loss guarantee depends on the stated per-direction burst and timely-round-trip assumptions.",
            "It does not model process crash/restart, durable storage failure, unbounded queueing, or Linux capture lifecycle.",
            "It does not qualify the 80-ms RTO, drift bound, freshness margin, or real cross-host network.",
        ],
    }
    rendered = json.dumps(report, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        sys.stderr.write("abstract retry/idempotency model failed: %s\n" % error)
        sys.exit(1)
