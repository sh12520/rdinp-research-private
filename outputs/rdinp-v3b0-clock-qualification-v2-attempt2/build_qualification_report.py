#!/usr/bin/env python3
"""Create and immediately re-validate the V3-B0 qualification report."""

from __future__ import print_function

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "common"))

from plan import load_plan
from qualification_report import (create_report, load_approved_report,
                                  sha256_file, write_report)


def write_json_once(path, document):
    if path.exists():
        raise ValueError("refusing to overwrite " + str(path))
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--raw-evidence", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit("refusing to overwrite trusted output directory")
    analysis = json.loads(args.analysis.read_text(encoding="utf-8-sig"))
    plan = load_plan(args.plan)
    analysis_sha = sha256_file(args.analysis)
    raw_sha = sha256_file(args.raw_evidence)
    report = create_report(
        analysis, plan,
        rawEvidenceArchiveSha256=raw_sha,
        analysisSha256=analysis_sha,
        selectedAttemptOrdinal=analysis.get("attemptOrdinal"),
        root=args.root.resolve())
    args.output_dir.mkdir(parents=True)
    report_path = args.output_dir / "implementation-qualification-report.json"
    sidecar_path = args.output_dir / "implementation-qualification-report.json.sha256"
    report_sha = write_report(report, report_path, sidecar_path)
    activation = load_approved_report(
        report_path, sidecar_path, plan, args.root.resolve())
    lock = {
        "protocol": plan["protocol"],
        "version": "v3b0-clock-qualification-lock-v1",
        "profileId": plan["profile"]["profileId"],
        "qualificationReportSha256": report_sha,
        "qualificationPlanSha256": plan["planSha256"],
        "v3bCompositionPlanSha256": plan["v3bCompositionPlanSha256"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "instrumentBuildSha256": plan["instrumentBuildSha256"],
        "activationPolicy": "FRESH_CERTIFICATES_ONLY",
        "activated": activation["activated"],
    }
    write_json_once(args.output_dir / "v3b-clock-qualification-lock.json", lock)
    (args.output_dir / "ACTIVATION-SUCCESS").write_text(
        "RDINP V3-B0 QUALIFICATION REPORT ACTIVATION: PASS\n", encoding="ascii")
    print(json.dumps({
        "formalNetworkQualification": report["formalNetworkQualification"],
        "qualificationReportSha256": report_sha,
        "analysisSha256": analysis_sha,
        "rawEvidenceArchiveSha256": raw_sha,
        "activationPolicy": lock["activationPolicy"],
        "activated": activation["activated"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
