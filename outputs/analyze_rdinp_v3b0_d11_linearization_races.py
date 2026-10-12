#!/usr/bin/env python3
"""Non-binding finite event model for V3-B0 D11 concurrent boundary races.

This model compares protocol policy (A: sent attempts remain eligible until
the operation deadline; B: an attempt retires at its RTO) with two candidate
linearization points (semantic validation completion or atomic terminal latch).
It is synthetic only: it does not model sockets, threads, durable storage,
packet capture, or a real host/network.
"""
from __future__ import print_function

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-d11-linearization-race-analysis-v1-20260924.json"
MS = 1000000


def _attempts(items):
    sent = {}
    for row in items:
        attempt = row["attempt"]
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
            raise ValueError("attempt must be a positive integer")
        if attempt in sent:
            raise ValueError("duplicate sent attempt")
        sent[attempt] = row["sendtoReturnMonoNs"]
    ordered = sorted(sent.items())
    if ordered and ordered[0][0] != 1:
        raise ValueError("the first sent attempt must be 1")
    for index, (attempt, send_ns) in enumerate(ordered):
        if not isinstance(send_ns, int) or isinstance(send_ns, bool) or send_ns < 0:
            raise ValueError("sendtoReturnMonoNs must be a non-negative integer")
        if index and attempt != ordered[index - 1][0] + 1:
            raise ValueError("sent attempts must be contiguous")
        if index and send_ns < ordered[index - 1][1]:
            raise ValueError("sendtoReturnMonoNs must be monotonic")
    return sent


