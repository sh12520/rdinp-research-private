#!/usr/bin/env python3
from __future__ import print_function

import csv
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
CORE = HERE.parent

TERMINAL = {
    "RESOURCE_COMMITTED": ("COMPLETED", "CONFIRMED", False),
    "RESOURCE_REJECTED": ("REJECTED", "REJECTED", False),
    "ASSUMPTION_BOUND_EXCEEDED": ("FAILED", "UNKNOWN", False),
    "RECOVERY_REQUIRED": ("WORKING", "UNKNOWN", True),
}


def load_operations():
    with (CORE / "interface-matrix.csv").open("r", encoding="utf-8", newline="") as handle:
        return {row["operationId"]: {"method": row["method"], "path": row["path"]}
                for row in csv.DictReader(handle)}


def adapt(case):
    state = case["terminalState"]
    if state not in TERMINAL:
        raise ValueError("unknown terminal state")
    a2a, disposition, recovery = TERMINAL[state]
    operations = load_operations()
    terminal = operations["getNegotiationTerminalRecord"]
    return {
        "caseId": case["caseId"],
        "terminalState": state,
        "mappedA2aState": a2a,
        "resourceDisposition": disposition,
        "recoveryRequired": recovery,
        "terminalOperationId": "getNegotiationTerminalRecord",
        "terminalMethod": terminal["method"],
        "terminalPath": terminal["path"],
    }


def main():
    cases = json.load(sys.stdin)
    print(json.dumps([adapt(item) for item in cases], sort_keys=True))


if __name__ == "__main__":
    main()

