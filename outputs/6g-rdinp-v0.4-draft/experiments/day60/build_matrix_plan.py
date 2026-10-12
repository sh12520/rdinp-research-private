#!/usr/bin/env python3
"""Generate the frozen Day60 Phase-A matrix artifacts."""

from __future__ import print_function

import argparse
import csv
import json
from pathlib import Path

from composition_oracle import FIELDS, expected_trials, summarize, validate_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("."))
    args = parser.parse_args()

    rows = expected_trials()
    errors = validate_rows(rows)
    if errors:
        print(json.dumps({"errors": errors, "valid": False}, sort_keys=True))
        return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    tsv_path = args.output_dir / "matrix-plan.tsv"
    json_path = args.output_dir / "matrix-plan.json"

    with tsv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    document = {
        "study": "RDINP Day60 transport-resource composition Phase A",
        "status": "DESIGN_FREEZE_ONLY",
        "rows": rows,
        "summary": summarize(rows),
        "valid": True,
    }
    json_path.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(document["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

