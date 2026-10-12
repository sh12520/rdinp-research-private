"""Gilbert-Elliott burst channel and reservation-window simulator for RDINP."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, Optional, Sequence


MAX_ATTEMPTS = 3
RETRY_INTERVAL_MS = 20
MAX_DELAY_MS = 25
MAX_COMMIT_NETWORK_MS = (MAX_ATTEMPTS - 1) * RETRY_INTERVAL_MS + MAX_DELAY_MS
DEADLINE_TAIL_MS = 200
REVOKE_PROBABILITY = 0.60
CAPACITY = 100
SLACKS_MS = [0, 10, 20, 30, 40, 50, 65]
POLICY_IMMEDIATE = "immediate-release"
POLICY_HOLD_DEADLINE = "hold-to-deadline"


@dataclass(frozen=True)
class GEProfile:
    name: str
    p_good_to_bad: float
    p_bad_to_good: float
    p_loss_good: float
    p_loss_bad: float


PROFILES = [
    GEProfile("mild", 0.02, 0.50, 0.02, 0.45),
    GEProfile("moderate", 0.05, 0.25, 0.03, 0.70),
    GEProfile("severe", 0.10, 0.15, 0.05, 0.85),
]


@dataclass(frozen=True)
class AttemptRandomness:
    transition: float
    loss: float
    delay_fraction: float


@dataclass(frozen=True)
class TrialRandomness:
    initial_ir: float
    initial_ri: float
    ir_attempts: tuple[AttemptRandomness, ...]
    ri_attempts: tuple[AttemptRandomness, ...]
    revoke_draw: float
    signing_margin_ms: int
    primary_demand: int
    competitor_demand: int


@dataclass(frozen=True)
class PacketAttempt:
    state: str
    lost: bool
    delay_ms: int


@dataclass(frozen=True)
class Delivery:
    delivered: bool
    elapsed_ms: int
    attempts: int
    bad_attempts: int
    loss_run: int


def policy_for_slack(slack_ms: int) -> str:
    return f"slack-{slack_ms}ms"


def policies() -> list[str]:
    return [POLICY_IMMEDIATE] + [policy_for_slack(value) for value in SLACKS_MS] + [POLICY_HOLD_DEADLINE]


def make_randomness(seed: int) -> TrialRandomness:
    rng = random.Random(seed)
    count = 2 * MAX_ATTEMPTS  # two logical messages in each direction
    return TrialRandomness(
        initial_ir=rng.random(),
        initial_ri=rng.random(),
        ir_attempts=tuple(
            AttemptRandomness(rng.random(), rng.random(), rng.random()) for _ in range(count)
        ),
        ri_attempts=tuple(
            AttemptRandomness(rng.random(), rng.random(), rng.random()) for _ in range(count)
        ),
        revoke_draw=rng.random(),
        signing_margin_ms=rng.randint(0, 20),
        primary_demand=rng.randint(45, 70),
        competitor_demand=rng.randint(35, 60),
    )


def materialize_channel(
    profile: GEProfile,
    initial_draw: float,
    draws: Sequence[AttemptRandomness],
) -> tuple[PacketAttempt, ...]:
    stationary_bad = profile.p_good_to_bad / (profile.p_good_to_bad + profile.p_bad_to_good)
    state = "BAD" if initial_draw < stationary_bad else "GOOD"
    packets = []
    for draw in draws:
        loss_probability = profile.p_loss_bad if state == "BAD" else profile.p_loss_good
        if state == "BAD":
            delay_ms = 15 + int(draw.delay_fraction * 11)
        else:
            delay_ms = 5 + int(draw.delay_fraction * 11)
        packets.append(PacketAttempt(state, draw.loss < loss_probability, min(delay_ms, MAX_DELAY_MS)))
        if state == "GOOD" and draw.transition < profile.p_good_to_bad:
            state = "BAD"
        elif state == "BAD" and draw.transition < profile.p_bad_to_good:
            state = "GOOD"
    return tuple(packets)


def deliver(attempts: Sequence[PacketAttempt]) -> Delivery:
    current_loss_run = 0
    maximum_loss_run = 0
    for index, packet in enumerate(attempts[:MAX_ATTEMPTS]):
        if packet.lost:
            current_loss_run += 1
            maximum_loss_run = max(maximum_loss_run, current_loss_run)
            continue
        return Delivery(
            True,
            index * RETRY_INTERVAL_MS + packet.delay_ms,
            index + 1,
            sum(item.state == "BAD" for item in attempts[: index + 1]),
            maximum_loss_run,
        )
    return Delivery(
        False,
        MAX_ATTEMPTS * RETRY_INTERVAL_MS,
        MAX_ATTEMPTS,
        sum(item.state == "BAD" for item in attempts[:MAX_ATTEMPTS]),
        MAX_ATTEMPTS,
    )


def _policy_slack(policy: str) -> Optional[int]:
    if policy == POLICY_IMMEDIATE:
        return None
    if policy == POLICY_HOLD_DEADLINE:
        return DEADLINE_TAIL_MS
    if policy.startswith("slack-") and policy.endswith("ms"):
        value = int(policy[len("slack-") : -len("ms")])
        if value in SLACKS_MS:
            return value
    raise ValueError(f"unknown policy: {policy}")


def run_trial(*, profile: GEProfile, policy: str, seed: int, randomness: Optional[TrialRandomness] = None) -> Dict[str, object]:
    randomness = randomness or make_randomness(seed)
    ir = materialize_channel(profile, randomness.initial_ir, randomness.ir_attempts)
    ri = materialize_channel(profile, randomness.initial_ri, randomness.ri_attempts)
    propose = deliver(ir[0:MAX_ATTEMPTS])
    offer = deliver(ri[0:MAX_ATTEMPTS])
    commit = deliver(ir[MAX_ATTEMPTS : 2 * MAX_ATTEMPTS])
    ack = deliver(ri[MAX_ATTEMPTS : 2 * MAX_ATTEMPTS])

    slack = _policy_slack(policy)
    current = 0
    physical_tx = 0
    bad_attempts = 0
    max_loss_run = 0
    for stage in (propose, offer):
        physical_tx += stage.attempts
        bad_attempts += stage.bad_attempts
        max_loss_run = max(max_loss_run, stage.loss_run)
        current += stage.elapsed_ms
        if not stage.delivered:
            return _early_result(profile, policy, seed, randomness, physical_tx, bad_attempts, max_loss_run)

    commit_signed_at = current + 5
    commit_by = commit_signed_at + randomness.signing_margin_ms
    reservation_until = commit_by + (0 if slack is None else slack)
    deadline = commit_by + DEADLINE_TAIL_MS
    commit_arrival = commit_signed_at + commit.elapsed_ms
    required_slack = max(0, commit_arrival - commit_by) if commit.delivered else None
    revoked = randomness.revoke_draw < REVOKE_PROBABILITY
    revoke_at = commit_signed_at + max(1, commit.elapsed_ms // 2) if revoked else None
    valid_race = bool(
        revoked
        and commit.delivered
        and revoke_at is not None
        and commit_signed_at < revoke_at < commit_arrival
        and commit_arrival <= deadline
    )

    physical_tx += commit.attempts
    bad_attempts += commit.bad_attempts
    max_loss_run = max(max_loss_run, commit.loss_run)
    primary_committed = False
    pending_cost = 0
    competitor_blocked = 0
    blocked_amount = 0

    if revoked and revoke_at is not None:
        if slack is not None and reservation_until > revoke_at:
            hold_end = min(commit_arrival if commit.delivered else reservation_until, reservation_until)
            pending_cost = randomness.primary_demand * max(0, hold_end - revoke_at)
            residual = CAPACITY - randomness.primary_demand
            if randomness.competitor_demand > residual:
                competitor_blocked = 1
                blocked_amount = randomness.competitor_demand

    if commit.delivered and commit_arrival <= deadline:
        if not revoked:
            primary_committed = commit_arrival <= reservation_until
        elif slack is not None:
            primary_committed = commit_arrival <= reservation_until
        # immediate release deliberately rejects every post-revoke COMMIT.

    if primary_committed:
        physical_tx += ack.attempts
        bad_attempts += ack.bad_attempts
        max_loss_run = max(max_loss_run, ack.loss_run)
        ack_arrival = commit_arrival + ack.elapsed_ms
        confirmed_by_deadline = ack.delivered and ack_arrival <= deadline
    else:
        ack_arrival = None
        confirmed_by_deadline = False

    preserved = int(primary_committed) if valid_race else None
    safe_success = int(primary_committed and confirmed_by_deadline)
    return {
        "seed": seed,
        "profile": profile.name,
        "policy": policy,
        "slackMs": "immediate" if slack is None else slack,
        "raceEligible": int(valid_race),
        "commitPreserved": preserved,
        "safeDeadlineSuccess": safe_success,
        "pendingHoldUnitMs": pending_cost,
        "competitorBlocked": competitor_blocked,
        "blockedDemand": blocked_amount,
        "requiredSlackMs": required_slack if required_slack is not None else "",
        "primaryDemand": randomness.primary_demand,
        "competitorDemand": randomness.competitor_demand,
        "physicalTransmissions": physical_tx,
        "badStateAttempts": bad_attempts,
        "maxObservedLossRun": max_loss_run,
        "assumptionViolated": int(max_loss_run >= MAX_ATTEMPTS),
        "revoked": int(revoked),
        "commitDelivered": int(commit.delivered),
        "commitSignedAtMs": commit_signed_at,
        "commitByMs": commit_by,
        "commitArrivalMs": commit_arrival if commit.delivered else "",
        "reservationUntilMs": reservation_until,
        "deadlineMs": deadline,
        "ackArrivalMs": ack_arrival if ack_arrival is not None else "",
    }


def _early_result(
    profile: GEProfile,
    policy: str,
    seed: int,
    randomness: TrialRandomness,
    physical_tx: int,
    bad_attempts: int,
    max_loss_run: int,
) -> Dict[str, object]:
    slack = _policy_slack(policy)
    return {
        "seed": seed,
        "profile": profile.name,
        "policy": policy,
        "slackMs": "immediate" if slack is None else slack,
        "raceEligible": 0,
        "commitPreserved": None,
        "safeDeadlineSuccess": 0,
        "pendingHoldUnitMs": 0,
        "competitorBlocked": 0,
        "blockedDemand": 0,
        "requiredSlackMs": "",
        "primaryDemand": randomness.primary_demand,
        "competitorDemand": randomness.competitor_demand,
        "physicalTransmissions": physical_tx,
        "badStateAttempts": bad_attempts,
        "maxObservedLossRun": max_loss_run,
        "assumptionViolated": int(max_loss_run >= MAX_ATTEMPTS),
        "revoked": int(randomness.revoke_draw < REVOKE_PROBABILITY),
        "commitDelivered": 0,
        "commitSignedAtMs": "",
        "commitByMs": "",
        "commitArrivalMs": "",
        "reservationUntilMs": "",
        "deadlineMs": "",
        "ackArrivalMs": "",
    }