def evaluate_response_race(trace, policy, linearization_point):
    if policy not in ("A_NON_RETIRING", "B_RETIRE_AT_RTO"):
        raise ValueError("unknown RTO policy")
    if linearization_point not in ("SEMANTIC_DECISION", "TERMINAL_LATCH"):
        raise ValueError("unknown linearization point")
    start = trace["operationStartMonoNs"]
    deadline = trace["operationDeadlineMonoNs"]
    rto = trace["rtoNs"]
    attempts_max = trace["maxAttempts"]
    rmax = trace["maxSuccessfulResponseLatencyNs"]
    if deadline != start + attempts_max * rto:
        raise ValueError("deadline must be immutable start + maxAttempts * RTO")
    sent = _attempts(trace["sentAttempts"])
    if rto <= 0 or attempts_max < 1 or sent.get(1) != start:
        raise ValueError("positive RTO/attempt budget and first-send operation anchor are required")
    ordered_sends = sorted(sent.items())
    for index in range(1, len(ordered_sends)):
        if ordered_sends[index][1] < ordered_sends[index - 1][1] + rto:
            raise ValueError("retry send cannot precede the prior attempt RTO")

    candidates = []
    rows = []
    seen_ordinals = set()
    seen_response_ids = set()
    for response in trace["responses"]:
        response_id = response["responseId"]
        attempt = response["responseToAttempt"]
        if not isinstance(response_id, str) or not response_id or response_id in seen_response_ids:
            raise ValueError("responseId must be a unique non-empty string")
        seen_response_ids.add(response_id)
        status = None
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
            status = "RESPONSE_ATTEMPT_INVALID"
        elif attempt not in sent:
            status = "RESPONSE_TO_UNSENT_ATTEMPT"
        elif response.get("identityMatched") is not True or response.get("requestDigestMatched") is not True:
            status = "RESPONSE_BINDING_MISMATCH"
        else:
            receive = response["receiveMonoNs"]
            semantic = response["semanticDecisionMonoNs"]
            latch = response["terminalLatchMonoNs"]
            ordinal = response["linearizationOrdinal"]
            if not all(isinstance(value, int) and not isinstance(value, bool)
                       for value in (receive, semantic, latch, ordinal)):
                raise ValueError("event timestamps and linearizationOrdinal must be integers")
            if receive < sent[attempt] or semantic < receive or latch < semantic:
                raise ValueError("response event timestamps violate send <= receive <= decision <= latch")
            if ordinal < 1 or ordinal in seen_ordinals:
                raise ValueError("linearizationOrdinal must be positive and unique")
            seen_ordinals.add(ordinal)
            point_time = semantic if linearization_point == "SEMANTIC_DECISION" else latch
            cutoff = min(sent[attempt] + rto, deadline)
            if policy == "B_RETIRE_AT_RTO" and point_time >= sent[attempt] + rto:
                status = "ATTEMPT_RETIRED_AT_RTO"
            elif point_time >= deadline:
                status = "OPERATION_DEADLINE_EXCEEDED"
            else:
                candidates.append((point_time, ordinal, response_id, response))
            semantic_claim_violations = []
            semantic_latency = semantic - sent[attempt]
            if semantic >= cutoff:
                semantic_claim_violations.append("SEMANTIC_DECISION_AT_OR_AFTER_ATTEMPT_CUTOFF")
            if semantic_latency > rmax:
                semantic_claim_violations.append("SEMANTIC_RESPONSE_LATENCY_EXCEEDS_RMAX")
            latch_claim_violations = []
            latch_latency = latch - sent[attempt]
            if latch >= deadline:
                latch_claim_violations.append("TERMINAL_LATCH_AT_OR_AFTER_OPERATION_DEADLINE")
            if latch_latency > rmax:
                latch_claim_violations.append("TERMINAL_LATCH_LATENCY_EXCEEDS_RMAX")
            row = {
                "responseId": response_id,
                "responseToAttempt": attempt,
                "selectedLinearizationMonoNs": point_time,
                "matchedAttemptCutoffMonoNs": cutoff,
                "semanticTimingClaim": "PASS" if not semantic_claim_violations else "VIOLATION",
                "semanticTimingViolations": semantic_claim_violations,
                "terminalVisibilityClaim": "PASS" if not latch_claim_violations else "VIOLATION",
                "terminalVisibilityViolations": latch_claim_violations,
            }
        if status is not None:
            row = {"responseId": response_id,
                   "responseToAttempt": attempt,
                   "status": status}
        rows.append(row)

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    winner_id = candidates[0][2] if candidates else None
    candidate_status = {item[2]: ("TERMINAL_LATCHED" if item[2] == winner_id
                                  else "TERMINAL_ALREADY_LATCHED")
                        for item in candidates}
    for row in rows:
        if "status" not in row:
            row["status"] = candidate_status[row["responseId"]]
    winner = next((row for row in rows if row["responseId"] == winner_id), None)
    return {
        "policy": policy,
        "linearizationPoint": linearization_point,
        "protocolOutcome": "ACCEPTED" if winner_id is not None else "NO_RESPONSE_ACCEPTED",
        "winningResponseId": winner_id,
        "winningAttempt": winner["responseToAttempt"] if winner else None,
        "responses": rows,
        "singleTerminalLatch": sum(1 for row in rows if row.get("status") == "TERMINAL_LATCHED") <= 1,
    }


def evaluate_finish_order(trace):
    commit = trace["probeRecordCommitMonoNs"]
    response_send = trace["probeResponseSendMonoNs"]
    client_receive = trace["clientResponseReceiveMonoNs"]
    finish_send = trace["finishSendMonoNs"]
    finish_receive = trace["finishReceiveMonoNs"]
    finish_decision = trace["finishDecisionMonoNs"]
    values = (commit, response_send, client_receive, finish_send,
              finish_receive, finish_decision)
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in values):
        raise ValueError("finish schedule timestamps must be integers")
    if not (response_send <= client_receive <= finish_send <= finish_receive <= finish_decision):
        raise ValueError("client/server FINISH causal order is malformed")
    commit_before_send = commit <= response_send
    record_visible_at_finish = commit <= finish_decision
    return {
        "probeRecordCommittedBeforeResponseSend": commit_before_send,
        "probeRecordVisibleAtFinishDecision": record_visible_at_finish,
        "finishAcceptedForOneExpectedSample": record_visible_at_finish,
        "candidateInvariantPass": commit_before_send and record_visible_at_finish,
        "counterexample": not commit_before_send,
    }


