#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import math
import pathlib
import re
import statistics


ROOT = pathlib.Path(__file__).resolve().parent
CERTIFICATE = ROOT / "sources" / "client-certificate.json"
SERVER_LOG = ROOT / "sources" / "server-raw" / "data" / "server-probes.jsonl"
SERVER_ARCHIVE = ROOT / "sources" / "rdinp-clock-server-run1-evidence.tar.gz"
SERVER_REPORTED_SEQUENCES = [1, 2, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14,
                             15, 16, 17, 18, 19, 20, 21, 24, 25]


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def wilson_interval(successes, trials, z=1.959963984540054):
    proportion = successes / float(trials)
    denominator = 1.0 + z * z / trials
    center = (proportion + z * z / (2.0 * trials)) / denominator
    radius = (z / denominator) * math.sqrt(
        proportion * (1.0 - proportion) / trials + z * z / (4.0 * trials * trials))
    return center - radius, center + radius


def svg_header(width, height, title):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' %
        (width, height, width, height),
        '<title>%s</title>' % title,
        '<rect width="100%%" height="100%%" fill="white"/>',
        '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#111} .axis{stroke:#111;stroke-width:1.5} .grid{stroke:#bbb;stroke-width:1;opacity:.35}</style>',
    ]


def write_outcome_figure(samples, missing):
    width, height = 1000, 610
    left, right = 85, 955
    top_strip = 85
    plot_top, plot_bottom = 225, 535
    max_rtt = 9.0
    x = lambda sequence: left + (sequence - 1) * (right - left) / 24.0
    y = lambda value: plot_bottom - value * (plot_bottom - plot_top) / max_rtt
    by_sequence = dict((item["sequence"], item) for item in samples)
    lines = svg_header(width, height, "Cross-host probe outcomes and successful RTT")
    lines.append('<text x="500" y="35" text-anchor="middle" font-size="19" font-weight="bold">Cross-host UDP probe outcomes (run 1)</text>')
    lines.append('<text x="85" y="67" font-size="13">Outcome strip: blue = response received; orange = 2 s timeout</text>')
    for sequence in range(1, 26):
        color = "#0072B2" if sequence in by_sequence else "#E69F00"
        lines.append('<rect x="%.1f" y="%.1f" width="18" height="18" transform="translate(-9,-9)" fill="%s" stroke="#222"/>' %
                     (x(sequence), top_strip, color))
        lines.append('<text x="%.1f" y="112" text-anchor="middle" font-size="10">%d</text>' %
                     (x(sequence), sequence))
    lines.append('<text x="500" y="139" text-anchor="middle" font-size="12">Probe sequence</text>')
    for tick in range(0, 10):
        lines.append('<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' %
                     (left, y(tick), right, y(tick)))
        lines.append('<text x="72" y="%.1f" text-anchor="end" font-size="11">%d</text>' %
                     (y(tick) + 4, tick))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, plot_bottom, right, plot_bottom))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, plot_top, left, plot_bottom))
    for sequence in range(1, 26):
        if sequence in by_sequence:
            rtt = by_sequence[sequence]["rttMs"]
            lines.append('<circle cx="%.1f" cy="%.1f" r="5" fill="#0072B2" stroke="#111"/>' %
                         (x(sequence), y(rtt)))
        else:
            yy = plot_top + 15
            xx = x(sequence)
            lines.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#D55E00" stroke-width="3"/>' %
                         (xx - 6, yy - 6, xx + 6, yy + 6))
            lines.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#D55E00" stroke-width="3"/>' %
                         (xx - 6, yy + 6, xx + 6, yy - 6))
    for sequence in (1, 5, 10, 15, 20, 25):
        lines.append('<text x="%.1f" y="558" text-anchor="middle" font-size="11">%d</text>' %
                     (x(sequence), sequence))
    lines.append('<text x="500" y="585" text-anchor="middle" font-size="13">Probe sequence</text>')
    lines.append('<text x="20" y="380" transform="rotate(-90 20 380)" text-anchor="middle" font-size="13">Successful RTT (ms)</text>')
    lines.append('<text x="950" y="205" text-anchor="end" font-size="11" fill="#D55E00">X = timeout; censored from RTT scale</text>')
    lines.append('</svg>')
    (ROOT / "figures" / "figure-01-probe-outcomes-rtt.svg").write_text("\n".join(lines), encoding="utf-8")


