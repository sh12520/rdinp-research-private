#!/usr/bin/env python3
"""Strict, deterministic analysis for the Day58 v3 protocol matrix."""

import csv
import hashlib
import json
import statistics
import struct
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUTPUTS = HERE.parents[3]
EVIDENCE = OUTPUTS / "day58-v3-protocol-result-extracted"
MATRIX = EVIDENCE / "data" / "kernel-matrix"
VALIDATION = EVIDENCE / "data" / "matrix-validation.json"
ARCHIVE = OUTPUTS / "rdinp-day58-v3-protocol-result.tar.gz"
FIGURES = HERE / "figures"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def esc(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def describe(values):
    values = list(values)
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "sd": statistics.stdev(values) if len(values) > 1 else 0,
        "median": statistics.median(values),
        "min": ordered[0],
        "max": ordered[-1],
    }


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def pcap_relative_packet_times_ms(path):
    raw = path.read_bytes()
    if raw[:4] == b"\xd4\xc3\xb2\xa1":
        endian, scale = "<", 1000000.0
    elif raw[:4] == b"\x4d\x3c\xb2\xa1":
        endian, scale = "<", 1000000000.0
    elif raw[:4] == b"\xa1\xb2\xc3\xd4":
        endian, scale = ">", 1000000.0
    elif raw[:4] == b"\xa1\xb2\x3c\x4d":
        endian, scale = ">", 1000000000.0
    else:
        raise ValueError("unsupported pcap magic")
    offset = 24
    timestamps = []
    while offset < len(raw):
        seconds, fraction, included, _original = struct.unpack_from(endian + "IIII", raw, offset)
        offset += 16 + included
        timestamps.append(seconds + fraction / scale)
    first = timestamps[0]
    return [round((value - first) * 1000.0, 6) for value in timestamps]


def svg_start(width, height):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'.format(width, height, width, height),
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]


