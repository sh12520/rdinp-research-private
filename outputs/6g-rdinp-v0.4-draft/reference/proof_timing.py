"""Deterministic proof-delivery timing for sequential stop-and-wait ARQ."""

from __future__ import annotations

import math
from typing import Any


class ProofTimingError(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def calculate_proof_timing(contract: dict[str, Any]) -> dict[str, int]:
    if contract.get("fragmentTransportMode") != "SEQUENTIAL-STOP-AND-WAIT-ARQ":
        raise ProofTimingError("PROOF_TIMING_PROFILE_INVALID", "unsupported fragment transport mode")
    proof_bytes = int(contract["proofWireBytes"])
    payload_bytes = int(contract["fragmentPayloadBytes"])
    if proof_bytes < 1 or payload_bytes < 1:
        raise ProofTimingError("PROOF_TIMING_PROFILE_INVALID", "wire and payload bytes must be positive")
    fragments = math.ceil(proof_bytes / payload_bytes)
    if fragments != int(contract["proofFragments"]):
        raise ProofTimingError("PROOF_TIMING_PROFILE_INVALID", "declared proofFragments does not match wire length")
    burst = int(contract["boundedConsecutiveFragmentLoss"])
    retry = int(contract["fragmentRetryIntervalMs"])
    success_rtt = int(contract["maxSuccessfulFragmentRoundTripMs"])
    epsilon = int(contract["clockErrorMs"])
    nonnegative = (
        burst, epsilon, int(contract["certifiedEncodeMs"]), int(contract["maxReassemblyMs"]),
        int(contract["certifiedVerifyMs"]), int(contract["certifiedPersistMs"]),
        int(contract["otherRecoveryPhasesBoundMs"]), int(contract["remainingDeadlineMs"]),
    )
    if retry < 1 or success_rtt < 1 or any(value < 0 for value in nonnegative):
        raise ProofTimingError("PROOF_TIMING_PROFILE_INVALID", "negative or zero primitive bound")
    one_fragment = burst * retry + success_rtt + 2 * epsilon
    proof_delivery = (
        int(contract["certifiedEncodeMs"])
        + fragments * one_fragment
        + int(contract["maxReassemblyMs"])
        + int(contract["certifiedVerifyMs"])
        + int(contract["certifiedPersistMs"])
    )
    total_recovery = int(contract["otherRecoveryPhasesBoundMs"]) + proof_delivery
    return {
        "proofFragments": fragments,
        "oneFragmentBoundMs": one_fragment,
        "proofDeliveryBoundMs": proof_delivery,
        "totalRecoveryBoundMs": total_recovery,
    }


def admit_proof_timing(contract: dict[str, Any]) -> dict[str, Any]:
    calculated = calculate_proof_timing(contract)
    deadline = int(contract["remainingDeadlineMs"])
    slack = deadline - calculated["totalRecoveryBoundMs"]
    result: dict[str, Any] = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "PROOF_TIMING_ADMISSION", "admitted": slack >= 0,
        **calculated, "remainingDeadlineMs": deadline, "slackMs": slack,
    }
    if slack < 0:
        result["errorCode"] = "DEADLINE_BUDGET_INSUFFICIENT"
    return result


def check_runtime_loss_assumption(realized_consecutive_losses: int, contract: dict[str, Any]) -> None:
    if realized_consecutive_losses > int(contract["boundedConsecutiveFragmentLoss"]):
        raise ProofTimingError(
            "ASSUMPTION_BOUND_EXCEEDED",
            "realized consecutive fragment loss exceeds the admitted timing contract",
        )
