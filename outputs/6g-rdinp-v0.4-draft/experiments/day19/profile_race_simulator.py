"""Paired virtual-time simulator for Profile-revocation/COMMIT races.

The simulator isolates the protocol mechanism introduced in RDINP V0.4.  It
does not claim to implement normative A2A behaviour: the two Internet-style
baselines are deliberately constructed request/response mechanisms.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional


METHOD_A2A = "A2A-style-one-shot"
METHOD_RETRY = "timeout-retry"
METHOD_NO_PENDING = "RDINP-without-REVOKE_PENDING"
METHOD_FULL = "RDINP-V0.4-full"
METHODS = [METHOD_A2A, METHOD_RETRY, METHOD_NO_PENDING, METHOD_FULL]

CAPACITY = 100
MAX_ATTEMPTS = 3
RETRY_INTERVAL_MS = 20
MAX_ONE_WAY_DELAY_MS = 25
CLIENT_PROCESSING_MS = 5
DECLARED_BOUND_MS = 4 * ((MAX_ATTEMPTS - 1) * RETRY_INTERVAL_MS + MAX_ONE_WAY_DELAY_MS) + CLIENT_PROCESSING_MS
FRAME_BYTES = {"PROPOSE": 820, "OFFER": 930, "COMMIT": 710, "ACK": 660}
CONTROL_BYTES = 2200  # PROFILE_REVOKE + replacement PROFILE_UPDATE


@dataclass(frozen=True)
class MessageTape:
    losses: tuple[float, float, float]
    delays_ms: tuple[int, int, int]


@dataclass(frozen=True)
class TrialTape:
    primary_demand: int
    competitor_demand: int
    revoke_draw: float
    messages: Dict[str, MessageTape]


@dataclass(frozen=True)
class Delivery:
    delivered: bool
    elapsed_ms: int
    attempts: int


def make_trial_tape(seed: int) -> TrialTape:
    """Create method-independent randomness so all four methods are paired."""
    rng = random.Random(seed)
    messages: Dict[str, MessageTape] = {}
    for name in FRAME_BYTES:
        messages[name] = MessageTape(
            losses=tuple(rng.random() for _ in range(MAX_ATTEMPTS)),
            delays_ms=tuple(rng.randint(5, MAX_ONE_WAY_DELAY_MS) for _ in range(MAX_ATTEMPTS)),
        )
    return TrialTape(
        primary_demand=rng.randint(45, 70),
        competitor_demand=rng.randint(35, 60),
        revoke_draw=rng.random(),
        messages=messages,
    )


def deliver(tape: MessageTape, loss_probability: float, attempts: int) -> Delivery:
    for index in range(attempts):
        if tape.losses[index] >= loss_probability:
            return Delivery(
                delivered=True,
                elapsed_ms=index * RETRY_INTERVAL_MS + tape.delays_ms[index],
                attempts=index + 1,
            )
    return Delivery(
        delivered=False,
        elapsed_ms=attempts * RETRY_INTERVAL_MS,
        attempts=attempts,
    )


def run_trial(
    *,
    method: str,
    seed: int,
    loss_probability: float,
    revoke_probability: float,
    deadline_ms: int,
    tape: Optional[TrialTape] = None,
) -> dict:
    if method not in METHODS:
        raise ValueError(f"unknown method: {method}")
    tape = tape or make_trial_tape(seed)
    resource_aware = method in {METHOD_NO_PENDING, METHOD_FULL}
    pending_protected = method == METHOD_FULL
    attempts = 1 if method == METHOD_A2A else MAX_ATTEMPTS

    base = {
        "seed": seed,
        "method": method,
        "lossProbability": loss_probability,
        "revokeProbability": revoke_probability,
        "deadlineMs": deadline_ms,
        "primaryDemand": tape.primary_demand,
        "competitorDemand": tape.competitor_demand,
        "declaredBoundMs": DECLARED_BOUND_MS,
    }
    physical_tx = 0
    wire_bytes = 0
    logical_messages = 0
    current = 0
    trace: List[dict] = []
    assumption_violated = False

    def send(name: str) -> Delivery:
        nonlocal current, physical_tx, wire_bytes, logical_messages
        result = deliver(tape.messages[name], loss_probability, attempts)
        logical_messages += 1
        physical_tx += result.attempts
        wire_bytes += result.attempts * FRAME_BYTES[name]
        trace.append(
            {
                "event": "DELIVERY",
                "messageType": name,
                "startMs": current,
                "endMs": current + result.elapsed_ms,
                "attempts": result.attempts,
                "delivered": result.delivered,
            }
        )
        current += result.elapsed_ms
        return result

    # Deterministic methods reject before transmission when the declared path
    # cannot fit inside the requested deadline.
    if resource_aware and deadline_ms < DECLARED_BOUND_MS:
        return {
            **base,
            "deadlineSuccess": 0,
            "safeDeadlineSuccess": 0,
            "deterministicTermination": 1,
            "safeDeterministicDecision": 1,
            "resultInconsistent": 0,
            "ambiguousOutcome": 0,
            "oversold": 0,
            "noOversell": 1,
            "validInFlightRace": 0,
            "inflightCommitPreserved": None,
            "safeCommitPreservation": None,
            "competitorBlocked": 0,
            "pendingHoldUnitMs": 0,
            "reservationWasteUnitMs": 0,
            "logicalMessages": 0,
            "physicalTransmissions": 0,
            "wireBytes": 0,
            "assumptionViolated": 0,
            "initiatorOutcome": "REJECTED_AT_ADMISSION",
            "responderOutcome": "REJECTED_AT_ADMISSION",
            "elapsedMs": 0,
            "trace": [{"event": "DETERMINISTIC_ADMISSION_REJECT", "atMs": 0}],
        }

    propose = send("PROPOSE")
    if not propose.delivered:
        assumption_violated = resource_aware and attempts == MAX_ATTEMPTS
        return _terminalize(
            base, trace, physical_tx, wire_bytes, logical_messages, deadline_ms,
            current, False, False, 0, 0, 0, 0, assumption_violated,
            "RECOVERY_REQUIRED" if resource_aware else "UNKNOWN", "NO_RECORD",
        )

    primary_reserved = resource_aware
    primary_reservation_start = current
    responder_outcome = "RESERVED" if resource_aware else "OFFERED"
    offer = send("OFFER")
    if not offer.delivered:
        assumption_violated = resource_aware and attempts == MAX_ATTEMPTS
        waste = tape.primary_demand * max(0, deadline_ms - primary_reservation_start) if resource_aware else 0
        return _terminalize(
            base, trace, physical_tx, wire_bytes, logical_messages, deadline_ms,
            current, False, False, 0, waste, 0, 0, assumption_violated,
            "RECOVERY_REQUIRED" if resource_aware else "UNKNOWN", "REJECTED",
        )

    commit_signed_at = current + CLIENT_PROCESSING_MS
    current = commit_signed_at
    commit_start = current
    commit_delivery = deliver(tape.messages["COMMIT"], loss_probability, attempts)
    # Account for COMMIT now, but process the control-plane race before its arrival.
    logical_messages += 1
    physical_tx += commit_delivery.attempts
    wire_bytes += commit_delivery.attempts * FRAME_BYTES["COMMIT"]
    commit_arrival = commit_start + commit_delivery.elapsed_ms
    trace.append(
        {
            "event": "DELIVERY",
            "messageType": "COMMIT",
            "startMs": commit_start,
            "endMs": commit_arrival,
            "attempts": commit_delivery.attempts,
            "delivered": commit_delivery.delivered,
        }
    )

    revoked = tape.revoke_draw < revoke_probability
    revoke_at: Optional[int] = None
    committed_total = 0
    competitor_blocked = 0
    pending_hold = 0
    reservation_waste = 0
    if revoked:
        revoke_at = commit_start + max(1, commit_delivery.elapsed_ms // 2)
        if resource_aware:
            logical_messages += 2
            physical_tx += 2
            wire_bytes += CONTROL_BYTES
        trace.append({"event": "PROFILE_REVOKE", "atMs": revoke_at, "scope": "ALL_NON_COMMITTED"})

        if method == METHOD_NO_PENDING and primary_reserved:
            reservation_waste += tape.primary_demand * max(0, revoke_at - primary_reservation_start)
            primary_reserved = False
            responder_outcome = "REJECTED"
            trace.append({"event": "IMMEDIATE_RELEASE", "atMs": revoke_at, "amount": tape.primary_demand})
        elif pending_protected and primary_reserved:
            responder_outcome = "REVOKE_PENDING"
            trace.append({"event": "REVOKE_PENDING", "atMs": revoke_at, "amount": tape.primary_demand})

        # A replacement Profile immediately reopens new admissions.  The
        # competitor's local resource transaction is intentionally free of
        # channel noise so this experiment isolates resource/control semantics.
        if resource_aware:
            free = CAPACITY - committed_total - (tape.primary_demand if primary_reserved else 0)
            if tape.competitor_demand <= free:
                committed_total += tape.competitor_demand
                trace.append({"event": "COMPETITOR_COMMITTED", "atMs": revoke_at + 2, "amount": tape.competitor_demand})
            else:
                competitor_blocked = 1
                trace.append({"event": "COMPETITOR_REJECTED_RESOURCE", "atMs": revoke_at + 1})
        else:
            # Constructed stale-offer behaviour: neither Internet-style
            # baseline specifies an atomic cross-agent reservation here.
            committed_total += tape.competitor_demand
            trace.append({"event": "COMPETITOR_COMMITTED_STALE", "atMs": revoke_at + 2, "amount": tape.competitor_demand})

    current = commit_arrival
    valid_race = bool(
        revoked
        and commit_delivery.delivered
        and commit_signed_at <= deadline_ms
        and commit_arrival <= deadline_ms
        and revoke_at is not None
        and commit_signed_at < revoke_at < commit_arrival
    )
    primary_committed = False
    if not commit_delivery.delivered:
        assumption_violated = resource_aware and attempts == MAX_ATTEMPTS
        if primary_reserved:
            release_at = deadline_ms
            reservation_waste += tape.primary_demand * max(0, release_at - primary_reservation_start)
            if pending_protected and revoked and revoke_at is not None:
                pending_hold += tape.primary_demand * max(0, release_at - revoke_at)
            primary_reserved = False
        responder_outcome = "REJECTED"
    elif commit_arrival > deadline_ms:
        if primary_reserved:
            reservation_waste += tape.primary_demand * max(0, deadline_ms - primary_reservation_start)
            if pending_protected and revoked and revoke_at is not None:
                pending_hold += tape.primary_demand * max(0, deadline_ms - revoke_at)
            primary_reserved = False
        responder_outcome = "REJECTED"
    elif method == METHOD_NO_PENDING and revoked:
        responder_outcome = "REJECTED"
        trace.append({"event": "IN_FLIGHT_COMMIT_REJECTED", "atMs": commit_arrival})
    else:
        primary_committed = True
        committed_total += tape.primary_demand
        primary_reserved = False
        responder_outcome = "CONFIRMED"
        if pending_protected and revoked and revoke_at is not None:
            pending_hold += tape.primary_demand * max(0, commit_arrival - revoke_at)
        trace.append({"event": "PRIMARY_COMMITTED", "atMs": commit_arrival, "amount": tape.primary_demand})

    inflight_preserved: Optional[int] = None
    safe_preservation: Optional[int] = None
    oversold = int(committed_total > CAPACITY)
    if valid_race:
        inflight_preserved = int(primary_committed)
        safe_preservation = int(primary_committed and not oversold)

    # A terminal ACK communicates either acceptance or deterministic rejection.
    ack = send("ACK")
    ack_by_deadline = ack.delivered and current <= deadline_ms
    if resource_aware and not ack.delivered:
        assumption_violated = True
    if ack_by_deadline:
        initiator_outcome = "CONFIRMED" if primary_committed else "REJECTED"
    else:
        initiator_outcome = "RECOVERY_REQUIRED" if resource_aware else "UNKNOWN"

    result_inconsistent = int(primary_committed and initiator_outcome != "CONFIRMED")
    deterministic = int(
        current <= deadline_ms
        and initiator_outcome == responder_outcome
        and initiator_outcome in {"CONFIRMED", "REJECTED"}
    )
    deadline_success = int(primary_committed and initiator_outcome == "CONFIRMED" and current <= deadline_ms)
    safe_success = int(deadline_success and not oversold)
    safe_deterministic = int(deterministic and not oversold and not result_inconsistent)
    return {
        **base,
        "deadlineSuccess": deadline_success,
        "safeDeadlineSuccess": safe_success,
        "deterministicTermination": deterministic,
        "safeDeterministicDecision": safe_deterministic,
        "resultInconsistent": result_inconsistent,
        "ambiguousOutcome": int(initiator_outcome in {"UNKNOWN", "RECOVERY_REQUIRED"}),
        "oversold": oversold,
        "noOversell": 1 - oversold,
        "validInFlightRace": int(valid_race),
        "inflightCommitPreserved": inflight_preserved,
        "safeCommitPreservation": safe_preservation,
        "competitorBlocked": competitor_blocked,
        "pendingHoldUnitMs": pending_hold,
        "reservationWasteUnitMs": reservation_waste,
        "logicalMessages": logical_messages,
        "physicalTransmissions": physical_tx,
        "wireBytes": wire_bytes,
        "assumptionViolated": int(assumption_violated),
        "initiatorOutcome": initiator_outcome,
        "responderOutcome": responder_outcome,
        "elapsedMs": min(current, deadline_ms),
        "trace": trace,
    }


def _terminalize(
    base: dict,
    trace: List[dict],
    physical_tx: int,
    wire_bytes: int,
    logical_messages: int,
    deadline_ms: int,
    current: int,
    committed: bool,
    oversold: bool,
    pending_hold: int,
    reservation_waste: int,
    competitor_blocked: int,
    valid_race: int,
    assumption_violated: bool,
    initiator: str,
    responder: str,
) -> dict:
    inconsistent = int(committed and initiator != "CONFIRMED")
    deterministic = int(
        current <= deadline_ms and initiator == responder and initiator in {"CONFIRMED", "REJECTED"}
    )
    return {
        **base,
        "deadlineSuccess": int(committed and initiator == "CONFIRMED" and current <= deadline_ms),
        "safeDeadlineSuccess": int(committed and initiator == "CONFIRMED" and not oversold and current <= deadline_ms),
        "deterministicTermination": deterministic,
        "safeDeterministicDecision": int(deterministic and not oversold and not inconsistent),
        "resultInconsistent": inconsistent,
        "ambiguousOutcome": int(initiator in {"UNKNOWN", "RECOVERY_REQUIRED"}),
        "oversold": int(oversold),
        "noOversell": 1 - int(oversold),
        "validInFlightRace": valid_race,
        "inflightCommitPreserved": None,
        "safeCommitPreservation": None,
        "competitorBlocked": competitor_blocked,
        "pendingHoldUnitMs": pending_hold,
        "reservationWasteUnitMs": reservation_waste,
        "logicalMessages": logical_messages,
        "physicalTransmissions": physical_tx,
        "wireBytes": wire_bytes,
        "assumptionViolated": int(assumption_violated),
        "initiatorOutcome": initiator,
        "responderOutcome": responder,
        "elapsedMs": min(current, deadline_ms),
        "trace": trace,
    }
