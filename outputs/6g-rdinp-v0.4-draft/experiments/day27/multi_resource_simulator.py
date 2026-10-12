"""Paired simulator for multi-resource bundle reservation mechanisms."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, Optional


METHOD_EAGER = "per-resource-eager-commit"
METHOD_UNORDERED = "unordered-hold-and-wait"
METHOD_ORDERED = "ordered-hold-and-wait"
METHOD_ATOMIC = "RDINP-atomic-vector"
METHODS = (METHOD_EAGER, METHOD_UNORDERED, METHOD_ORDERED, METHOD_ATOMIC)
CAPACITY = 100
MAX_ATTEMPTS = 3
DEADLINE_ROUNDS = 12


@dataclass(frozen=True)
class RequestTape:
    request_id: str
    arrival_round: int
    demands: tuple[int, ...]
    acquisition_order: tuple[int, ...]
    propose_draws: tuple[float, ...]
    commit_draws: tuple[float, ...]


@dataclass(frozen=True)
class ScenarioTape:
    dimensions: int
    requests: tuple[RequestTape, ...]


def make_scenario_tape(seed: int, concurrency: int, dimensions: int) -> ScenarioTape:
    if concurrency <= 0 or dimensions not in {2, 3}:
        raise ValueError("concurrency must be positive and dimensions must be 2 or 3")
    rng = random.Random(seed * 101 + concurrency * 17 + dimensions)
    requests = []
    for index in range(concurrency):
        order = list(range(dimensions))
        rng.shuffle(order)
        requests.append(RequestTape(
            request_id=f"n-{index:02d}",
            arrival_round=rng.randint(0, 2),
            demands=tuple(rng.randint(28, 62) for _ in range(dimensions)),
            acquisition_order=tuple(order),
            propose_draws=tuple(rng.random() for _ in range(MAX_ATTEMPTS)),
            commit_draws=tuple(rng.random() for _ in range(MAX_ATTEMPTS)),
        ))
    return ScenarioTape(dimensions=dimensions, requests=tuple(requests))


def delivered(draws: tuple[float, ...], loss_probability: float) -> tuple[bool, int]:
    for index, draw in enumerate(draws):
        if draw >= loss_probability:
            return True, index + 1
    return False, MAX_ATTEMPTS


def has_cycle(edges: Dict[str, set[str]]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        if any(visit(other) for other in edges.get(node, set())):
            return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(visit(node) for node in edges)


def run_scenario(
    *,
    method: str,
    concurrency: int,
    dimensions: int,
    loss_probability: float,
    seed: int,
    tape: Optional[ScenarioTape] = None,
) -> dict:
    if method not in METHODS or not 0 <= loss_probability <= 1:
        raise ValueError("invalid method or loss probability")
    tape = tape or make_scenario_tape(seed, concurrency, dimensions)
    if tape.dimensions != dimensions or len(tape.requests) != concurrency:
        raise ValueError("tape mismatch")

    committed = [0] * dimensions
    tentative = [0] * dimensions
    states: dict[str, dict] = {}
    transmissions = 0
    trace = []
    for request in tape.requests:
        propose_ok, propose_attempts = delivered(request.propose_draws, loss_probability)
        commit_ok, commit_attempts = delivered(request.commit_draws, loss_probability)
        transmissions += propose_attempts
        states[request.request_id] = {
            "state": "NOT_ARRIVED", "held": set(), "committedDims": set(),
            "next": 0, "proposeOk": propose_ok, "commitOk": commit_ok,
            "commitAttempts": commit_attempts, "completed": False,
        }

    deadlock_detected = False
    partial_hold_unit_rounds = 0
    tentative_hold_unit_rounds = 0
    max_partial_holders = 0
    scalar_violation = False

    for round_no in range(DEADLINE_ROUNDS + 1):
        tentative_hold_unit_rounds += sum(
            sum(tape.requests[int(rid.split("-")[1])].demands[d] for d in state["held"])
            for rid, state in states.items() if not state["completed"]
        )
        partial_hold_unit_rounds += sum(
            sum(tape.requests[int(rid.split("-")[1])].demands[d] for d in state["held"])
            for rid, state in states.items()
            if not state["completed"] and 0 < len(state["held"]) < dimensions
        )
        max_partial_holders = max(max_partial_holders, sum(
            0 < len(state["held"]) < dimensions and not state["completed"] for state in states.values()
        ))

        for request in tape.requests:
            state = states[request.request_id]
            if round_no < request.arrival_round or state["state"] not in {"NOT_ARRIVED", "ACQUIRING", "READY"}:
                continue
            if state["state"] == "NOT_ARRIVED":
                if not state["proposeOk"]:
                    state["state"] = "REJECTED_NETWORK"
                    continue
                state["state"] = "ACQUIRING"

            if method == METHOD_ATOMIC and state["state"] == "ACQUIRING":
                feasible = all(committed[d] + tentative[d] + request.demands[d] <= CAPACITY for d in range(dimensions))
                if feasible:
                    for d in range(dimensions):
                        tentative[d] += request.demands[d]
                        state["held"].add(d)
                    state["state"] = "READY"
                    trace.append({"round": round_no, "event": "ATOMIC_VECTOR_RESERVED", "requestId": request.request_id})
                else:
                    state["state"] = "REJECTED_RESOURCE"

            elif method != METHOD_ATOMIC and state["state"] == "ACQUIRING":
                order = tuple(range(dimensions)) if method == METHOD_ORDERED else request.acquisition_order
                if state["next"] < dimensions:
                    d = order[state["next"]]
                    if committed[d] + tentative[d] + request.demands[d] <= CAPACITY:
                        if method == METHOD_EAGER:
                            committed[d] += request.demands[d]
                            state["committedDims"].add(d)
                        else:
                            tentative[d] += request.demands[d]
                            state["held"].add(d)
                        state["next"] += 1
                        trace.append({"round": round_no, "event": "DIMENSION_ACQUIRED", "requestId": request.request_id, "dimension": d})
                    if state["next"] == dimensions:
                        state["state"] = "READY"

            if state["state"] == "READY":
                transmissions += state["commitAttempts"]
                if state["commitOk"]:
                    if method != METHOD_EAGER:
                        for d in tuple(state["held"]):
                            tentative[d] -= request.demands[d]
                            committed[d] += request.demands[d]
                            state["committedDims"].add(d)
                        state["held"].clear()
                    state["state"] = "BUNDLE_COMMITTED"
                    state["completed"] = True
                    trace.append({"round": round_no, "event": "BUNDLE_COMMITTED", "requestId": request.request_id})
                else:
                    state["state"] = "WAIT_DEADLINE"

        owners: dict[int, set[str]] = {d: set() for d in range(dimensions)}
        for rid, state in states.items():
            for d in state["held"]:
                owners[d].add(rid)
        edges: Dict[str, set[str]] = {}
        for request in tape.requests:
            state = states[request.request_id]
            if state["state"] != "ACQUIRING" or method in {METHOD_ATOMIC, METHOD_EAGER}:
                continue
            order = tuple(range(dimensions)) if method == METHOD_ORDERED else request.acquisition_order
            d = order[state["next"]]
            if committed[d] + tentative[d] + request.demands[d] > CAPACITY:
                blockers = owners[d] - {request.request_id}
                if blockers:
                    edges.setdefault(request.request_id, set()).update(blockers)
        if has_cycle(edges):
            deadlock_detected = True
        scalar_violation = scalar_violation or any(value > CAPACITY for value in committed) or any(
            committed[d] + tentative[d] > CAPACITY for d in range(dimensions)
        )

    for request in tape.requests:
        state = states[request.request_id]
        if state["completed"]:
            continue
        if method != METHOD_EAGER:
            for d in tuple(state["held"]):
                tentative[d] -= request.demands[d]
            state["held"].clear()
        state["state"] = "EXPIRED" if state["state"] not in {"REJECTED_NETWORK", "REJECTED_RESOURCE"} else state["state"]

    partial_commit_requests = 0
    terminal_all_or_nothing = True
    for request in tape.requests:
        state = states[request.request_id]
        committed_n = len(state["committedDims"])
        if 0 < committed_n < dimensions:
            partial_commit_requests += 1
            terminal_all_or_nothing = False
        if state["held"]:
            terminal_all_or_nothing = False

    completed = sum(state["completed"] for state in states.values())
    rejected_or_expired = concurrency - completed
    mean_utilization = sum(value / CAPACITY for value in committed) / dimensions
    return {
        "seed": seed,
        "method": method,
        "concurrency": concurrency,
        "dimensions": dimensions,
        "lossProbability": loss_probability,
        "completedBundles": completed,
        "rejectedOrExpiredBundles": rejected_or_expired,
        "bundleCompletionRate": completed / concurrency,
        "bundleAtomicityViolation": int(partial_commit_requests > 0),
        "partialCommitRequestCount": partial_commit_requests,
        "deadlockDetected": int(deadlock_detected),
        "scalarCapacityViolation": int(scalar_violation),
        "terminalAllOrNothing": int(terminal_all_or_nothing),
        "partialHoldUnitRounds": partial_hold_unit_rounds,
        "tentativeHoldUnitRounds": tentative_hold_unit_rounds,
        "maxPartialHolders": max_partial_holders,
        "meanResourceUtilization": mean_utilization,
        "physicalTransmissions": transmissions,
        "committedVector": committed,
        "tentativeVector": tentative,
        "trace": trace,
    }
