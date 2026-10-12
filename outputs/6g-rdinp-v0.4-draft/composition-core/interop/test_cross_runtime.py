#!/usr/bin/env python3
from __future__ import print_function

import json
import pathlib
import subprocess
import sys


HERE = pathlib.Path(__file__).resolve().parent


def main():
    cases = json.loads((HERE / "vectors" / "terminal-cases.json").read_text(encoding="utf-8"))
    wire = json.dumps(cases).encode("utf-8")
    python_run = subprocess.run(
        [sys.executable, str(HERE / "python_adapter.py")], input=wire,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    node_run = subprocess.run(
        ["node", str(HERE / "node_adapter.js")], input=wire,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if python_run.returncode:
        raise RuntimeError(python_run.stderr.decode("utf-8"))
    if node_run.returncode:
        raise RuntimeError(node_run.stderr.decode("utf-8"))
    py_rows = json.loads(python_run.stdout.decode("utf-8"))
    node_rows = json.loads(node_run.stdout.decode("utf-8"))
    if py_rows != node_rows:
        raise AssertionError("Python and Node adapters disagree")

    errors = []
    for source, row in zip(cases, py_rows):
        if row["mappedA2aState"] != source["expectedA2aState"]:
            errors.append(source["caseId"] + ":a2a")
        if row["resourceDisposition"] != source["expectedDisposition"]:
            errors.append(source["caseId"] + ":disposition")
        if row["recoveryRequired"] != source["expectedRecoveryRequired"]:
            errors.append(source["caseId"] + ":recovery")
        if row["terminalState"] == "ASSUMPTION_BOUND_EXCEEDED" and row["mappedA2aState"] == "REJECTED":
            errors.append(source["caseId"] + ":unknown-collapsed-to-rejection")
    result = {
        "implementations": ["Python-interface-matrix", "Node-OpenAPI"],
        "cases": len(cases),
        "agreement": len(cases) if py_rows == node_rows else 0,
        "semanticAssertions": len(cases) * 3 + 1,
        "errors": errors,
        "valid": not errors,
    }
    output = HERE / "cross-runtime-result.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())

