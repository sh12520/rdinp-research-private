"""Paired event simulator for concurrent negotiation and bounded resource change."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, Optional


METHOD_MESSAGE = "constructed-message-one-shot"
METHOD_TIMEOUT = "constructed-fixed-timeout"
METHOD_NO_PENDING = "RDINP-without-REVOKE_PENDING"
METHOD_FULL = "RDINP-V0.4-full"
METHODS = (METHOD_MESSAGE, METHOD_TIMEOUT, METHOD_NO_PENDING, METHOD_FULL)
RESOURCE_METHODS = {METHOD_NO_PENDING, METHOD_FULL}

OBSERVED_CAPACITY = 100
MAX_DECLARED_DROP = 25
CAPACITY_LOWER_BOUND = OBSERVED_CAPACITY - MAX_DECLARED_DROP
MAX_ATTEMPTS = 3
RETRY_INTERVAL_MS = 20
MAX_ONE_WAY_DELAY_MS = 25
PROCESSING_MS = 5
DEADLINE_BUDGET_MS = 320
FRAME_BYTES = {"PROPOSE": 820, "OFFER": 930, "COMMIT": 710, "ACK": 660}


@dataclass(frozen=True)
class MessageTape:
    losses: tuple[float, float, float]
    delays_ms: tuple[int, int, int]


@dataclass(frozen=True)
class RequestTape:
    request_id: str
    arrival_ms: int
    demand: int
    messages: Dict[str, MessageTape]


@dataclass(frozen=True)
class ScenarioTape:
    change_draw: float
    change_at_ms: int
    actual_drop: int
    requests: tuple[RequestTape, ...]


@dataclass(frozen=True)
class Delivery:
    delivered: bool
    elapsed_ms: int
    attempts: int


def make_scenario_tape(seed: int, concurrency: int) -> ScenarioTape:
    if concurrency <= 0:
        raise ValueError("concurrency must be positive")
    rng = random.Random(seed)
    requests = []
    for index in range(concurrency):
        messages = {}
        for name in FRAME_BYTES:
            messages[name] = MessageTape(
                losses=tuple(rng.random() for _ in range(MAX_ATTEMPTS)),
                delays_ms=tuple(rng.randint(5, MAX_ONE_WAY_DELAY_MS) for _ in range(MAX_ATTEMPTS)),
            )
        requests.append(
            RequestTape(
                request_id=f"n-{index:02d}",
                arrival_ms=rng.randint(0, 80),
                demand=rng.randint(10, 30),
                messages=messages,
            )
        )
    return ScenarioTape(
        change_draw=rng.random(),
        change_at_ms=rng.randint(45, 75),
        actual_drop=rng.randint(5, MAX_DECLARED_DROP),
        requests=tuple(requests),
    )


def deliver(tape: MessageTape, loss_probability: float, attempts: int) -> Delivery:
    for index in range(attempts):
        if tape.losses[index] >= loss_probability:
            return Delivery(True, index * RETRY_INTERVAL_MS + tape.delays_ms[index], index + 1)
    return Delivery(False, attempts * RETRY_INTERVAL_MS, attempts)


def percentile95(values: list[int]) -> float:
    if not values:
        return math.nan
    ordered = sorted(values)
    return float(ordered[math.ceil(0.95 * len(ordered)) - 1])


def _request_schedule(request: RequestTape, loss_probability: float, attempts: int) -> dict:
    propose = deliver(request.messages["PROPOSE"], loss_probability, attempts)
    deadline = request.arrival_ms + DEADLINE_BUDGET_MS
    if not propose.delivered:
        return {"propose": propose, "deadline": deadline}
    propose_at = request.arrival_ms + propose.elapsed_ms
    offer = deliver(request.messages["OFFER"], loss_probability, attempts)
    offer_at = propose_at + PROCESSING_MS + offer.elapsed_ms
    if not offer.delivered:
        return {"propose": propose, "proposeAt": propose_at, "offer": offer, "deadline": deadline}
    commit_signed_at = offer_at + PROCESSING_MS
    commit = deliver(request.messages["COMMIT"], loss_probability, attempts)
    commit_at = commit_signed_at + commit.elapsed_ms
    if not commit.delivered:
        return {
            "propose": propose, "proposeAt": propose_at, "offer": offer,
            "offerAt": offer_at, "commitSignedAt": commit_signed_at,
            "commit": commit, "deadline": deadline,
        }
    ack = deliver(request.messages["ACK"], loss_probability, attempts)
    ack_at = commit_at + PROCESSING_MS + ack.elapsed_ms
    return {
        "propose": propose, "proposeAt": propose_at, "offer": offer,
        "offerAt": offer_at, "commitSignedAt": commit_signed_at,
        "commit": commit, "commitAt": commit_at, "ack": ack,
        "ackAt": ack_at, "deadline": deadline,
    }


def run_scenario(
    *,
    method: str,
    concurrency: int,
    change_probability: float,
    loss_probability: float,
    seed: int,
    tape: Optional[ScenarioTape] = None,
) -> dict:
    if method not in METHODS:
        raise ValueError(f"unknown method: {method}")
    if not 0 <= change_probability <= 1 or not 0 <= loss_probability <= 1:
        raise ValueError("probabilities must be in [0,1]")
    tape = tape or make_scenario_tape(seed, concurrency)
    if len(tape.requests) != concurrency:
        raise ValueError("tape concurrency mismatch")
    resource_aware = method in RESOURCE_METHODS
    attempts = 1 if method == METHOD_MESSAGE else MAX_ATTEMPTS
    changed = tape.change_draw < change_probability
    final_capacity = OBSERVED_CAPACITY - tape.actual_drop if changed else OBSERVED_CAPACITY
    schedules = {
        request.request_id: _request_schedule(request, loss_probability, attempts)
        for request in tape.requests
    }
    requests = {request.request_id: request for request in tape.requests}
    states = {
        request.request_id: {
            "offered": False, "state": "NEW", "reserveStart": None,
            "committed": False, "confirmed": False, "commitRejected": False,
        }
        for request in tape.requests
    }

    events = []
    for request in tape.requests:
        schedule = schedules[request.request_id]
        if "proposeAt" in schedule:
            events.append((schedule["proposeAt"], 1, "PROPOSE", request.request_id))
        if "commitAt" in schedule:
            events.append((schedule["commitAt"], 2, "COMMIT", request.request_id))
        events.append((schedule["deadline"], 3, "EXPIRE", request.request_id))
    if changed:
        events.append((tape.change_at_ms, 0, "CHANGE", ""))
    events.sort()

    committed = 0
    tentative = 0
    maximum_protected_allocation = 0
    capacity_violation = 0
    oversell_commit_count = 0
    stale_offer_count = 0
    rejected_resource_count = 0
    in_flight_race_n = 0
    in_flight_preserved_n = 0
    tentative_hold_unit_ms = 0
    pending_hold_unit_ms = 0
    pending_amount = 0
    last_time = 0
    actual_capacity = OBSERVED_CAPACITY
    trace = []

    for at, _, event, request_id in events:
        tentative_hold_unit_ms += tentative * max(0, at - last_time)
        pending_hold_unit_ms += pending_amount * max(0, at - last_time)
        last_time = at
        if event == "CHANGE":
            actual_capacity = final_capacity
            trace.append({"event": "RESOURCE_CHANGE", "atMs": at, "capacity": actual_capacity})
            if method == METHOD_NO_PENDING:
                for rid, state in states.items():
                    if state["state"] == "RESERVED":
                        tentative -= requests[rid].demand
                        state["state"] = "REVOKED_RELEASED"
                        trace.append({"event": "IMMEDIATE_RELEASE", "atMs": at, "requestId": rid})
            elif method == METHOD_FULL:
                for rid, state in states.items():
                    if state["state"] == "RESERVED":
                        state["state"] = "REVOKE_PENDING"
                        pending_amount += requests[rid].demand
                        trace.append({"event": "REVOKE_PENDING", "atMs": at, "requestId": rid})
            if committed > actual_capacity:
                capacity_violation = 1
            continue

        request = requests[request_id]
        schedule = schedules[request_id]
        state = states[request_id]
        if event == "PROPOSE":
            if resource_aware:
                available = CAPACITY_LOWER_BOUND - committed - tentative
            else:
                available = actual_capacity - committed
            if request.demand <= available:
                state["offered"] = True
                state["state"] = "RESERVED" if resource_aware else "OFFERED"
                if resource_aware:
                    tentative += request.demand
                    state["reserveStart"] = at
                trace.append({"event": "OFFERED", "atMs": at, "requestId": request_id, "demand": request.demand})
            else:
                state["state"] = "REJECTED_RESOURCE"
                rejected_resource_count += 1
            maximum_protected_allocation = max(maximum_protected_allocation, committed + tentative)

        elif event == "COMMIT" and state["offered"]:
            race = bool(
                changed
                and schedule["commitSignedAt"] < tape.change_at_ms < schedule["commitAt"]
            )
            if race:
                in_flight_race_n += 1
            if resource_aware:
                if state["state"] in {"RESERVED", "REVOKE_PENDING"}:
                    if state["state"] == "REVOKE_PENDING":
                        pending_amount -= request.demand
                    tentative -= request.demand
                    committed += request.demand
                    state["committed"] = True
                    state["state"] = "CONFIRMED"
                    if race:
                        in_flight_preserved_n += 1
                else:
                    state["commitRejected"] = True
                    state["state"] = "REJECTED_COMMIT"
            else:
                if changed and schedule["proposeAt"] < tape.change_at_ms:
                    stale_offer_count += 1
                committed += request.demand
                state["committed"] = True
                state["state"] = "CONFIRMED"
                if race:
                    in_flight_preserved_n += 1
            if committed > actual_capacity:
                capacity_violation = 1
                oversell_commit_count += 1
            maximum_protected_allocation = max(maximum_protected_allocation, committed + tentative)
            ack = schedule.get("ack")
            if ack and ack.delivered and schedule["ackAt"] <= schedule["deadline"]:
                state["confirmed"] = state["committed"]
            trace.append({"event": state["state"], "atMs": at, "requestId": request_id})

        elif event == "EXPIRE" and state["state"] in {"RESERVED", "REVOKE_PENDING"}:
            if state["state"] == "REVOKE_PENDING":
                pending_amount -= request.demand
            tentative -= request.demand
            state["state"] = "EXPIRED"
            trace.append({"event": "RESERVATION_EXPIRED", "atMs": at, "requestId": request_id})

    transmissions = 0
    wire_bytes = 0
    logical_messages = 0
    latencies = []
    for request in tape.requests:
        schedule = schedules[request.request_id]
        transmissions += schedule["propose"].attempts
        wire_bytes += schedule["propose"].attempts * FRAME_BYTES["PROPOSE"]
        logical_messages += 1
        state = states[request.request_id]
        if state["offered"]:
            offer = schedule.get("offer")
            if offer:
                transmissions += offer.attempts
                wire_bytes += offer.attempts * FRAME_BYTES["OFFER"]
                logical_messages += 1
            if offer and offer.delivered:
                commit_delivery = schedule["commit"]
                transmissions += commit_delivery.attempts
                wire_bytes += commit_delivery.attempts * FRAME_BYTES["COMMIT"]
                logical_messages += 1
                if commit_delivery.delivered:
                    ack = schedule["ack"]
                    transmissions += ack.attempts
                    wire_bytes += ack.attempts * FRAME_BYTES["ACK"]
                    logical_messages += 1
        if state["confirmed"]:
            latencies.append(int(schedule["ackAt"] - request.arrival_ms))

    confirmed_count = sum(int(state["confirmed"]) for state in states.values())
    committed_count = sum(int(state["committed"]) for state in states.values())
    final_feasible_utilization = min(committed, final_capacity) / final_capacity
    safe_utilization = committed / final_capacity if not capacity_violation else 0.0
    result = {
        "seed": seed,
        "method": method,
        "concurrency": concurrency,
        "changeProbability": change_probability,
        "lossProbability": loss_probability,
        "changed": int(changed),
        "changeAtMs": tape.change_at_ms if changed else "",
        "actualDrop": tape.actual_drop if changed else 0,
        "finalCapacity": final_capacity,
        "capacityLowerBound": CAPACITY_LOWER_BOUND,
        "committedAmount": committed,
        "committedCount": committed_count,
        "confirmedCount": confirmed_count,
        "capacityViolation": capacity_violation,
        "oversellCommitCount": oversell_commit_count,
        "staleOfferCommitCount": stale_offer_count,
        "rejectedResourceCount": rejected_resource_count,
        "rejectedInFlightCount": sum(int(state["commitRejected"]) for state in states.values()),
        "inFlightRaceN": in_flight_race_n,
        "inFlightPreservedN": in_flight_preserved_n,
        "inFlightPreservationRate": (
            in_flight_preserved_n / in_flight_race_n if in_flight_race_n else ""
        ),
        "tentativeHoldUnitMs": tentative_hold_unit_ms,
        "pendingHoldUnitMs": pending_hold_unit_ms,
        "maximumProtectedAllocation": maximum_protected_allocation,
        "lowerBoundViolated": int(resource_aware and maximum_protected_allocation > CAPACITY_LOWER_BOUND),
        "feasibleUtilization": final_feasible_utilization,
        "safeUtilization": safe_utilization,
        "meanConfirmedLatencyMs": statistics_mean(latencies),
        "p95ConfirmedLatencyMs": percentile95(latencies),
        "logicalMessages": logical_messages,
        "physicalTransmissions": transmissions,
        "wireBytes": wire_bytes,
        "trace": trace,
    }
    return result


def statistics_mean(values: list[int]) -> float:
    return sum(values) / len(values) if values else math.nan