def build_response_cases():
    return [
        {
            "caseId": "old_attempt_response_after_retry_send",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS,
            "maxSuccessfulResponseLatencyNs": 20 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0},
                             {"attempt": 2, "sendtoReturnMonoNs": 11 * MS}],
            "responses": [{"responseId": "old-a1", "responseToAttempt": 1,
                           "receiveMonoNs": 11_500_000,
                           "semanticDecisionMonoNs": 12 * MS,
                           "terminalLatchMonoNs": 12_200_000,
                           "linearizationOrdinal": 1,
                           "identityMatched": True, "requestDigestMatched": True}],
        },
        {
            "caseId": "semantic_decision_before_deadline_latch_at_deadline",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS,
            "maxSuccessfulResponseLatencyNs": 20 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0},
                             {"attempt": 2, "sendtoReturnMonoNs": 20 * MS}],
            "responses": [{"responseId": "a2-at-deadline", "responseToAttempt": 2,
                           "receiveMonoNs": 29 * MS,
                           "semanticDecisionMonoNs": 29_500_000,
                           "terminalLatchMonoNs": 30 * MS,
                           "linearizationOrdinal": 1,
                           "identityMatched": True, "requestDigestMatched": True}],
        },
        {
            "caseId": "semantic-order_and_latch-order_choose_different_responses",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS,
            "maxSuccessfulResponseLatencyNs": 20 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0},
                             {"attempt": 2, "sendtoReturnMonoNs": 11 * MS}],
            "responses": [
                {"responseId": "a2", "responseToAttempt": 2,
                 "receiveMonoNs": 12 * MS, "semanticDecisionMonoNs": 13 * MS,
                 "terminalLatchMonoNs": 16 * MS, "linearizationOrdinal": 1,
                 "identityMatched": True, "requestDigestMatched": True},
                {"responseId": "a1-late", "responseToAttempt": 1,
                 "receiveMonoNs": 12_500_000, "semanticDecisionMonoNs": 14 * MS,
                 "terminalLatchMonoNs": 15 * MS, "linearizationOrdinal": 2,
                 "identityMatched": True, "requestDigestMatched": True},
            ],
        },
        {
            "caseId": "two_identical_deliveries_have_one_serialized_winner",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS,
            "maxSuccessfulResponseLatencyNs": 20 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0}],
            "responses": [
                {"responseId": "duplicate-1", "responseToAttempt": 1,
                 "receiveMonoNs": 5 * MS, "semanticDecisionMonoNs": 6 * MS,
                 "terminalLatchMonoNs": 8 * MS, "linearizationOrdinal": 1,
                 "identityMatched": True, "requestDigestMatched": True},
                {"responseId": "duplicate-2", "responseToAttempt": 1,
                 "receiveMonoNs": 5 * MS, "semanticDecisionMonoNs": 6 * MS,
                 "terminalLatchMonoNs": 8 * MS, "linearizationOrdinal": 2,
                 "identityMatched": True, "requestDigestMatched": True},
            ],
        },
        {
            "caseId": "receive_before_rto_but_semantic_decision_at_cutoff",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS,
            "maxSuccessfulResponseLatencyNs": 20 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0}],
            "responses": [{"responseId": "decision-at-rto", "responseToAttempt": 1,
                           "receiveMonoNs": 9 * MS,
                           "semanticDecisionMonoNs": 10 * MS,
                           "terminalLatchMonoNs": 10_100_000,
                           "linearizationOrdinal": 1,
                           "identityMatched": True, "requestDigestMatched": True}],
        },
        {
            "caseId": "identity_mismatch_never_wins_race",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS,
            "maxSuccessfulResponseLatencyNs": 20 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0}],
            "responses": [{"responseId": "wrong-binding", "responseToAttempt": 1,
                           "receiveMonoNs": 3 * MS,
                           "semanticDecisionMonoNs": 4 * MS,
                           "terminalLatchMonoNs": 5 * MS,
                           "linearizationOrdinal": 1,
                           "identityMatched": False, "requestDigestMatched": True}],
        },
    ]


