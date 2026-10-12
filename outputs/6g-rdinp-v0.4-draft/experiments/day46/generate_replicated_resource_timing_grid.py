from __future__ import annotations

import csv
import hashlib
import itertools
import json
import sys
from math import ceil
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from replicated_resource_timing import admit, calculate_bounds, execute_scenario  # noqa: E402


SCENARIOS = (
    "S01_CERTIFIED_NORMAL",
    "S02_BOUNDARY_WIRELESS_LOSS",
    "S03_COORDINATOR_CRASH_AFTER_CHOSEN",
    "S04_RESOURCE_CRASH_AFTER_PERSIST",
    "S05_NO_QUORUM_PRE_ADMISSION",
    "S06_DEADLINE_EQUALITY",
    "S07_DEADLINE_MINUS_ONE",
    "S08_PROOF_REPLAY_WITHIN_BOUND",
    "S09_PROOF_LOSS_B_PLUS_ONE",
    "S10_PROOF_FRAGMENT_MISMATCH",
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def select_profiles():
    with (ROOT / "experiments" / "day40" / "data" / "legacy-corrected-audit.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        switches = [row for row in csv.DictReader(handle) if row["classification"] == "MODE_SWITCH"]
    transitions = sorted({(r["legacySelectedMode"], r["correctedSelectedMode"]) for r in switches})
    result = []
    for legacy, corrected in transitions:
        row = next(r for r in switches if (r["legacySelectedMode"], r["correctedSelectedMode"]) == (legacy, corrected))
        result.append({"sourceProfileId": row["profileId"], "legacyMode": legacy, "correctedMode": corrected})
    if len(result) != 4:
        raise AssertionError(f"expected four mode transitions, got {len(result)}")
    return result


def profiles():
    fixed = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "REPLICATED_RESOURCE_TIMING_PROFILE",
        "maxProcessingMs": 2, "maxSecurityProcessingMs": 2,
        "proofWireBytes": 3076, "certifiedEncodeMs": 2,
        "maxReassemblyMs": 3, "certifiedVerifyMs": 2,
        "certifiedPersistMs": 3,
    }
    axes = itertools.product((0, 1, 2), (4, 8), (2, 5), (256, 512, 1024), (0, 1), (20, 50))
    for rank, (losses, retry, delay, payload, epsilon, restart) in enumerate(axes, 1):
        item = dict(fixed)
        item.update({
            "profileId": f"D46-P{rank:03d}",
            "boundedConsecutiveLosses": losses,
            "retryIntervalMs": retry,
            "maxOneWayDelayMs": delay,
            "fragmentPayloadBytes": payload,
            "clockErrorMs": epsilon,
            "restartBoundMs": restart,
        })
        item["proofFragments"] = ceil(item["proofWireBytes"] / payload)
        yield item


def scalar(value):
    if isinstance(value, bool):
        return int(value)
    return value


def main():
    data = HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    sources = select_profiles()
    contracts = list(profiles())
    rows = []
    representatives = {}
    for profile in contracts:
        bounds = calculate_bounds(profile)
        for source in sources:
            for scenario in SCENARIOS:
                used = dict(profile)
                if scenario == "S10_PROOF_FRAGMENT_MISMATCH":
                    used["proofFragments"] += 1
                result = execute_scenario(used, scenario)
                inv = result["invariants"]
                passed = all((
                    inv["agreementSafe"], inv["resourceSafe"], inv["terminatedByDeadline"],
                    inv["noFalseCompletion"],
                    scenario == "S09_PROOF_LOSS_B_PLUS_ONE" or inv["terminalAtomic"],
                ))
                row = {
                    "profileId": profile["profileId"], **source, "scenario": scenario,
                    "boundedConsecutiveLosses": profile["boundedConsecutiveLosses"],
                    "retryIntervalMs": profile["retryIntervalMs"],
                    "maxOneWayDelayMs": profile["maxOneWayDelayMs"],
                    "fragmentPayloadBytes": profile["fragmentPayloadBytes"],
                    "clockErrorMs": profile["clockErrorMs"],
                    "restartBoundMs": profile["restartBoundMs"],
                    "proofWireBytes": profile["proofWireBytes"],
                    **bounds.as_dict(),
                    "deadlineMs": result["deadlineMs"], "terminalTimeMs": result["terminalTimeMs"],
                    "outcome": result["outcome"], "decisionChosen": result["decisionChosen"],
                    "prepareSent": result["prepareSent"], "radioState": result["radioState"],
                    "bufferState": result["bufferState"],
                    "guaranteeApplicable": result["guaranteeApplicable"],
                    **inv, "passed": passed,
                }
                rows.append({k: scalar(v) for k, v in row.items()})
                if profile["profileId"] == "D46-P144" and source == sources[0]:
                    representatives[scenario] = {"profile": used, "bounds": bounds.as_dict(), "result": result}

    with (data / "timing-grid.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    definition = {
        "study": "RDINP Day46 replicated-resource deterministic deadline closure",
        "generatedOn": "2026-09-12", "contractCount": len(contracts),
        "sourceModeTransitions": len(sources), "scenarioCount": len(SCENARIOS),
        "executions": len(rows), "proofWireBytes": 3076,
        "axes": {
            "boundedConsecutiveLosses": [0, 1, 2], "retryIntervalMs": [4, 8],
            "maxOneWayDelayMs": [2, 5], "fragmentPayloadBytes": [256, 512, 1024],
            "clockErrorMs": [0, 1], "restartBoundMs": [20, 50],
        },
        "sourceProfiles": sources, "scenarios": list(SCENARIOS),
        "formula": {
            "hopBoundMs": "S + B*R + D + P + 2*epsilon",
            "proofDeliveryBoundMs": "encode + ceil(W/M)*(B*R + 2D + 2P + S + 2epsilon) + reassembly + verify + persist",
            "normalBoundMs": "7H + proofDelivery",
            "coordinatorRecoveryBoundMs": "11H + restart + proofDelivery",
            "resourceRecoveryBoundMs": "8H + restart + 2*proofDelivery",
            "certifiedDeadlineBoundMs": "max(normal, coordinatorRecovery, resourceRecovery)",
        },
        "claimBoundary": "Analytical finite-profile oracle; no wall-clock observation or stochastic generalization.",
    }
    (data / "grid-definition.json").write_text(json.dumps(definition, indent=2, ensure_ascii=False), encoding="utf-8")
    representative_profile = dict(contracts[-1])
    (data / "representative-profile.json").write_text(json.dumps(representative_profile, indent=2), encoding="utf-8")
    (data / "representative-admission.json").write_text(
        json.dumps(admit(representative_profile, calculate_bounds(representative_profile).certified_deadline_ms), indent=2),
        encoding="utf-8",
    )
    representative = representatives["S03_COORDINATOR_CRASH_AFTER_CHOSEN"]
    public_result = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "REPLICATED_RESOURCE_TIMING_RESULT",
        "profileId": representative_profile["profileId"],
        "profileDigest": digest(representative_profile),
        "sourceProfileId": sources[0]["sourceProfileId"],
        "scenario": "S03_COORDINATOR_CRASH_AFTER_CHOSEN",
        "bounds": representative["bounds"], **representative["result"],
    }
    (data / "representative-result.json").write_text(json.dumps(public_result, indent=2), encoding="utf-8")
    (data / "representative-scenarios.json").write_text(json.dumps(representatives, indent=2), encoding="utf-8")
    print(f"generated {len(rows)} deterministic timing executions from {len(contracts)} contracts")


if __name__ == "__main__":
    main()
