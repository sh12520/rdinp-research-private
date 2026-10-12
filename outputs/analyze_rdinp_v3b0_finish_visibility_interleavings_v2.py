#!/usr/bin/env python3
"""Synthetic exhaustive 2-PROBE FINISH visibility schedule model.

No endpoint, thread, storage transaction, socket, network, or qualification run
is performed. FINISH's read is treated as the candidate decision snapshot;
whether a production terminal latch is serialized with that snapshot remains
an unresolved implementation contract.
"""
from __future__ import print_function

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json"
PROBE_COUNT = 2


def _orders(nodes, edges):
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
            next_degree = degree.copy()
            for successor in outgoing[node]:
                next_degree[successor] -= 1
            for order in visit(prefix + [node], remaining - set((node,)), next_degree):
                yield order

    for order in visit([], set(nodes), indegree):
        yield order


def evaluate(response_order, visibility):
    nodes = ["F_FINISH_SEND", "F_FINISH_RECEIVE", "F_STATE_READ", "F_TERMINAL_LATCH"]
    edges = [("F_FINISH_SEND", "F_FINISH_RECEIVE"),
             ("F_FINISH_RECEIVE", "F_STATE_READ"),
             ("F_STATE_READ", "F_TERMINAL_LATCH")]
    for index in range(1, PROBE_COUNT + 1):
        validate = "P%d_VALIDATE" % index
        commit = "P%d_COMMIT" % index
        send = "P%d_RESPONSE_SEND" % index
        receive = "C%d_RESPONSE_RECEIVE" % index
        nodes.extend((validate, commit, send, receive))
        edges.append((validate, commit))
        edges.append((send, receive))
        edges.append((receive, "F_FINISH_SEND"))
        if response_order == "COMMIT_BEFORE_SEND":
            edges.append((commit, send))
        elif response_order == "SEND_BEFORE_COMMIT":
            edges.append((send, commit))
        else:
            raise ValueError("unknown response order")
        if visibility == "LINEARIZABLE":
            pass
        elif visibility == "EVENTUAL_REPLICA":
            replica = "P%d_REPLICA_VISIBLE" % index
            nodes.append(replica)
            edges.append((commit, replica))
        else:
            raise ValueError("unknown visibility model")

    orders = 0
    visibility_histogram = dict((str(count), 0) for count in range(PROBE_COUNT + 1))
    acknowledged_but_incomplete = 0
    read_to_latch_visibility_change = 0
    accepted_at_read_without_all_visible = 0
    for order in _orders(nodes, edges):
        orders += 1
        pos = dict((event, index) for index, event in enumerate(order))
        visible_at_read = 0
        visible_at_latch = 0
        for index in range(1, PROBE_COUNT + 1):
            commit = "P%d_COMMIT" % index
            visible = commit if visibility == "LINEARIZABLE" else "P%d_REPLICA_VISIBLE" % index
            if pos[visible] < pos["F_STATE_READ"]:
                visible_at_read += 1
            if pos[visible] < pos["F_TERMINAL_LATCH"]:
                visible_at_latch += 1
        visibility_histogram[str(visible_at_read)] += 1
        if visible_at_read < PROBE_COUNT:
            acknowledged_but_incomplete += 1
        accepted_at_read = visible_at_read == PROBE_COUNT
        if accepted_at_read and visible_at_read != PROBE_COUNT:
            accepted_at_read_without_all_visible += 1
        if visible_at_read != visible_at_latch:
            read_to_latch_visibility_change += 1

    return {
        "responseOrdering": response_order,
        "finishVisibility": visibility,
        "legalScheduleCount": orders,
        "visibleProbeCountAtFinishReadHistogram": visibility_histogram,
        "acknowledgedButIncompleteAtFinishReadSchedules": acknowledged_but_incomplete,
        "readToLatchVisibilityChangeSchedules": read_to_latch_visibility_change,
        "acceptedAtReadWithoutAllExpectedSamples": accepted_at_read_without_all_visible,
    }


def analyze():
    cases = [
        evaluate("SEND_BEFORE_COMMIT", "LINEARIZABLE"),
        evaluate("COMMIT_BEFORE_SEND", "LINEARIZABLE"),
        evaluate("COMMIT_BEFORE_SEND", "EVENTUAL_REPLICA"),
    ]
    unsafe, safe, stale = cases
    return {
        "study": "RDINP V3-B0 two-PROBE FINISH visibility interleavings",
        "evidenceClass": "SYNTHETIC_FINITE_EVENT_MODEL_NOT_ENDPOINT_OR_HOST_QUALIFICATION",
        "expectedProbeCount": PROBE_COUNT,
        "finishDecisionSnapshot": "F_STATE_READ",
        "cases": cases,
        "conclusion": {
            "responseBeforeCommitCanCauseFalseReject":
                unsafe["acknowledgedButIncompleteAtFinishReadSchedules"] > 0,
            "commitBeforeSendAndLinearizableReadHasNoMissingAcknowledgedProbe":
                safe["acknowledgedButIncompleteAtFinishReadSchedules"] == 0,
            "eventualReplicaCanMissOneOrMoreAcknowledgedProbes":
                stale["acknowledgedButIncompleteAtFinishReadSchedules"] > 0,
            "terminalSnapshotSerializationStillUnproven": True,
            "decision": "OPEN_D11_AND_STORAGE_VISIBILITY_CONTRACT",
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = analyze()
    result["analysisCodeSha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result["outputFile"] = args.output.name
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
