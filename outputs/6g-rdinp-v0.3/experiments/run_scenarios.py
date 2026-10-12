"""Run the deterministic RDINP fault-scenario regression and export artifacts."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from network_simulator import run_scenario


HERE = Path(__file__).resolve().parent


def main() -> int:
    scenarios = json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))
    traces = HERE / "traces"
    traces.mkdir(exist_ok=True)
    results = []
    for scenario in scenarios:
        result = run_scenario(scenario)
        results.append(result["metrics"])
        (traces / f"{scenario['name']}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    (HERE / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (HERE / "results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    for row in results:
        print(
            f"{row['scenario']}: {'PASS' if row['passed'] else 'FAIL'}; "
            f"outcome={row['actualOutcome']}; elapsed={row['elapsedMs']}ms; "
            f"tx={row['physicalTxTotal']}; lost={row['lostPackets']}"
        )
    passed = sum(1 for row in results if row["passed"])
    print(f"summary: {passed}/{len(results)} scenarios passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