def write_semantic_matrix(rows):
    width, height = 900, 670
    svg = svg_start(width, height)
    svg.append('<text x="36" y="38" font-family="Arial" font-size="22" font-weight="700" fill="#172033">Deterministic terminal oracle: 36/36 trials pass</text>')
    labels = []
    for bounded in range(3):
        for direction in ("REQUEST", "RESPONSE"):
            for case in ("IN_BOUND", "B_PLUS_ONE"):
                labels.append((bounded, direction, case))
    lookup = {(r["B"], r["direction"], r["contractCase"], r["replicate"]): r for r in rows}
    x0, y0, cell_w, cell_h = 360, 72, 160, 46
    for col, rep in enumerate((1, 2, 3)):
        svg.append('<text x="{}" y="64" text-anchor="middle" font-family="Arial" font-size="13" font-weight="700" fill="#334155">R{}</text>'.format(x0 + col * cell_w + 70, rep))
    for index, (bounded, direction, case) in enumerate(labels):
        yy = y0 + index * cell_h
        label = "B={} {} {}".format(bounded, direction, case)
        svg.append('<text x="345" y="{}" text-anchor="end" font-family="Arial" font-size="12" fill="#334155">{}</text>'.format(yy + 29, esc(label)))
        for col, rep in enumerate((1, 2, 3)):
            row = lookup[(bounded, direction, case, rep)]
            xx = x0 + col * cell_w
            terminal = "ACCEPT" if row["observedOutcome"] == "RESPONSE_ACCEPTED" else "BOUND EXIT"
            color = "#0072B2" if terminal == "ACCEPT" else "#E69F00"
            svg.append('<rect x="{}" y="{}" width="140" height="35" rx="6" fill="{}"/>'.format(xx, yy + 6, color))
            svg.append('<text x="{}" y="{}" text-anchor="middle" font-family="Arial" font-size="11" font-weight="700" fill="#fff">{}</text>'.format(xx + 70, yy + 29, terminal))
    svg.append('</svg>')
    (FIGURES / "figure-01-semantic-boundary.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def write_timing_figure(rows):
    width, height = 980, 520
    svg = svg_start(width, height)
    svg.append('<text x="36" y="38" font-family="Arial" font-size="22" font-weight="700" fill="#172033">Local timing utilization (100% is the failure threshold)</text>')
    panels = [
        ("Maximum send-dispatch jitter", rows, "maxSendJitterNs", "#0072B2"),
        ("Negative-terminal guard jitter", [r for r in rows if r["guardDispatchJitterNs"] is not None], "guardDispatchJitterNs", "#E69F00"),
    ]
    for panel_index, (title, panel_rows, key, color) in enumerate(panels):
        left = 75 + panel_index * 485
        top, plot_w, plot_h = 95, 405, 310
        svg.append('<text x="{}" y="72" font-family="Arial" font-size="15" font-weight="700" fill="#334155">{}</text>'.format(left, title))
        for tick in (0, 0.5, 1.0, 1.5, 2.0):
            yy = top + plot_h - tick / 2.0 * plot_h
            svg.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#e5e7eb"/>'.format(left, yy, left + plot_w, yy))
            svg.append('<text x="{}" y="{}" text-anchor="end" font-family="Arial" font-size="11" fill="#526072">{:.1f}%</text>'.format(left - 8, yy + 4, tick))
        count = len(panel_rows)
        for index, row in enumerate(panel_rows):
            utilization = row[key] / 20000000.0 * 100.0
            xx = left + (index + 0.5) * plot_w / count
            yy = top + plot_h - utilization / 2.0 * plot_h
            svg.append('<circle cx="{}" cy="{}" r="4" fill="{}" opacity="0.85"/>'.format(xx, yy, color))
        maximum = max(row[key] for row in panel_rows) / 20000000.0 * 100.0
        svg.append('<text x="{}" y="{}" font-family="Arial" font-size="12" fill="#334155">n={}; maximum={:.3f}% of bound</text>'.format(left, top + plot_h + 28, count, maximum))
    svg.append('<text x="36" y="492" font-family="Arial" font-size="12" fill="#475569">The 20 ms candidate bounds lie at 100%; the displayed 0–2% range makes the observed scheduling variation visible.</text>')
    svg.append('</svg>')
    (FIGURES / "figure-02-local-timing.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def write_pcap_figure(rows):
    width, height = 1080, 520
    svg = svg_start(width, height)
    svg.append('<text x="36" y="38" font-family="Arial" font-size="22" font-weight="700" fill="#172033">Exact PCAP oracle: observed records equal expected records</text>')
    groups = []
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["B"], row["direction"], row["contractCase"])].append(row)
    for key in sorted(grouped, key=lambda x: (x[0], x[1], x[2])):
        groups.append((key, grouped[key]))
    left, right, top, bottom = 75, 30, 80, 135
    plot_w, plot_h = width - left - right, height - top - bottom
    for tick in range(0, 11, 2):
        yy = top + plot_h - tick / 10.0 * plot_h
        svg.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#e5e7eb"/>'.format(left, yy, width - right, yy))
        svg.append('<text x="{}" y="{}" text-anchor="end" font-family="Arial" font-size="11" fill="#526072">{}</text>'.format(left - 8, yy + 4, tick))
    for index, (key, group) in enumerate(groups):
        xx = left + (index + 0.5) * plot_w / len(groups)
        expected = group[0]["expectedPcapPacketCount"]
        bar_h = expected / 10.0 * plot_h
        color = "#56B4E9" if key[1] == "REQUEST" else "#D55E00"
        svg.append('<rect x="{}" y="{}" width="46" height="{}" fill="{}" opacity="0.35"/>'.format(xx - 23, top + plot_h - bar_h, bar_h, color))
        for rep, row in enumerate(sorted(group, key=lambda r: r["replicate"])):
            yy = top + plot_h - row["pcapPacketCount"] / 10.0 * plot_h
            svg.append('<circle cx="{}" cy="{}" r="4.5" fill="{}" stroke="#fff"/>'.format(xx + (rep - 1) * 8, yy, color))
        label = "B{} {} {}".format(key[0], key[1][0], "IN" if key[2] == "IN_BOUND" else "B+1")
        svg.append('<text transform="translate({},{}) rotate(-55)" text-anchor="end" font-family="Arial" font-size="10" fill="#475569">{}</text>'.format(xx + 2, top + plot_h + 20, label))
    svg.append('<text transform="translate(22,{}) rotate(-90)" text-anchor="middle" font-family="Arial" font-size="13" fill="#334155">packet records per trial</text>'.format(top + plot_h / 2))
    svg.append('<text x="{}" y="{}" font-family="Arial" font-size="12" fill="#475569">Bars: preregistered oracle; dots: R1/R2/R3. All dots coincide with their oracle.</text>'.format(left, height - 18))
    svg.append('</svg>')
    (FIGURES / "figure-03-exact-pcap-oracle.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def write_response_latency_figure(rows):
    accepted = [row for row in rows if row["responseLatencyNs"] is not None]
    width, height = 900, 500
    svg = svg_start(width, height)
    svg.append('<text x="36" y="38" font-family="Arial" font-size="22" font-weight="700" fill="#172033">Accepted-response latency remains below the 30 ms candidate bound</text>')
    left, right, top, bottom = 80, 35, 75, 105
    plot_w, plot_h = width - left - right, height - top - bottom
    for tick in (0, 5, 10, 15, 20, 25, 30):
        yy = top + plot_h - tick / 30.0 * plot_h
        style = 'stroke="#000" stroke-dasharray="6 5"' if tick == 30 else 'stroke="#e5e7eb"'
        svg.append('<line x1="{}" y1="{}" x2="{}" y2="{}" {}/>'.format(left, yy, width - right, yy, style))
        svg.append('<text x="{}" y="{}" text-anchor="end" font-family="Arial" font-size="11" fill="#526072">{}</text>'.format(left - 8, yy + 4, tick))
    colors = {"REQUEST": "#0072B2", "RESPONSE": "#D55E00"}
    for index, row in enumerate(accepted):
        xx = left + (index + 0.5) * plot_w / len(accepted)
        latency_ms = row["responseLatencyNs"] / 1000000.0
        yy = top + plot_h - latency_ms / 30.0 * plot_h
        svg.append('<circle cx="{}" cy="{}" r="5" fill="{}"/>'.format(xx, yy, colors[row["direction"]]))
        label = "B{} {} R{}".format(row["B"], row["direction"][0], row["replicate"])
        svg.append('<text transform="translate({},{}) rotate(-55)" text-anchor="end" font-family="Arial" font-size="9" fill="#475569">{}</text>'.format(xx + 2, top + plot_h + 18, label))
    svg.append('<text transform="translate(24,{}) rotate(-90)" text-anchor="middle" font-family="Arial" font-size="13" fill="#334155">final-send to matching response (ms)</text>'.format(top + plot_h / 2))
    svg.append('<circle cx="620" cy="61" r="5" fill="#0072B2"/><text x="632" y="65" font-family="Arial" font-size="12">REQUEST loss</text>')
    svg.append('<circle cx="745" cy="61" r="5" fill="#D55E00"/><text x="757" y="65" font-family="Arial" font-size="12">RESPONSE loss</text>')
    svg.append('</svg>')
    (FIGURES / "figure-04-response-latency.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    if not validation["valid"] or validation["errors"] or validation["expectedTrials"] != 36:
        raise SystemExit("frozen validation is not a complete pass")

    rows = []
    for trial in validation["trials"]:
        client = read_jsonl(MATRIX / (trial["trialId"] + ".client.jsonl"))
        schedule = next(item for item in client if item.get("event") == "CLIENT_SCHEDULE")
        terminal = next(item for item in client if item.get("event") == "CLIENT_TERMINAL")
        sends = [item for item in client if item.get("event") == "CLIENT_SEND"]
        responses = [item for item in client if item.get("event") == "CLIENT_MATCHING_RESPONSE"]
        response_latency = None
        response_guard_slack = None
        if responses:
            accepted_attempt = terminal["acceptedResponseAttempt"]
            send = next(item for item in sends if item["attempt"] == accepted_attempt)
            response = next(item for item in responses if item["attempt"] == accepted_attempt)
            response_latency = response["atNs"] - send["atNs"]
            response_guard_slack = schedule["responseGuardNs"] - response["atNs"]
        row = dict(trial)
        row.update({
            "responseLatencyNs": response_latency,
            "responseGuardSlackNs": response_guard_slack,
            "terminalDeadlineSlackNs": terminal["terminalDeadlineNs"] - terminal["atNs"],
            "sendJitterNs": [item["sendJitterNs"] for item in sends],
        })
        rows.append(row)

    fields = [
        "trialId", "B", "direction", "contractCase", "replicate", "expectedOutcome", "observedOutcome",
        "attemptsSent", "acceptedResponseAttempt", "dropCounter", "expectedPcapPacketCount", "pcapPacketCount",
        "captured", "received", "dropped", "maxSendJitterNs", "guardDispatchJitterNs", "responseLatencyNs",
        "responseGuardSlackNs", "terminalDeadlineSlackNs", "valid",
    ]
    with (HERE / "trial-summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "trialId": row["trialId"], "B": row["B"], "direction": row["direction"],
                "contractCase": row["contractCase"], "replicate": row["replicate"],
                "expectedOutcome": row["expectedOutcome"], "observedOutcome": row["observedOutcome"],
                "attemptsSent": row["attemptsSent"], "acceptedResponseAttempt": row["acceptedResponseAttempt"],
                "dropCounter": row["dropCounter"], "expectedPcapPacketCount": row["expectedPcapPacketCount"],
                "pcapPacketCount": row["pcapPacketCount"], "captured": row["tcpdump"]["captured"],
                "received": row["tcpdump"]["received"], "dropped": row["tcpdump"]["dropped"],
                "maxSendJitterNs": row["maxSendJitterNs"], "guardDispatchJitterNs": row["guardDispatchJitterNs"],
                "responseLatencyNs": row["responseLatencyNs"], "responseGuardSlackNs": row["responseGuardSlackNs"],
                "terminalDeadlineSlackNs": row["terminalDeadlineSlackNs"], "valid": row["valid"],
            })

    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["B"], row["direction"], row["contractCase"])].append(row)
    with (HERE / "cell-summary.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = ["B", "direction", "contractCase", "validTrials", "trials", "outcome", "pcapExpected", "pcapObserved", "maxSendJitterMeanNs", "maxSendJitterMaxNs", "responseLatencyMeanNs", "guardJitterMeanNs"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for key in sorted(grouped):
            group = grouped[key]
            response_values = [r["responseLatencyNs"] for r in group if r["responseLatencyNs"] is not None]
            guard_values = [r["guardDispatchJitterNs"] for r in group if r["guardDispatchJitterNs"] is not None]
            writer.writerow({
                "B": key[0], "direction": key[1], "contractCase": key[2],
                "validTrials": sum(r["valid"] for r in group), "trials": len(group),
                "outcome": group[0]["observedOutcome"], "pcapExpected": group[0]["expectedPcapPacketCount"],
                "pcapObserved": ",".join(str(r["pcapPacketCount"]) for r in group),
                "maxSendJitterMeanNs": statistics.mean(r["maxSendJitterNs"] for r in group),
                "maxSendJitterMaxNs": max(r["maxSendJitterNs"] for r in group),
                "responseLatencyMeanNs": statistics.mean(response_values) if response_values else "",
                "guardJitterMeanNs": statistics.mean(guard_values) if guard_values else "",
            })

    max_send = max(rows, key=lambda r: r["maxSendJitterNs"])
    guard_rows = [r for r in rows if r["guardDispatchJitterNs"] is not None]
    max_guard = max(guard_rows, key=lambda r: r["guardDispatchJitterNs"])
    latency_rows = [r for r in rows if r["responseLatencyNs"] is not None]
    max_latency = max(latency_rows, key=lambda r: r["responseLatencyNs"])
    audit = {
        "archive": {"bytes": ARCHIVE.stat().st_size, "sha256": sha256(ARCHIVE)},
        "validationSha256": sha256(VALIDATION),
        "trials": len(rows), "validTrials": sum(r["valid"] for r in rows),
        "terminalOutcomes": {
            "RESPONSE_ACCEPTED": sum(r["observedOutcome"] == "RESPONSE_ACCEPTED" for r in rows),
            "ASSUMPTION_BOUND_EXCEEDED": sum(r["observedOutcome"] == "ASSUMPTION_BOUND_EXCEEDED" for r in rows),
        },
        "pcap": {
            "records": sum(r["pcapPacketCount"] for r in rows),
            "captured": sum(r["tcpdump"]["captured"] for r in rows),
            "received": sum(r["tcpdump"]["received"] for r in rows),
            "dropped": sum(r["tcpdump"]["dropped"] for r in rows),
        },
        "maxSendJitterNs": {"value": max_send["maxSendJitterNs"], "trialId": max_send["trialId"]},
        "maxGuardDispatchJitterNs": {"value": max_guard["guardDispatchJitterNs"], "trialId": max_guard["trialId"]},
        "maxResponseLatencyNs": {"value": max_latency["responseLatencyNs"], "trialId": max_latency["trialId"]},
        "coldStartDiagnostic": {
            "firstTrialId": "D58V3-B0-REQUEST-IN_BOUND-R1",
            "firstTrialPcapRelativeMs": pcap_relative_packet_times_ms(MATRIX / "D58V3-B0-REQUEST-IN_BOUND-R1.pcap"),
            "nextReplicatePcapRelativeMs": pcap_relative_packet_times_ms(MATRIX / "D58V3-B0-REQUEST-IN_BOUND-R2.pcap"),
            "maxResponseLatencyExcludingFirstTrialNs": max(r["responseLatencyNs"] for r in latency_rows if r["trialId"] != "D58V3-B0-REQUEST-IN_BOUND-R1"),
        },
        "descriptive": {
            "trialMaxSendJitterNs": describe(r["maxSendJitterNs"] for r in rows),
            "allSendJitterNs": describe(value for r in rows for value in r["sendJitterNs"]),
            "guardDispatchJitterNs": describe(r["guardDispatchJitterNs"] for r in guard_rows),
            "acceptedResponseLatencyNs": describe(r["responseLatencyNs"] for r in latency_rows),
            "negativeTerminalDeadlineSlackNs": describe(r["terminalDeadlineSlackNs"] for r in guard_rows),
            "acceptedResponseGuardSlackNs": describe(r["responseGuardSlackNs"] for r in latency_rows),
        },
        "decision": "FORMAL_V3_MATRIX_PASS",
    }
    (HERE / "analysis-data.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_semantic_matrix(rows)
    write_timing_figure(rows)
    write_pcap_figure(rows)
    write_response_latency_figure(rows)
    print(json.dumps(audit, sort_keys=True))


if __name__ == "__main__":
    main()
