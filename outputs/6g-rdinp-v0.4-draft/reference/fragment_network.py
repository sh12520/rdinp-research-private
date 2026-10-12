"""Deterministic discrete-event fragment transport for RDINP proof recovery."""

from __future__ import annotations

import hashlib
import heapq
import itertools
import math
from dataclasses import dataclass, field
from typing import Any, Callable

from proof_timing import calculate_proof_timing


SUPPORTED_PATTERNS = {
    "clean", "data_loss_max", "ack_loss_max", "mixed_loss_max",
    "late_duplicate", "jitter_success", "breach_bplus1",
}


@dataclass(order=True)
class _Event:
    at_ms: int
    priority: int
    order: int
    action: Callable[[], None] = field(compare=False)


def _failure_kinds(pattern: str, bound: int) -> list[str]:
    if pattern in {"clean", "late_duplicate", "jitter_success"}:
        return []
    count = bound + 1 if pattern == "breach_bplus1" else bound
    if pattern == "data_loss_max":
        return ["DATA_LOSS"] * count
    if pattern == "ack_loss_max":
        return ["ACK_LOSS"] * count
    return ["DATA_LOSS" if index % 2 == 0 else "ACK_LOSS" for index in range(count)]


def simulate_fragment_transport(contract: dict[str, Any], pattern: str) -> dict[str, Any]:
    """Execute one stop-and-wait trajectory with a deadline guard.

    Completion events have priority over the deadline guard at the same timestamp,
    so the admitted deadline is a closed boundary. A timeout never manufactures a
    COMMIT or ABORT decision.
    """
    if pattern not in SUPPORTED_PATTERNS:
        raise ValueError(f"unsupported trajectory pattern: {pattern}")
    timing = calculate_proof_timing(contract)
    fragment_count = timing["proofFragments"]
    loss_bound = int(contract["boundedConsecutiveFragmentLoss"])
    retry_ms = int(contract["fragmentRetryIntervalMs"])
    max_rtt = int(contract["maxSuccessfulFragmentRoundTripMs"])
    epsilon = int(contract["clockErrorMs"])
    success_ms = max_rtt + 2 * epsilon
    if pattern == "jitter_success":
        success_ms = max(1, max_rtt - 1) + epsilon
    deadline_ms = int(contract["remainingDeadlineMs"])
    start_ms = int(contract["otherRecoveryPhasesBoundMs"]) + int(contract["certifiedEncodeMs"])
    post_ms = int(contract["maxReassemblyMs"]) + int(contract["certifiedVerifyMs"]) + int(contract["certifiedPersistMs"])

    queue: list[_Event] = []
    sequence = itertools.count()
    terminal: dict[str, Any] = {}
    received: set[int] = set()
    attempts = data_losses = ack_losses = duplicates = reorder_events = 0
    event_count = 0
    max_consecutive_failures = 0
    next_expected = 0

    def schedule(at_ms: int, priority: int, action: Callable[[], None]) -> None:
        heapq.heappush(queue, _Event(at_ms, priority, next(sequence), action))

    def terminate(status: str, at_ms: int, learn_writes: int) -> None:
        if terminal:
            return
        terminal.update(status=status, terminalAtMs=at_ms, learnWrites=learn_writes)

    def receive(fragment_index: int) -> None:
        nonlocal duplicates, reorder_events, next_expected
        if terminal:
            return
        if fragment_index in received:
            duplicates += 1
            reorder_events += 1
            return
        if fragment_index != next_expected:
            reorder_events += 1
        received.add(fragment_index)
        while next_expected in received:
            next_expected += 1

    def send_attempt(fragment_index: int, failure_index: int, now_ms: int) -> None:
        nonlocal attempts, data_losses, ack_losses, max_consecutive_failures
        if terminal:
            return
        attempts += 1
        failures = _failure_kinds(pattern, loss_bound)
        if failure_index < len(failures):
            kind = failures[failure_index]
            if kind == "DATA_LOSS":
                data_losses += 1
            else:
                ack_losses += 1
                arrival = now_ms + max(1, min(retry_ms - 1, math.ceil(success_ms / 2)))
                schedule(arrival, 1, lambda index=fragment_index: receive(index))

            def on_failure_timeout() -> None:
                nonlocal max_consecutive_failures
                realized = failure_index + 1
                max_consecutive_failures = max(max_consecutive_failures, realized)
                if realized > loss_bound:
                    terminate("ASSUMPTION_BOUND_EXCEEDED", now_ms + retry_ms, 0)
                else:
                    send_attempt(fragment_index, failure_index + 1, now_ms + retry_ms)

            schedule(now_ms + retry_ms, 3, on_failure_timeout)
            return

        data_at = now_ms + math.ceil(success_ms / 2)
        ack_at = now_ms + success_ms
        schedule(data_at, 1, lambda index=fragment_index: receive(index))

        def on_ack() -> None:
            if terminal:
                return
            if pattern == "late_duplicate" and fragment_index + 1 < fragment_count:
                duplicate_at = ack_at + math.ceil(success_ms / 2) + 1
                schedule(duplicate_at, 2, lambda index=fragment_index: receive(index))
            if fragment_index + 1 < fragment_count:
                send_attempt(fragment_index + 1, 0, ack_at)
            else:
                schedule(ack_at + post_ms, 0, lambda: terminate("LEARNED", ack_at + post_ms, 1))

        schedule(ack_at, 2, on_ack)

    schedule(deadline_ms, 9, lambda: terminate("DEADLINE_EXPIRED", deadline_ms, 0))
    schedule(start_ms, 2, lambda: send_attempt(0, 0, start_ms))
    while queue and not terminal:
        event = heapq.heappop(queue)
        event_count += 1
        event.action()

    in_contract = pattern != "breach_bplus1"
    trajectory_id = hashlib.sha256(
        (str(contract.get("proofBudgetDigest", "")) + "|" + pattern + "|" + str(deadline_ms)).encode("utf-8")
    ).hexdigest()[:24]
    return {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "FRAGMENT_TRANSPORT_TRACE",
        "trajectoryId": trajectory_id, "pattern": pattern,
        "inContract": in_contract, "status": terminal["status"],
        "terminalAtMs": terminal["terminalAtMs"], "deadlineMs": deadline_ms,
        "proofDeliveryBoundMs": timing["proofDeliveryBoundMs"],
        "totalRecoveryBoundMs": timing["totalRecoveryBoundMs"],
        "proofFragments": fragment_count, "uniqueFragments": len(received),
        "attempts": attempts, "dataLosses": data_losses, "ackLosses": ack_losses,
        "duplicatesIgnored": duplicates, "reorderEvents": reorder_events,
        "maxConsecutiveFailures": max_consecutive_failures,
        "eventCount": event_count, "learnWrites": terminal["learnWrites"],
        "decisionSemantics": "CERTIFICATE_VERIFIED" if terminal["status"] == "LEARNED" else "NO_DECISION_INFERRED",
    }
