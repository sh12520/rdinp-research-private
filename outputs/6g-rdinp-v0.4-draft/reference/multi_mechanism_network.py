"""Event-level execution of the four RDINP proof-transport mechanisms."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from transport_mechanisms import MODES, evaluate_transport_mechanisms


PATTERNS = {
    "clean", "erasures_front", "erasures_spread", "feedback_loss_max",
    "e_plus_one", "fec_decode_failure",
}


def calculate_execution_bound(profile: dict[str, Any]) -> dict[str, int]:
    mode = profile["selectedMode"]
    if mode not in MODES:
        raise ValueError(f"unsupported mode: {mode}")
    alternative = next(item for item in evaluate_transport_mechanisms(profile) if item["mode"] == mode)
    feedback = int(profile["controlAckLossBound"]) * int(profile["controlRetryIntervalMs"])
    return {
        "baseMechanismBoundMs": alternative["worstLatencyMs"],
        "feedbackRecoveryBoundMs": feedback,
        "correctedExecutionBoundMs": alternative["worstLatencyMs"] + feedback,
    }


def simulate_mechanism_execution(profile: dict[str, Any], pattern: str) -> dict[str, Any]:
    if pattern not in PATTERNS:
        raise ValueError(f"unsupported pattern: {pattern}")
    mode = profile["selectedMode"]
    if pattern == "fec_decode_failure" and mode not in {"BLOCK_FEC", "HYBRID_FEC_ARQ"}:
        raise ValueError("FEC decode failure only applies to FEC-capable modes")
    bounds = calculate_execution_bound(profile)
    wire = int(profile["proofWireBytes"]); payload = int(profile["fragmentPayloadBytes"])
    erasure_bound = int(profile["maxProofBlockErasures"])
    retry = int(profile["retryIntervalMs"]); base_rtt = int(profile["successfulBaseRoundTripMs"])
    epsilon = int(profile["clockErrorMs"]); rate = int(profile["linkRateBytesPerMs"])
    encode = int(profile["fecEncodeMsPerParity"]); decode = int(profile["fecDecodeMsPerErasure"])
    feedback_bound = int(profile["controlAckLossBound"]); feedback_retry = int(profile["controlRetryIntervalMs"])
    deadline = int(profile["deadlineMs"])
    fragments = math.ceil(wire / payload)
    sizes = [payload] * (fragments - 1) + [wire - payload * (fragments - 1)]
    maximum = max(sizes)

    def serial(size: int) -> int: return math.ceil(size / rate)
    def success(size: int) -> int: return serial(size) + base_rtt + 2 * epsilon
    def rto(size: int) -> int: return max(retry, success(size))

    realized_erasures = 0 if pattern == "clean" else erasure_bound
    if pattern == "e_plus_one": realized_erasures = erasure_bound + 1
    realized_feedback_losses = feedback_bound if pattern == "feedback_loss_max" else 0
    time_ms = 0; sent_bytes = 0; transmissions = 0; retransmissions = 0; parity_fragments = 0
    reconstructed = 0; event_count = 0

    def fail(status: str, detected_at: int) -> tuple[str, int, int, str]:
        if deadline < detected_at:
            return "DEADLINE_EXPIRED", deadline, 0, "NO_DECISION_INFERRED"
        return status, detected_at, 0, "NO_DECISION_INFERRED"

    if mode == "WHOLE_MESSAGE_ARQ":
        for failure in range(realized_erasures):
            time_ms += rto(wire); sent_bytes += wire; transmissions += 1; retransmissions += 1; event_count += 2
            if failure + 1 > erasure_bound:
                status, terminal, learns, semantics = fail("ASSUMPTION_BOUND_EXCEEDED", time_ms)
                return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count, learns, semantics)
        time_ms += success(wire); sent_bytes += wire; transmissions += 1; reconstructed = 1; event_count += 3
    elif mode == "SEQUENTIAL_FRAGMENT_ARQ":
        for failure in range(realized_erasures):
            time_ms += rto(maximum); sent_bytes += maximum; transmissions += 1; retransmissions += 1; event_count += 2
            if failure + 1 > erasure_bound:
                status, terminal, learns, semantics = fail("ASSUMPTION_BOUND_EXCEEDED", time_ms)
                return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count, learns, semantics)
        for size in sizes:
            time_ms += success(size); sent_bytes += size; transmissions += 1; reconstructed += 1; event_count += 3
    elif mode == "BLOCK_FEC":
        parity_fragments = erasure_bound
        time_ms += parity_fragments * encode
        sent_bytes = wire + parity_fragments * maximum; transmissions = fragments + parity_fragments
        time_ms += sum(serial(size) for size in sizes) + parity_fragments * serial(maximum) + base_rtt + 2 * epsilon
        event_count += transmissions * 2 + 2
        if realized_erasures > erasure_bound:
            reconstructed = max(0, fragments - (realized_erasures - erasure_bound))
            status, terminal, learns, semantics = fail("ASSUMPTION_BOUND_EXCEEDED", time_ms)
            return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count, learns, semantics)
        time_ms += realized_erasures * decode; reconstructed = fragments
        if pattern == "fec_decode_failure":
            status, terminal, learns, semantics = fail("FEC_DECODE_FAILED", time_ms)
            return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count + 1, learns, semantics)
    else:
        parity_fragments = math.ceil(erasure_bound / 2); residual = max(0, realized_erasures - parity_fragments)
        time_ms += parity_fragments * encode
        sent_bytes = wire + parity_fragments * maximum; transmissions = fragments + parity_fragments
        time_ms += sum(serial(size) for size in sizes) + parity_fragments * serial(maximum) + base_rtt + 2 * epsilon
        event_count += transmissions * 2 + 2
        if realized_erasures > erasure_bound:
            reconstructed = max(0, fragments - residual)
            status, terminal, learns, semantics = fail("ASSUMPTION_BOUND_EXCEEDED", time_ms)
            return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count, learns, semantics)
        repaired = min(realized_erasures, parity_fragments)
        time_ms += repaired * decode
        for _ in range(residual):
            time_ms += success(maximum); sent_bytes += maximum; transmissions += 1; retransmissions += 1; event_count += 3
        reconstructed = fragments
        if pattern == "fec_decode_failure":
            status, terminal, learns, semantics = fail("FEC_DECODE_FAILED", time_ms)
            return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count + 1, learns, semantics)

    time_ms += realized_feedback_losses * feedback_retry
    event_count += realized_feedback_losses * 2 + 1
    if time_ms > deadline:
        status, terminal, learns, semantics = "DEADLINE_EXPIRED", deadline, 0, "NO_DECISION_INFERRED"
    else:
        status, terminal, learns, semantics = "LEARNED", time_ms, 1, "CERTIFICATE_VERIFIED"
    return _trace(profile, pattern, bounds, status, terminal, deadline, realized_erasures, realized_feedback_losses, sent_bytes, transmissions, retransmissions, parity_fragments, reconstructed, event_count, learns, semantics)


def _trace(profile: dict[str, Any], pattern: str, bounds: dict[str, int], status: str,
           terminal: int, deadline: int, erasures: int, feedback_losses: int,
           sent_bytes: int, transmissions: int, retransmissions: int,
           parity: int, reconstructed: int, event_count: int, learns: int,
           semantics: str) -> dict[str, Any]:
    identity = hashlib.sha256(json.dumps({"profile": profile, "pattern": pattern}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]
    return {
        "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "PROOF_TRANSPORT_EXECUTION_TRACE",
        "executionId": identity, "selectedMode": profile["selectedMode"], "pattern": pattern,
        "inContract": pattern not in {"e_plus_one", "fec_decode_failure"}, "status": status,
        **bounds, "terminalAtMs": terminal, "deadlineMs": deadline,
        "erasureBudget": int(profile["maxProofBlockErasures"]), "realizedErasures": erasures,
        "feedbackLossBudget": int(profile["controlAckLossBound"]), "realizedFeedbackLosses": feedback_losses,
        "proofWireBytesSent": sent_bytes, "transmissions": transmissions,
        "retransmissions": retransmissions, "parityFragments": parity,
        "reconstructedDataFragments": reconstructed, "eventCount": event_count,
        "learnWrites": learns, "decisionSemantics": semantics,
    }
