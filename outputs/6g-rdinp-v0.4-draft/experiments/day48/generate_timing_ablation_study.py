from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "reference"), str(ROOT / "experiments" / "day46")]
from replicated_resource_ablation import ABLATIONS, evaluate_ablation  # noqa: E402
from replicated_resource_event_simulator import simulate  # noqa: E402
from generate_replicated_resource_timing_grid import profiles, select_profiles  # noqa: E402


def scalar(value):
    return int(value) if isinstance(value, bool) else value


def main():
    data = HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    contracts = list(profiles())
    sources = select_profiles()
    rows = []
    detailed = defaultdict(list)
    for profile in contracts:
        for source in sources:
            for ablation in ABLATIONS:
                result = evaluate_ablation(profile, ablation)
                row = {
                    "profileId": profile["profileId"], **source,
                    "boundedConsecutiveLosses": profile["boundedConsecutiveLosses"],
                    "retryIntervalMs": profile["retryIntervalMs"],
                    "maxOneWayDelayMs": profile["maxOneWayDelayMs"],
                    "fragmentPayloadBytes": profile["fragmentPayloadBytes"],
                    "proofFragments": profile["proofFragments"],
                    "clockErrorMs": profile["clockErrorMs"],
                    "restartBoundMs": profile["restartBoundMs"],
                    **{k: v for k, v in result.items() if k not in {"activation"}},
                    **result["activation"], "minimalWitness": False,
                }
                rows.append({k: scalar(v) for k, v in row.items()})
                if result["counterexampleFound"]:
                    detailed[ablation].append((row, profile, source))

    witnesses = {}
    for ablation in ABLATIONS:
        candidates = detailed[ablation]
        if not candidates:
            raise AssertionError(f"no counterexample found for {ablation}")
        selected = min(candidates, key=lambda item: (
            item[0]["failureMarginMs"], item[0]["correctActualMs"],
            item[0]["profileId"], item[0]["sourceProfileId"],
        ))
        selected_row, profile, source = selected
        for row in rows:
            if row["ablationId"] == ablation and row["profileId"] == profile["profileId"] and row["sourceProfileId"] == source["sourceProfileId"]:
                row["minimalWitness"] = 1
                break
        trace_scenario = "E02_NORMAL_BOUNDARY_LOSS" if ablation == "A03_DROP_TERMINAL_ACK" else "E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"
        trace = simulate(profile, trace_scenario, source["sourceProfileId"])
        witnesses[ablation] = {
            "protocol": "6G-RDINP", "version": "0.4-draft",
            "messageType": "TIMING_ABLATION_COUNTEREXAMPLE",
            "selectionRule": "minimum (failureMarginMs, correctActualMs, profileId, sourceProfileId)",
            "profile": profile, "source": source,
            "ablation": evaluate_ablation(profile, ablation),
            "supportingCorrectTrace": trace,
        }

    with (data / "ablation-results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    (data / "minimal-counterexamples.json").write_text(json.dumps(witnesses, indent=2, ensure_ascii=False), encoding="utf-8")
    (data / "representative-counterexample.json").write_text(
        json.dumps(witnesses["A02_DROP_SECOND_PROOF_REPLAY"], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    definition = {
        "study": "RDINP Day48 timing mechanism ablation and minimal counterexample search",
        "generatedOn": "2026-09-14", "profiles": len(contracts),
        "sourceModeTransitions": len(sources), "ablations": len(ABLATIONS),
        "evaluations": len(rows), "ablationIds": list(ABLATIONS),
        "comparisonUnit": "paired correct and flawed formulas on the same Profile and worst admissible path",
        "witnessOrder": ["failureMarginMs", "correctActualMs", "profileId", "sourceProfileId"],
        "claimBoundary": "Constructive finite-domain counterexamples establish necessity within the modeled fault/timing contract, not universal implementation impossibility.",
    }
    (data / "study-definition.json").write_text(json.dumps(definition, indent=2), encoding="utf-8")
    count = sum(int(row["counterexampleFound"]) for row in rows)
    print(f"evaluated {len(rows)} paired ablations; found {count} counterexample rows and {len(witnesses)} minimal witnesses")


if __name__ == "__main__":
    main()