def write_interval_figure(samples, lower_intersection, upper_intersection, missing):
    width, height = 1000, 720
    left, right = 105, 950
    top, bottom = 65, 650
    x_min, x_max = 34.0, 49.0
    x = lambda value: left + (value - x_min) * (right - left) / (x_max - x_min)
    y = lambda sequence: top + (sequence - 1) * (bottom - top) / 24.0
    lines = svg_header(width, height, "Offset intervals from successful cross-host probes")
    lines.append('<text x="500" y="30" text-anchor="middle" font-size="19" font-weight="bold">Per-probe clock-offset intervals (run 1)</text>')
    lines.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="#56B4E9" opacity="0.22"/>' %
                 (x(lower_intersection), top - 15,
                  x(upper_intersection) - x(lower_intersection), bottom - top + 30))
    for tick in range(34, 50):
        lines.append('<line class="grid" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' %
                     (x(tick), top - 15, x(tick), bottom + 15))
        lines.append('<text x="%.1f" y="682" text-anchor="middle" font-size="11">%d</text>' %
                     (x(tick), tick))
    by_sequence = dict((item["sequence"], item) for item in samples)
    for sequence in range(1, 26):
        yy = y(sequence)
        lines.append('<text x="90" y="%.1f" text-anchor="end" font-size="10">%d</text>' %
                     (yy + 3, sequence))
        if sequence in by_sequence:
            item = by_sequence[sequence]
            lower, upper = item["lowerMs"], item["upperMs"]
            midpoint = (lower + upper) / 2.0
            lines.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#0072B2" stroke-width="3"/>' %
                         (x(lower), yy, x(upper), yy))
            lines.append('<circle cx="%.1f" cy="%.1f" r="3.5" fill="#000"/>' %
                         (x(midpoint), yy))
        else:
            lines.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="15" fill="#D55E00">×</text>' %
                         (x(x_min + 0.35), yy + 5))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, bottom + 15, right, bottom + 15))
    lines.append('<text x="525" y="708" text-anchor="middle" font-size="13">Server − client offset (ms)</text>')
    lines.append('<text x="25" y="355" transform="rotate(-90 25 355)" text-anchor="middle" font-size="13">Probe sequence</text>')
    lines.append('<text x="940" y="52" text-anchor="end" font-size="11">Shaded band = 21-sample intersection [%.3f, %.3f] ms</text>' %
                 (lower_intersection, upper_intersection))
    lines.append('</svg>')
    (ROOT / "figures" / "figure-02-offset-intervals.svg").write_text("\n".join(lines), encoding="utf-8")


def main():
    certificate = json.loads(CERTIFICATE.read_text(encoding="utf-8-sig"))
    server_rows = []
    if SERVER_LOG.is_file():
        server_rows = [json.loads(line) for line in SERVER_LOG.read_text(encoding="utf-8").splitlines()
                       if line.strip()]
    server_sequences = ([int(item["response"]["sequence"]) for item in server_rows]
                        if server_rows else SERVER_REPORTED_SEQUENCES)
    server_probe_ids = sorted(set(item["response"]["probeId"] for item in server_rows))
    missing = sorted(int(re.search(r"sample-(\d+)", item).group(1))
                     for item in certificate["errors"] if item.startswith("sample-"))
    samples = []
    rtts = []
    widths = []
    for item in certificate["samples"]:
        rtt = ((item["clientReceiveNs"] - item["clientSendNs"]) -
               (item["serverSendNs"] - item["serverReceiveNs"])) / 1000000.0
        lower = item["lowerOffsetNs"] / 1000000.0
        upper = item["upperOffsetNs"] / 1000000.0
        samples.append({"sequence": item["sequence"], "rttMs": rtt,
                        "lowerMs": lower, "upperMs": upper})
        rtts.append(rtt)
        widths.append(upper - lower)
    timeout_lower, timeout_upper = wilson_interval(len(missing), 25)
    summary = {
        "study": "RDINP cross-host clock calibration V1 run 1 failure analysis",
        "clientCertificateId": certificate["certificateId"],
        "expectedProbes": 25,
        "successfulResponses": len(samples),
        "timeoutCount": len(missing),
        "timeoutSequences": missing,
        "observedTimeoutProportion": len(missing) / 25.0,
        "timeoutProportionWilson95": [timeout_lower, timeout_upper],
        "successfulRttMs": {
            "mean": statistics.mean(rtts),
            "sampleStdDev": statistics.stdev(rtts),
            "minimum": min(rtts),
            "q1": percentile(rtts, 0.25),
            "median": statistics.median(rtts),
            "q3": percentile(rtts, 0.75),
            "maximum": max(rtts)
        },
        "intervalWidthMs": {
            "mean": statistics.mean(widths),
            "sampleStdDev": statistics.stdev(widths),
            "minimum": min(widths),
            "q1": percentile(widths, 0.25),
            "median": statistics.median(widths),
            "q3": percentile(widths, 0.75),
            "maximum": max(widths)
        },
        "intersectionOffsetMs": [
            certificate["intersectionLowerOffsetNs"] / 1000000.0,
            certificate["intersectionUpperOffsetNs"] / 1000000.0
        ],
        "diagnosticExpiryAbsoluteBoundMs":
            certificate["certifiedAbsoluteOffsetAtExpiryNs"] / 1000000.0,
        "certificateValid": certificate["valid"],
        "serverRecords": len(server_rows) if server_rows else None,
        "serverProbeIds": server_probe_ids,
        "serverReportedSequences": server_sequences,
        "crossLayerSequenceMatch": server_sequences ==
            sorted(item["sequence"] for item in samples),
        "directionalClassification": "four request-path losses; zero observed response-path losses",
        "serverRawArchivePresent": SERVER_ARCHIVE.is_file(),
        "serverArchiveSha256": (hashlib.sha256(SERVER_ARCHIVE.read_bytes()).hexdigest()
                                if SERVER_ARCHIVE.is_file() else None),
        "serverEvidenceLimitation": None if server_rows else (
            "Raw server records are absent; classification falls back to the supplied terminal transcript."),
        "formalQualification": False
    }
    (ROOT / "data-summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_outcome_figure(samples, missing)
    write_interval_figure(samples, summary["intersectionOffsetMs"][0],
                          summary["intersectionOffsetMs"][1], missing)
    hashes = {}
    for path in sorted((ROOT / "sources").rglob("*")):
        if path.is_file():
            hashes[path.relative_to(ROOT / "sources").as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ROOT / "source-hashes.json").write_text(
        json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
