"""Analytical deadline composition for replicated decisions and two resources.

This module deliberately contains no wall-clock measurement.  Every reported
time is derived from a negotiated Guarantee Profile and is therefore suitable
for admission and fail-closed boundary tests.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from math import ceil


class TimingProfileError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class TimingBounds:
    hop_ms: int
    quorum_round_ms: int
    proof_fragments: int
    one_fragment_ms: int
    proof_delivery_ms: int
    normal_ms: int
    coordinator_recovery_ms: int
    resource_recovery_ms: int
    certified_deadline_ms: int
    no_quorum_rejection_ms: int

    def as_dict(self) -> dict:
        return {
            "hopBoundMs": self.hop_ms,
            "quorumRoundBoundMs": self.quorum_round_ms,
            "proofFragments": self.proof_fragments,
            "oneFragmentBoundMs": self.one_fragment_ms,
            "proofDeliveryBoundMs": self.proof_delivery_ms,
            "normalBoundMs": self.normal_ms,
            "coordinatorRecoveryBoundMs": self.coordinator_recovery_ms,
            "resourceRecoveryBoundMs": self.resource_recovery_ms,
            "certifiedDeadlineBoundMs": self.certified_deadline_ms,
            "noQuorumRejectionBoundMs": self.no_quorum_rejection_ms,
        }


REQUIRED_NONNEGATIVE = (
    "boundedConsecutiveLosses", "clockErrorMs", "maxOneWayDelayMs",
    "maxProcessingMs", "maxSecurityProcessingMs", "certifiedEncodeMs",
    "maxReassemblyMs", "certifiedVerifyMs", "certifiedPersistMs",
    "restartBoundMs",
)
REQUIRED_POSITIVE = ("retryIntervalMs", "fragmentPayloadBytes", "proofWireBytes")


def calculate_bounds(profile: dict) -> TimingBounds:
    for name in REQUIRED_NONNEGATIVE:
        if name not in profile or not isinstance(profile[name], int) or profile[name] < 0:
            raise TimingProfileError("PROOF_TIMING_PROFILE_INVALID", f"{name} must be a non-negative integer")
    for name in REQUIRED_POSITIVE:
        if name not in profile or not isinstance(profile[name], int) or profile[name] <= 0:
            raise TimingProfileError("PROOF_TIMING_PROFILE_INVALID", f"{name} must be a positive integer")

    fragments = ceil(profile["proofWireBytes"] / profile["fragmentPayloadBytes"])
    declared = profile.get("proofFragments", fragments)
    if declared != fragments:
        raise TimingProfileError(
            "PROOF_FRAGMENT_COUNT_MISMATCH",
            f"declared {declared}, required ceil({profile['proofWireBytes']}/{profile['fragmentPayloadBytes']})={fragments}",
        )

    b = profile["boundedConsecutiveLosses"]
    retry = profile["retryIntervalMs"]
    delay = profile["maxOneWayDelayMs"]
    processing = profile["maxProcessingMs"]
    security = profile["maxSecurityProcessingMs"]
    epsilon = profile["clockErrorMs"]
    restart = profile["restartBoundMs"]

    # One signed protocol leg and a request/response quorum round.
    hop = security + b * retry + delay + processing + 2 * epsilon
    quorum_round = 2 * hop

    # Stop-and-wait proof fragments; every fragment may consume the full loss budget.
    successful_fragment_rtt = 2 * delay + 2 * processing + security + 2 * epsilon
    one_fragment = b * retry + successful_fragment_rtt
    proof_delivery = (
        profile["certifiedEncodeMs"] + fragments * one_fragment
        + profile["maxReassemblyMs"] + profile["certifiedVerifyMs"]
        + profile["certifiedPersistMs"]
    )

    # PROMISE, resource PREPARE, ACCEPT, proof delivery, terminal ACK.
    normal = 7 * hop + proof_delivery
    # Crash after CHOSEN: initial 3 rounds, restart, recovery PROMISE+ACCEPT,
    # proof delivery and terminal ACK.
    coordinator_recovery = 11 * hop + restart + proof_delivery
    # Resource crash after durable apply: replay the complete proof after restart.
    resource_recovery = 8 * hop + restart + 2 * proof_delivery
    certified = max(normal, coordinator_recovery, resource_recovery)
    return TimingBounds(
        hop, quorum_round, fragments, one_fragment, proof_delivery, normal,
        coordinator_recovery, resource_recovery, certified, quorum_round,
    )


def admit(profile: dict, deadline_ms: int) -> dict:
    bounds = calculate_bounds(profile)
    accepted = isinstance(deadline_ms, int) and deadline_ms >= bounds.certified_deadline_ms
    return {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "REPLICATED_RESOURCE_TIMING_ADMISSION",
        "profileId": profile.get("profileId", "UNSPECIFIED"),
        "profileDigest": hashlib.sha256(json.dumps(
            profile, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")).hexdigest(),
        "admitted": accepted,
        "decision": "ADMITTED" if accepted else "REJECTED_TIME_BUDGET",
        "deadlineMs": deadline_ms,
        "requiredDeadlineMs": bounds.certified_deadline_ms,
        "slackMs": deadline_ms - bounds.certified_deadline_ms,
        "prepareAllowed": accepted,
    }


def execute_scenario(profile: dict, scenario: str) -> dict:
    """Return the exact oracle for one finite boundary scenario."""
    try:
        bounds = calculate_bounds(profile)
    except TimingProfileError as exc:
        if scenario != "S10_PROOF_FRAGMENT_MISMATCH":
            raise
        return _result(
            scenario, 0, 0, exc.code, "NONE", False, False,
            guarantee=False, terminal_atomic=True, terminated=True,
        )

    deadline = bounds.certified_deadline_ms
    if scenario == "S07_DEADLINE_MINUS_ONE":
        deadline -= 1
    if scenario == "S05_NO_QUORUM_PRE_ADMISSION":
        return _result(scenario, deadline, bounds.no_quorum_rejection_ms,
                       "REJECTED_NO_QUORUM", "NONE", False, False)
    if scenario == "S07_DEADLINE_MINUS_ONE":
        return _result(scenario, deadline, 0, "REJECTED_TIME_BUDGET", "NONE", False, False)
    if scenario == "S09_PROOF_LOSS_B_PLUS_ONE":
        # The guard reports a negotiated-assumption breach; CHOSEN may already
        # exist, but no atomic resource terminal state may be claimed.
        return _result(scenario, deadline, deadline,
                       "ASSUMPTION_BOUND_EXCEEDED", "PREPARED", True, True,
                       guarantee=False, terminal_atomic=False, terminated=True)

    terminal = {
        "S01_CERTIFIED_NORMAL": bounds.normal_ms,
        "S02_BOUNDARY_WIRELESS_LOSS": bounds.normal_ms,
        "S03_COORDINATOR_CRASH_AFTER_CHOSEN": bounds.coordinator_recovery_ms,
        "S04_RESOURCE_CRASH_AFTER_PERSIST": bounds.resource_recovery_ms,
        "S06_DEADLINE_EQUALITY": deadline,
        "S08_PROOF_REPLAY_WITHIN_BOUND": bounds.resource_recovery_ms,
    }.get(scenario)
    if terminal is None:
        raise ValueError(f"unknown scenario: {scenario}")
    return _result(scenario, deadline, terminal, "COMMIT", "COMMITTED", True, True)


def _result(scenario: str, deadline: int, terminal: int, outcome: str,
            resource_state: str, prepare_sent: bool, chosen: bool, *,
            guarantee: bool = True, terminal_atomic: bool = True,
            terminated: bool = True) -> dict:
    no_false_completion = not (outcome == "COMMIT" and resource_state != "COMMITTED")
    return {
        "scenario": scenario,
        "deadlineMs": deadline,
        "terminalTimeMs": terminal,
        "outcome": outcome,
        "decisionChosen": chosen,
        "prepareSent": prepare_sent,
        "radioState": resource_state,
        "bufferState": resource_state,
        "guaranteeApplicable": guarantee,
        "invariants": {
            "agreementSafe": True,
            "resourceSafe": True,
            "terminalAtomic": terminal_atomic,
            "terminatedByDeadline": terminated and terminal <= deadline,
            "noFalseCompletion": no_false_completion,
        },
    }
