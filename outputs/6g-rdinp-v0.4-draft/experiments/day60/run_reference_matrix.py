#!/usr/bin/env python3
"""Execute all 72 Day60 trials against the deterministic reference runtime."""

from __future__ import print_function

import argparse
import json
from collections import Counter
from pathlib import Path

from composition_oracle import expected_trials
from composition_runtime import execute_trial


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("reference-output"))
    args = parser.parse_args()
    if args.output_dir.exists():
        existing = list(args.output_dir.iterdir())
        if existing:
            raise SystemExit("refusing to overwrite non-empty reference output")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    results = [execute_trial(plan) for plan in expected_trials()]
    errors = []
    for result in results:
        for error in result["errors"]:
            errors.append("{0}:{1}".format(result["trialId"], error))

    events_path = args.output_dir / "reference-events.jsonl"
    with events_path.open("w", encoding="utf-8") as stream:
        for result in results:
            for event in result["events"]:
                stream.write(json.dumps(event, sort_keys=True) + "\n")

    compact_results = []
    for result in results:
        compact = dict(result)
        compact.pop("events")
        compact_results.append(compact)
    document = {
        "study": "RDINP Day60 deterministic composition reference",
        "status": "REFERENCE_MODEL_ONLY",
        "expectedTrials": 72,
        "observedTrials": len(results),
        "expectedAggregatePcapRecords": 648,
        "observedAggregatePcapRecords": sum(
            result["pcapPacketCount"] for result in results
        ),
        "terminalDistribution": dict(Counter(
            result["terminalState"] for result in results
        )),
        "validTrials": sum(1 for result in results if result["valid"]),
        "errors": errors,
        "valid": not errors and len(results) == 72,
        "trialResults": compact_results,
    }
    (args.output_dir / "reference-results.json").write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    summary = dict(document)
    summary.pop("trialResults")
    print(json.dumps(summary, sort_keys=True))
    return 0 if document["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

