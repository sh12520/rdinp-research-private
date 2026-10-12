from __future__ import annotations

import csv
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "reference"), str(ROOT / "experiments" / "day46")]
from replicated_resource_event_simulator import SCENARIOS, simulate  # noqa: E402
from generate_replicated_resource_timing_grid import profiles, select_profiles  # noqa: E402


def scalar(value):
    return int(value) if isinstance(value, bool) else value


def main():
    data = HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    contracts = list(profiles())
    sources = select_profiles()
    rows = []
    representatives = {}
    for profile in contracts:
        for source in sources:
            for scenario in SCENARIOS:
                trace = simulate(profile, scenario, source["sourceProfileId"])
                inv = trace["invariants"]
                if trace["inContract"]:
                    passed = all(inv.values()) and trace["status"] == "COMMITTED"
                else:
                    passed = (
                        trace["status"] == "ASSUMPTION_BOUND_EXCEEDED"
                        and inv["eventOrderMonotone"] and inv["componentAccountingExact"]
                        and inv["withinCertifiedDeadline"] and inv["noFalseCompletion"]
                        and not inv["withinAnalyticalPathBound"]
                    )
                row = {
                    "traceId": trace["traceId"], "profileId": profile["profileId"],
                    **source, "scenario": scenario, "path": trace["path"],
                    "boundedConsecutiveLosses": profile["boundedConsecutiveLosses"],
                    "retryIntervalMs": profile["retryIntervalMs"],
                    "maxOneWayDelayMs": profile["maxOneWayDelayMs"],
                    "fragmentPayloadBytes": profile["fragmentPayloadBytes"],
                    "clockErrorMs": profile["clockErrorMs"],
                    "restartBoundMs": profile["restartBoundMs"],
                    **{k: trace[k] for k in (
                        "inContract", "status", "terminalAtMs", "pathBoundMs",
                        "certifiedDeadlineMs", "slackToPathBoundMs",
                        "slackToCertifiedDeadlineMs", "messageLegs", "proofDeliveries",
                        "proofFragmentsPerDelivery", "dataLosses", "ackLosses", "eventCount",
                    )},
                    "radioState": trace["resourceStates"]["radio.tx"],
                    "bufferState": trace["resourceStates"]["agent.buffer"],
                    **inv, "passed": passed,
                }
                rows.append({k: scalar(v) for k, v in row.items()})
                if profile["profileId"] == "D46-P144" and source == sources[0]:
                    representatives[scenario] = trace

    with (data / "event-accounting.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    (data / "representative-scenarios.json").write_text(
        json.dumps(representatives, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (data / "representative-event-trace.json").write_text(
        json.dumps(representatives["E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    component_ledger = {
        "hopBoundMs": {
            "formula": "S + B*R + D + P + 2*epsilon",
            "events": ["SECURITY_PROCESS", "WIRELESS_RETRY_TIMEOUT", "PROPAGATION", "MESSAGE_PROCESS", "CLOCK_MARGIN"],
        },
        "proofDeliveryBoundMs": {
            "formula": "encode + F*(B*R + 2D + 2P + S + 2*epsilon) + reassembly + verify + persist",
            "events": ["PROOF_ENCODE", "PROOF_*_RETRY_TIMEOUT", "FRAGMENT_DATA_PROPAGATION", "FRAGMENT_DATA_PROCESS", "FRAGMENT_SECURITY_PROCESS", "FRAGMENT_ACK_PROPAGATION", "FRAGMENT_ACK_PROCESS", "FRAGMENT_CLOCK_MARGIN", "PROOF_REASSEMBLY", "PROOF_VERIFY", "PROOF_PERSIST"],
        },
        "normal": {"hopInstances": 7, "proofInstances": 1, "restartInstances": 0},
        "coordinatorRecovery": {"hopInstances": 11, "proofInstances": 1, "restartInstances": 1},
        "resourceRecovery": {"hopInstances": 8, "proofInstances": 2, "restartInstances": 1},
        "closedBoundaryPriority": "COMMITTED at t=deadline wins; the guard must not convert equality into expiry",
    }
    (data / "component-ledger.json").write_text(json.dumps(component_ledger, indent=2), encoding="utf-8")
    definition = {
        "study": "RDINP Day47 event-level audit of replicated-resource deadline composition",
        "generatedOn": "2026-09-13", "profiles": len(contracts),
        "sourceModeTransitions": len(sources), "scenarios": len(SCENARIOS),
        "executions": len(rows), "scenariosList": list(SCENARIOS),
        "method": "Sequential discrete-event accounting independently sums primitive Profile costs, then compares the trajectory with Day46 analytical bounds.",
        "storagePolicy": "All 5,760 trajectory summaries are stored; ten full representative event lists are stored; every trajectory is regenerated by tests.",
        "claimBoundary": "Deterministic event/formula refinement over a finite Profile domain; no radio probability or operating-system WCET claim.",
    }
    (data / "study-definition.json").write_text(json.dumps(definition, indent=2), encoding="utf-8")
    passed = sum(row["passed"] == 1 for row in rows)
    print(f"generated {len(rows)} event-level trajectories; {passed} matched their oracle")
    if passed != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