def analyze():
    response_results = []
    for trace in build_response_cases():
        response_results.append({
            "caseId": trace["caseId"],
            "inputs": trace,
            "policyA_semanticDecision": evaluate_response_race(
                trace, "A_NON_RETIRING", "SEMANTIC_DECISION"),
            "policyA_terminalLatch": evaluate_response_race(
                trace, "A_NON_RETIRING", "TERMINAL_LATCH"),
            "policyB_semanticDecision": evaluate_response_race(
                trace, "B_RETIRE_AT_RTO", "SEMANTIC_DECISION"),
            "policyB_terminalLatch": evaluate_response_race(
                trace, "B_RETIRE_AT_RTO", "TERMINAL_LATCH"),
        })
    finish_cases = [
        {"caseId": "durable_record_precedes_response_and_finish",
         "trace": {"probeRecordCommitMonoNs": 1, "probeResponseSendMonoNs": 2,
                   "clientResponseReceiveMonoNs": 3, "finishSendMonoNs": 4,
                   "finishReceiveMonoNs": 5, "finishDecisionMonoNs": 6}},
        {"caseId": "response_visible_before_record_commit_finish_race",
         "trace": {"probeRecordCommitMonoNs": 6, "probeResponseSendMonoNs": 1,
                   "clientResponseReceiveMonoNs": 2, "finishSendMonoNs": 3,
                   "finishReceiveMonoNs": 4, "finishDecisionMonoNs": 5}},
    ]
    for case in finish_cases:
        case["result"] = evaluate_finish_order(case["trace"])
    return {
        "study": "RDINP V3-B0 D11 response/terminal linearization race analysis",
        "version": "d11-linearization-race-analysis-v1",
        "status": "SYNTHETIC_CANDIDATE_ONLY_NOT_FROZEN",
        "qualificationClaim": False,
        "protocolDecisionFrozen": False,
        "scopeBoundary": [
            "Finite synthetic event schedules only; no sockets, concurrent threads, host scheduling, durable database, PCAP, or live network were tested.",
            "The input linearizationOrdinal stands for a candidate per-operation total-order tie break, not observed endpoint behavior.",
            "Policy A/B and semantic-decision/terminal-latch alternatives remain open and are not selected by this analysis.",
        ],
        "candidateInvariantsForReview": [
            "At most one response atomically latches a logical operation terminal; later valid responses are duplicate/late evidence only.",
            "A successful operation must linearize strictly before the immutable operation deadline; equality fails closed.",
            "If Policy B is selected, its RTO-retirement check must use the same registered linearization point and equality is retired.",
            "Persist or atomically record a PROBE result before emitting its response, so a causally later FINISH cannot observe a missing sample.",
            "FINISH and probe-state mutation require a serialized per-trial decision point or an equivalent transaction/unique constraint.",
        ],
        "openQuestions": [
            "Does the operation deadline govern semantic validation completion, atomic terminal latch, or both?",
            "Does response Rmax end at semantic validation or at the externally observable terminal latch?",
            "Are exact timestamp ties resolved by an explicit operation-local event ordinal under the latch lock?",
            "What durable transaction/commit ordering protects PROBE response emission versus concurrent FINISH evaluation?",
        ],
        "responseRaceCaseCount": len(response_results),
        "responseRaceCases": response_results,
        "serverFinishCausalCaseCount": len(finish_cases),
        "serverFinishCausalCases": finish_cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    result = analyze()
    result["analysisCodeSha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"],
                      "responseRaceCases": result["responseRaceCaseCount"],
                      "serverFinishCausalCases": result["serverFinishCausalCaseCount"],
                      "result": str(output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
