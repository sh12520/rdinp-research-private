"""Observation-only adaptive slack policy built on the Day-20 channel model."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Dict, Sequence


DAY20 = Path(__file__).resolve().parents[1] / "day20"
sys.path.insert(0, str(DAY20))

from burst_slack_simulator import (  # noqa: E402
    GEProfile,
    MAX_ATTEMPTS,
    PacketAttempt,
    TrialRandomness,
    deliver,
    make_randomness,
    materialize_channel,
    policy_for_slack,
    run_trial,
)


ADAPTIVE_POLICY = "adaptive-posterior"
CANDIDATE_SLACKS_MS = (30, 50, 65)
LOW_BAD_THRESHOLD = 0.10
HIGH_BAD_THRESHOLD = 0.25


def stationary_bad_probability(profile: GEProfile) -> float:
    return profile.p_good_to_bad / (profile.p_good_to_bad + profile.p_bad_to_good)


def transition_bad_probability(profile: GEProfile, p_bad: float) -> float:
    return p_bad * (1.0 - profile.p_bad_to_good) + (1.0 - p_bad) * profile.p_good_to_bad


def posterior_bad_after_observation(profile: GEProfile, p_bad: float, lost: bool) -> float:
    likelihood_bad = profile.p_loss_bad if lost else 1.0 - profile.p_loss_bad
    likelihood_good = profile.p_loss_good if lost else 1.0 - profile.p_loss_good
    denominator = p_bad * likelihood_bad + (1.0 - p_bad) * likelihood_good
    if denominator == 0:
        return p_bad
    return p_bad * likelihood_bad / denominator


def predict_commit_bad_probability(
    profile: GEProfile,
    observed_propose_attempts: Sequence[PacketAttempt],
) -> float:
    """Infer the first COMMIT-attempt state without reading future packets.

    Day 20 allocates MAX_ATTEMPTS time slots to PROPOSE. If delivery occurs
    early, the unobserved slots still advance the Markov state before COMMIT.
    """

    if not 1 <= len(observed_propose_attempts) <= MAX_ATTEMPTS:
        raise ValueError("one to MAX_ATTEMPTS proposal observations are required")
    p_bad = stationary_bad_probability(profile)
    for packet in observed_propose_attempts:
        p_bad = posterior_bad_after_observation(profile, p_bad, packet.lost)
        p_bad = transition_bad_probability(profile, p_bad)
    for _ in range(MAX_ATTEMPTS - len(observed_propose_attempts)):
        p_bad = transition_bad_probability(profile, p_bad)
    return p_bad


def choose_slack_ms(p_bad: float) -> int:
    if not 0.0 <= p_bad <= 1.0:
        raise ValueError("p_bad must be a probability")
    if p_bad < LOW_BAD_THRESHOLD:
        return 30
    if p_bad < HIGH_BAD_THRESHOLD:
        return 50
    return 65


def adaptive_decision(profile: GEProfile, randomness: TrialRandomness) -> tuple[float, int, int]:
    ir_packets = materialize_channel(profile, randomness.initial_ir, randomness.ir_attempts)
    proposal = deliver(ir_packets[:MAX_ATTEMPTS])
    observations = ir_packets[: proposal.attempts]
    posterior_bad = predict_commit_bad_probability(profile, observations)
    return posterior_bad, choose_slack_ms(posterior_bad), proposal.attempts


def run_adaptive_trial(
    *, profile: GEProfile, seed: int, randomness: TrialRandomness | None = None
) -> Dict[str, object]:
    randomness = randomness or make_randomness(seed)
    posterior_bad, slack_ms, observed_attempts = adaptive_decision(profile, randomness)
    result = run_trial(
        profile=profile,
        policy=policy_for_slack(slack_ms),
        seed=seed,
        randomness=randomness,
    )
    result["policy"] = ADAPTIVE_POLICY
    result["slackMs"] = slack_ms
    result["posteriorBad"] = posterior_bad
    result["observedProposalAttempts"] = observed_attempts
    result["assuranceClass"] = "EMPIRICAL_PROBABILISTIC"
    result["eligibleForDeterministicAdmission"] = 0
    return result
