"""Fair deterministic comparison of RDINP proof transport mechanisms."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any


MODES = (
    "WHOLE_MESSAGE_ARQ", "SEQUENTIAL_FRAGMENT_ARQ", "BLOCK_FEC", "HYBRID_FEC_ARQ",
)


class TransportSelectionError(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _validate(contract: dict[str, Any]) -> None:
    positive = (
        "proofWireBytes", "fragmentPayloadBytes", "retryIntervalMs",
        "successfulBaseRoundTripMs", "linkRateBytesPerMs", "deadlineMs",
    )
    nonnegative = (
        "maxProofBlockErasures", "clockErrorMs", "fecEncodeMsPerParity",
        "fecDecodeMsPerErasure",
    )
    if any(int(contract[name]) < 1 for name in positive):
        raise TransportSelectionError("TRANSPORT_SELECTION_PROFILE_INVALID", "positive field is zero or negative")
    if any(int(contract[name]) < 0 for name in nonnegative):
        raise TransportSelectionError("TRANSPORT_SELECTION_PROFILE_INVALID", "negative bound")


def evaluate_transport_mechanisms(contract: dict[str, Any]) -> list[dict[str, Any]]:
    _validate(contract)
    wire = int(contract["proofWireBytes"])
    payload = int(contract["fragmentPayloadBytes"])
    erasures = int(contract["maxProofBlockErasures"])
    retry = int(contract["retryIntervalMs"])
    base_rtt = int(contract["successfulBaseRoundTripMs"])
    epsilon = int(contract["clockErrorMs"])
    rate = int(contract["linkRateBytesPerMs"])
    encode = int(contract["fecEncodeMsPerParity"])
    decode = int(contract["fecDecodeMsPerErasure"])
    deadline = int(contract["deadlineMs"])

    fragment_count = math.ceil(wire / payload)
    fragment_sizes = [payload] * (fragment_count - 1) + [wire - payload * (fragment_count - 1)]
    max_fragment = max(fragment_sizes)

    def serialization(size: int) -> int:
        return math.ceil(size / rate)

    def success(size: int) -> int:
        return serialization(size) + base_rtt + 2 * epsilon

    def rto(size: int) -> int:
        return max(retry, success(size))

    whole_success = success(wire)
    data_serialization = sum(serialization(size) for size in fragment_sizes)
    common_block_rtt = base_rtt + 2 * epsilon
    parity_bytes = max_fragment
    hybrid_parity = math.ceil(erasures / 2)
    hybrid_residual = erasures - hybrid_parity

    alternatives = [
        {
            "mode": "WHOLE_MESSAGE_ARQ",
            "dataFragments": 1, "parityFragments": 0,
            "worstTransmissions": erasures + 1,
            "nominalWireBytes": wire,
            "worstWireBytes": (erasures + 1) * wire,
            "worstLatencyMs": erasures * rto(wire) + whole_success,
        },
        {
            "mode": "SEQUENTIAL_FRAGMENT_ARQ",
            "dataFragments": fragment_count, "parityFragments": 0,
            "worstTransmissions": fragment_count + erasures,
            "nominalWireBytes": wire,
            "worstWireBytes": wire + erasures * max_fragment,
            "worstLatencyMs": sum(success(size) for size in fragment_sizes) + erasures * rto(max_fragment),
        },
        {
            "mode": "BLOCK_FEC",
            "dataFragments": fragment_count, "parityFragments": erasures,
            "worstTransmissions": fragment_count + erasures,
            "nominalWireBytes": wire + erasures * parity_bytes,
            "worstWireBytes": wire + erasures * parity_bytes,
            "worstLatencyMs": (
                erasures * encode + data_serialization + erasures * serialization(parity_bytes)
                + common_block_rtt + erasures * decode
            ),
        },
        {
            "mode": "HYBRID_FEC_ARQ",
            "dataFragments": fragment_count, "parityFragments": hybrid_parity,
            "worstTransmissions": fragment_count + erasures,
            "nominalWireBytes": wire + hybrid_parity * parity_bytes,
            "worstWireBytes": wire + erasures * parity_bytes,
            "worstLatencyMs": (
                hybrid_parity * encode + data_serialization + hybrid_parity * serialization(parity_bytes)
                + common_block_rtt + hybrid_parity * decode
                + hybrid_residual * success(max_fragment)
            ),
        },
    ]
    for candidate in alternatives:
        candidate["deadlineFeasible"] = candidate["worstLatencyMs"] <= deadline
        candidate["nominalOverheadBytes"] = candidate["nominalWireBytes"] - wire
        candidate["paretoOptimal"] = not any(
            other["nominalWireBytes"] <= candidate["nominalWireBytes"]
            and other["worstLatencyMs"] <= candidate["worstLatencyMs"]
            and (other["nominalWireBytes"] < candidate["nominalWireBytes"]
                 or other["worstLatencyMs"] < candidate["worstLatencyMs"])
            for other in alternatives
        )
    return alternatives


def select_transport_mechanism(contract: dict[str, Any]) -> dict[str, Any]:
    alternatives = evaluate_transport_mechanisms(contract)
    feasible = [item for item in alternatives if item["deadlineFeasible"] and item["paretoOptimal"]]
    selected = min(feasible, key=lambda item: (item["nominalWireBytes"], item["worstLatencyMs"], MODES.index(item["mode"]))) if feasible else None
    digest = hashlib.sha256(json.dumps(contract, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    result = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "PROOF_TRANSPORT_SELECTION_RESULT",
        "selectionDigest": digest,
        "status": "SELECTED" if selected else "REJECTED",
        "selectedMode": selected["mode"] if selected else None,
        "proofWireBytes": int(contract["proofWireBytes"]),
        "maxProofBlockErasures": int(contract["maxProofBlockErasures"]),
        "deadlineMs": int(contract["deadlineMs"]),
        "alternatives": alternatives,
    }
    if not selected:
        result["errorCode"] = "NO_TRANSPORT_MECHANISM_FEASIBLE"
    return result
