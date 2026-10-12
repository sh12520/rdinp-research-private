#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import math
import pathlib
import statistics
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--certificate", type=pathlib.Path, required=True)
    parser.add_argument("--server-log", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    certificate = json.loads(args.certificate.read_text(encoding="utf-8-sig"))
    samples = certificate.get("samples", [])
    rtts = []
    widths = []
    for sample in samples:
        rtts.append((sample["clientReceiveNs"] - sample["clientSendNs"])
                    - (sample["serverSendNs"] - sample["serverReceiveNs"]))
        widths.append(sample["upperOffsetNs"] - sample["lowerOffsetNs"])

    errors = []
    server_records = None
    if args.server_log:
        server_records = [json.loads(line) for line in args.server_log.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(server_records) != len(samples):
            errors.append("server-client-sample-count-mismatch")

    max_rtt_ms = max(rtts) / 1000000.0 if rtts else None
    observed_bound = certificate.get("certifiedAbsoluteOffsetAtExpiryNs")
    analysis = {
        "study": "RDINP cross-host clock calibration",
        "evidenceClass": "CALIBRATION_ONLY_NOT_FORMAL_QUALIFICATION",
        "samples": len(samples),
        "certificateValidUnderLooseCalibrationContract": certificate.get("valid", False),
        "observedRttMs": {
            "minimum": min(rtts) / 1000000.0 if rtts else None,
            "median": statistics.median(rtts) / 1000000.0 if rtts else None,
            "maximum": max_rtt_ms,
        },
        "offsetIntervalWidthMs": {
            "minimum": min(widths) / 1000000.0 if widths else None,
            "median": statistics.median(widths) / 1000000.0 if widths else None,
            "maximum": max(widths) / 1000000.0 if widths else None,
        },
        "observedCertifiedAbsoluteOffsetAtExpiryMs": observed_bound / 1000000.0 if observed_bound is not None else None,
        "diagnosticNextProfileFloor": {
            "maxOneWayDelayMs": int(math.ceil(max_rtt_ms + 10.0)) if max_rtt_ms is not None else None,
            "maxClockOffsetMs": int(math.ceil(observed_bound / 1000000.0 + 5.0)) if observed_bound is not None else None,
            "warning": "Observed floors require an independent engineering margin and do not prove deterministic upper bounds."
        },
        "serverRecords": len(server_records) if server_records is not None else None,
        "errors": errors,
        "analysisValid": bool(samples) and not errors,
        "formalQualification": False,
    }
    if args.output.exists():
        raise SystemExit("refusing to overwrite analysis")
    args.output.write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(analysis, sort_keys=True))
    return 0 if analysis["analysisValid"] else 1


if __name__ == "__main__":
    sys.exit(main())

