#!/usr/bin/env python3
"""Finite synthetic model for PROBE commit/response/FINISH visibility races.

This enumerates topological schedules only. It does not run endpoint threads,
storage transactions, sockets, a server, or a network, and is not qualification
evidence.
"""
from __future__ import print_function

import argparse
import hashlib
import itertools
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-finish-visibility-interleaving-analysis-v1-20260924.json"

BASE_EDGES = (
    ("P_VALIDATE", "P_COMMIT"),
    ("P_RESPONSE_SEND", "C_RESPONSE_RECEIVE"),
    ("C_RESPONSE_RECEIVE", "C_FINISH_SEND"),
    ("C_FINISH_SEND", "S_FINISH_RECEIVE"),
    ("S_FINISH_RECEIVE", "S_FINISH_READ"),
    ("S_FINISH_READ", "S_FINISH_LATCH"),
)


def topological_orders(nodes, edges):
    outgoing = dict((node, set()) for node in nodes)
    indegree = dict((node, 0) for node in nodes)
    for before, after in edges:
        if after not in outgoing[before]:
            outgoing[before].add(after)
            indegree[after] += 1

    def visit(prefix, remaining, degree):
        if not remaining:
            yield tuple(prefix)
            return
        available = sorted(node for node in remaining if degree[node] == 0)
        for node in available:
            next_remaining = remaining - set((node,))
            next_degree = degree.copy()
            for successor in outgoing[node]:
                next_degree[successor] -= 1
            for order in visit(prefix + [node], next_remaining, next_degree):
                yield order

    for order in visit([], set(nodes), indegree):
        yield order


def evaluate_scenario(name, response_order, visibility_model):
    nodes = ["P_VALIDATE", "P_COMMIT", "P_RESPONSE_SEND",
             "C_RESPONSE_RECEIVE", "C_FINISH_SEND", "S_FINISH_RECEIVE",
             "S_FINISH_READ", "S_FINISH_LATCH"]
    edges = list(BASE_EDGES)
    if response_order == "COMMIT_BEFORE_SEND":
        edges.append(("P_COMMIT", "P_RESPONSE_SEND"))
    elif response_order == "SEND_BEFORE_COMMIT":
        edges.append(("P_RESPONSE_SEND", "P_COMMIT"))
    else:
        raise ValueError("unknown response ordering")

    if visibility_model == "LINEARIZABLE_COMMIT":
        visible_event = "P_COMMIT"
    elif visibility_model == "EVENTUAL_REPLICA":
        nodes.append("REPLICA_VISIBLE")
        edges.append(("P_COMMIT", "REPLICA_VISIBLE"))
        visible_event = "REPLICA_VISIBLE"
    else:
        raise ValueError("unknown visibility model")

    schedules = 0
    acknowledged_but_missing = 0
    accepted_without_visible_commit = 0
    for order in topological_orders(nodes, edges):
        schedules += 1
        position = dict((event, index) for index, event in enumerate(order))
        acknowledged = position["P_RESPONSE_SEND"] < position["C_RESPONSE_RECEIVE"]
        state_visible = position[visible_event] < position["S_FINISH_READ"]
        accepted = state_visible
        if acknowledged and not state_visible:
            acknowledged_but_missing += 1
        if accepted and not state_visible:
            accepted_without_visible_commit += 1

    if schedules == 0:
        raise ValueError("scenario has no legal interleaving")
    return {
        "scenarioId": name,
        "responseOrdering": response_order,
        "finishReadVisibility": visibility_model,
        "legalScheduleCount": schedules,
        "acknowledgedProbeMissingAtFinishReadSchedules": acknowledged_but_missing,
        "acceptedWithoutVisibleProbeCommitSchedules": accepted_without_visible_commit,
        "syntheticInvariantPass": accepted_without_visible_commit == 0,
    }


def analyze():
    scenarios = [
        evaluate_scenario("unsafe_send_then_commit_linearizable",
                          "SEND_BEFORE_COMMIT", "LINEARIZABLE_COMMIT"),
        evaluate_scenario("commit_before_send_linearizable",
                          "COMMIT_BEFORE_SEND", "LINEARIZABLE_COMMIT"),
        evaluate_scenario("commit_before_send_eventual_replica",
                          "COMMIT_BEFORE_SEND", "EVENTUAL_REPLICA"),
    ]
    return {
        "study": "RDINP V3-B0 synthetic PROBE/FINISH visibility interleavings",
        "evidenceClass": "SYNTHETIC_FINITE_EVENT_MODEL_NOT_ENDPOINT_OR_HOST_QUALIFICATION",
        "model": {
            "events": ["P_VALIDATE", "P_COMMIT", "P_RESPONSE_SEND",
                       "C_RESPONSE_RECEIVE", "C_FINISH_SEND",
                       "S_FINISH_RECEIVE", "S_FINISH_READ", "S_FINISH_LATCH",
                       "REPLICA_VISIBLE"],
            "expectedProbeCount": 1,
            "finishAcceptsOnlyIfExpectedProbeIsVisibleAtRead": True,
            "terminalLatchFollowsFinishRead": True,
        },
        "scenarios": scenarios,
        "conclusion": {
            "commitBeforeResponseSendEliminatesSendBeforeCommitFalseReject":
                scenarios[1]["acknowledgedProbeMissingAtFinishReadSchedules"] == 0,
            "linearizableFinishReadRequiredForCausalVisibility":
                scenarios[1]["acknowledgedProbeMissingAtFinishReadSchedules"] == 0,
            "eventualReplicaCanStillReadStaleState":
                scenarios[2]["acknowledgedProbeMissingAtFinishReadSchedules"] > 0,
            "researchDecision": "OPEN_D11_AND_SERVER_STORAGE_CONTRACT",
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = analyze()
    source = Path(__file__).read_bytes()
    result["analysisCodeSha256"] = hashlib.sha256(source).hexdigest()
    result["scheduleEnumerator"] = "exhaustive deterministic topological-order enumeration"
    result["outputFile"] = args.output.name
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
