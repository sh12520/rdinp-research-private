"""Feedback-aware deterministic transport selection and legacy audit."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from transport_mechanisms import MODES, evaluate_transport_mechanisms, select_transport_mechanism


def evaluate_feedback_aware_mechanisms(contract: dict[str, Any]) -> list[dict[str, Any]]:
    feedback = int(contract["controlAckLossBound"]) * int(contract["controlRetryIntervalMs"])
    base = evaluate_transport_mechanisms(contract)
    corrected = []
    for item in base:
        corrected.append({
            "mode": item["mode"],
            "dataFragments": item["dataFragments"],
            "parityFragments": item["parityFragments"],
            "nominalWireBytes": item["nominalWireBytes"],
            "worstWireBytes": item["worstWireBytes"],
            "baseWorstLatencyMs": item["worstLatencyMs"],
            "feedbackRecoveryBoundMs": feedback,
            "correctedWorstLatencyMs": item["worstLatencyMs"] + feedback,
            "deadlineFeasible": item["worstLatencyMs"] + feedback <= int(contract["deadlineMs"]),
        })
    for candidate in corrected:
        candidate["paretoOptimal"] = not any(
            other["nominalWireBytes"] <= candidate["nominalWireBytes"]
            and other["correctedWorstLatencyMs"] <= candidate["correctedWorstLatencyMs"]
            and (other["nominalWireBytes"] < candidate["nominalWireBytes"]
                 or other["correctedWorstLatencyMs"] < candidate["correctedWorstLatencyMs"])
            for other in corrected
        )
    return corrected


def select_feedback_aware_transport(contract: dict[str, Any]) -> dict[str, Any]:
    alternatives = evaluate_feedback_aware_mechanisms(contract)
    feasible = [item for item in alternatives if item["deadlineFeasible"] and item["paretoOptimal"]]
    selected = min(feasible, key=lambda item: (item["nominalWireBytes"], item["correctedWorstLatencyMs"], MODES.index(item["mode"]))) if feasible else None
    digest = hashlib.sha256(json.dumps(contract, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    result = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "FEEDBACK_AWARE_TRANSPORT_SELECTION_RESULT",
        "selectionDigest": digest, "status": "SELECTED" if selected else "REJECTED",
        "selectedMode": selected["mode"] if selected else None,
        "proofWireBytes": int(contract["proofWireBytes"]),
        "deadlineMs": int(contract["deadlineMs"]),
        "controlAckLossBound": int(contract["controlAckLossBound"]),
        "controlRetryIntervalMs": int(contract["controlRetryIntervalMs"]),
        "feedbackRecoveryBoundMs": int(contract["controlAckLossBound"]) * int(contract["controlRetryIntervalMs"]),
        "alternatives": alternatives,
    }
    if selected is None:
        result["errorCode"] = "NO_TRANSPORT_MECHANISM_FEASIBLE"
    return result


def compare_legacy_and_corrected(contract: dict[str, Any]) -> dict[str, Any]:
    legacy = select_transport_mechanism(contract)
    corrected = select_feedback_aware_transport(contract)
    old_mode = legacy["selectedMode"]
    old_alt = next((item for item in corrected["alternatives"] if item["mode"] == old_mode), None)
    old_mode_safe = old_alt is None or old_alt["deadlineFeasible"]
    if legacy["status"] == "REJECTED":
        classification = "OLD_REJECTED"
    elif corrected["status"] == "REJECTED":
        classification = "HARD_MISADMISSION"
    elif old_mode != corrected["selectedMode"]:
        classification = "MODE_SWITCH"
    else:
        classification = "SAME_SAFE" if old_mode_safe else "SAME_UNSAFE"
    new_alt = next((item for item in corrected["alternatives"] if item["mode"] == corrected["selectedMode"]), None)
    return {
        "classification": classification,
        "legacyStatus": legacy["status"], "legacySelectedMode": old_mode,
        "correctedStatus": corrected["status"], "correctedSelectedMode": corrected["selectedMode"],
        "legacySelectedModeCorrectedFeasible": old_mode_safe,
        "legacySelectedNominalWireBytes": old_alt["nominalWireBytes"] if old_alt else None,
        "correctedSelectedNominalWireBytes": new_alt["nominalWireBytes"] if new_alt else None,
        "nominalWireDeltaBytes": (new_alt["nominalWireBytes"] - old_alt["nominalWireBytes"]) if old_alt and new_alt else None,
        "feedbackRecoveryBoundMs": corrected["feedbackRecoveryBoundMs"],
        "correctedResult": corrected,
    }
