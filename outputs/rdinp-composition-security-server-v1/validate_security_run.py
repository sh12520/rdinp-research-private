#!/usr/bin/env python3
from __future__ import print_function

import argparse
import csv
import hashlib
import json
import pathlib
import sys


EXPECTED_CLASSES = {
    "INTENT_REQUEST", "INTENT_DECISION", "COMMIT_REQUEST", "COMMIT_RECEIPT",
    "TERMINAL_RESOURCE_COMMITTED", "TERMINAL_ASSUMPTION_BOUND_EXCEEDED",
    "TERMINAL_RECOVERY_REQUIRED",
}
EXPECTED_JWS_VIOLATIONS = {"INTENT_DECISION", "COMMIT_RECEIPT"}


def tree_digest(root):
    lines = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        lines.append(rel + " " + hashlib.sha256(path.read_bytes()).hexdigest())
    return hashlib.sha256(("\n".join(lines) + "\n").encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    errors = []

    vector_path = source / "vectors" / "composition-es256-vectors.json"
    summary_path = source / "results" / "security-summary.json"
    csv_path = source / "results" / "wire-size.csv"
    for path in (vector_path, summary_path, csv_path, source / "COMPLETE"):
        if not path.is_file():
            errors.append("missing:" + path.name)

    vectors = []
    summary = {}
    rows = []
    if not errors:
        document = json.loads(vector_path.read_text(encoding="utf-8"))
        vectors = document.get("vectors", [])
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if "PRIVATE KEY" in json.dumps(document):
            errors.append("private-key-material-present")

    classes = {item.get("caseClass") for item in vectors}
    formats = {}
    for item in vectors:
        formats.setdefault(item.get("caseClass"), set()).add(item.get("format"))
        if not all(item.get("checks", {}).values()):
            errors.append("security-check:" + str(item.get("caseId")))
        if item.get("signatureBytes") != 64:
            errors.append("signature-length:" + str(item.get("caseId")))
        if item.get("binding") == "UDP_CONSTRAINED" and not item.get("singleDatagram"):
            errors.append("udp-size:" + str(item.get("caseId")))

    expected_formats = {"JWS-COMPACT-DETACHED", "COSE-SIGN1-DETACHED"}
    if len(vectors) != 14:
        errors.append("vector-count")
    if classes != EXPECTED_CLASSES:
        errors.append("case-classes")
    if any(value != expected_formats for value in formats.values()):
        errors.append("format-pairs")
    if len(rows) != 14:
        errors.append("csv-row-count")
    observed_violations = {item.get("caseClass") for item in summary.get("jwsDatagramViolations", [])}
    if observed_violations != EXPECTED_JWS_VIOLATIONS:
        errors.append("jws-violation-set")
    if not summary.get("allVerified") or not summary.get("coseAllSingleDatagram"):
        errors.append("summary-gate")

    result = {
        "study": "RDINP composition ES256 and wire-size server gate",
        "expectedVectors": 14,
        "observedVectors": len(vectors),
        "caseClasses": sorted(value for value in classes if value),
        "jwsDatagramViolations": sorted(value for value in observed_violations if value),
        "maximumCoseSignedWireBytes": summary.get("maximumCoseSignedWireBytes"),
        "minimumCoseHeadroomBytes": summary.get("minimumCoseHeadroomBytes"),
        "evidenceTreeSha256": tree_digest(source),
        "errors": errors,
        "valid": not errors,
    }
    if args.output.exists():
        raise SystemExit("refusing to overwrite validation")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())

