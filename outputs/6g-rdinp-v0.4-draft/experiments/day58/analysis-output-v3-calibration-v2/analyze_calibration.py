#!/usr/bin/env python3
"""Produce a deterministic audit bundle for the Day58 v3 injector calibration."""

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUTPUTS = HERE.parents[3]
EVIDENCE = OUTPUTS / "day58-v3-calibration-v2-result-extracted"
VALIDATION = EVIDENCE / "data" / "calibration-validation.json"
ARCHIVE = OUTPUTS / "rdinp-day58-v3-calibration-20260917-v2-result.tar.gz"
FIGURES = HERE / "figures"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def expected_packets(direction, count):
    # tcpdump runs on the router's Linux "any" interface. A forwarded packet is
    # recorded once on ingress and once on egress; a packet dropped in the
    # router is recorded only on ingress.
    return 16 - (3 * count if direction == "REQUEST" else count)


def esc(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_start(width, height, title):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'.format(width, height, width, height),
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="36" y="38" font-family="Arial, sans-serif" font-size="22" font-weight="700" fill="#172033">{}</text>'.format(esc(title)),
    ]


def write_packet_figure(rows):
    width, height = 860, 500
    left, right, top, bottom = 90, 45, 92, 70
    plot_w, plot_h = width - left - right, height - top - bottom
    xmax, ymax = 3, 17
    x = lambda n: left + n * plot_w / xmax
    y = lambda n: top + plot_h - n * plot_h / ymax
    svg = svg_start(width, height, "Exact PCAP records: observed equals the topology oracle")
    for tick in range(0, 17, 2):
        yy = y(tick)
        svg.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#e5e7eb"/>'.format(left, yy, width-right, yy))
        svg.append('<text x="{}" y="{}" text-anchor="end" font-family="Arial" font-size="12" fill="#526072">{}</text>'.format(left-10, yy+4, tick))
    for tick in range(4):
        xx = x(tick)
        svg.append('<text x="{}" y="{}" text-anchor="middle" font-family="Arial" font-size="13" fill="#334155">{}</text>'.format(xx, height-bottom+25, tick))
    svg.append('<text x="{}" y="{}" text-anchor="middle" font-family="Arial" font-size="13" fill="#334155">programmed initial drops N</text>'.format(left+plot_w/2, height-18))
    svg.append('<text transform="translate(22,{}) rotate(-90)" text-anchor="middle" font-family="Arial" font-size="13" fill="#334155">PCAP packet records</text>'.format(top+plot_h/2))
    colors = {"REQUEST": "#2563eb", "RESPONSE": "#dc2626"}
    offsets = {1: -7, 2: 0, 3: 7}
    for direction in ("REQUEST", "RESPONSE"):
        points = [(x(n), y(expected_packets(direction, n))) for n in range(4)]
        svg.append('<polyline points="{}" fill="none" stroke="{}" stroke-width="3"/>'.format(" ".join("{},{}".format(a,b) for a,b in points), colors[direction]))
        for row in rows:
            if row["direction"] != direction:
                continue
            xx = x(row["N"]) + offsets[row["replicate"]]
            yy = y(row["pcapPacketCount"])
            svg.append('<circle cx="{}" cy="{}" r="4.5" fill="{}" stroke="#fff" stroke-width="1"/>'.format(xx, yy, colors[direction]))
    svg.append('<line x1="590" y1="67" x2="625" y2="67" stroke="#2563eb" stroke-width="3"/><text x="633" y="71" font-family="Arial" font-size="12">REQUEST</text>')
    svg.append('<line x1="700" y1="67" x2="735" y2="67" stroke="#dc2626" stroke-width="3"/><text x="743" y="71" font-family="Arial" font-size="12">RESPONSE</text>')
    svg.append('</svg>')
    (FIGURES / "figure-01-exact-pcap-counts.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def write_gate_figure(rows):
    width, height = 820, 500
    svg = svg_start(width, height, "All 24 calibration trials pass all semantic and evidence gates")
    labels = []
    for count in range(4):
        for direction in ("REQUEST", "RESPONSE"):
            labels.append("N={} {}".format(count, direction))
    x0, y0, cw, ch = 220, 78, 165, 44
    for col, rep in enumerate((1, 2, 3)):
        svg.append('<text x="{}" y="68" text-anchor="middle" font-family="Arial" font-size="13" font-weight="700" fill="#334155">R{}</text>'.format(x0+col*cw+cw/2, rep))
    lookup = {(r["N"], r["direction"], r["replicate"]): r for r in rows}
    for idx, label in enumerate(labels):
        count = idx // 2
        direction = "REQUEST" if idx % 2 == 0 else "RESPONSE"
        yy = y0 + idx * ch
        svg.append('<text x="205" y="{}" text-anchor="end" font-family="Arial" font-size="13" fill="#334155">{}</text>'.format(yy+28, label))
        for col, rep in enumerate((1, 2, 3)):
            row = lookup[(count, direction, rep)]
            color = "#16a34a" if row["valid"] else "#dc2626"
            text_value = "PASS" if row["valid"] else "FAIL"
            xx = x0 + col*cw
            svg.append('<rect x="{}" y="{}" width="150" height="34" rx="6" fill="{}" opacity="0.92"/>'.format(xx, yy+5, color))
            svg.append('<text x="{}" y="{}" text-anchor="middle" font-family="Arial" font-size="12" font-weight="700" fill="#fff">{}</text>'.format(xx+75, yy+27, text_value))
    svg.append('</svg>')
    (FIGURES / "figure-02-trial-gates.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def write_capture_figure(rows):
    width, height = 980, 560
    left, right, top, bottom = 70, 35, 75, 190
    plot_w, plot_h = width-left-right, height-top-bottom
    svg = svg_start(width, height, "Tcpdump accounting delta (received by filter minus captured)")
    baseline = top + plot_h
    svg.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#475569"/>'.format(left, baseline, width-right, baseline))
    bar_w = plot_w / len(rows) * 0.68
    for idx, row in enumerate(rows):
        xx = left + (idx + 0.5) * plot_w / len(rows)
        delta = row["receivedMinusCaptured"]
        hh = delta * (plot_h * 0.72)
        color = "#f59e0b" if delta else "#94a3b8"
        svg.append('<rect x="{}" y="{}" width="{}" height="{}" fill="{}"/>'.format(xx-bar_w/2, baseline-hh, bar_w, max(2, hh), color))
        svg.append('<text transform="translate({},{}) rotate(-60)" text-anchor="end" font-family="Arial" font-size="9" fill="#475569">{}</text>'.format(xx+2, baseline+16, esc(row["trialId"])))
        if delta:
            svg.append('<text x="{}" y="{}" text-anchor="middle" font-family="Arial" font-size="13" font-weight="700" fill="#b45309">+{}</text>'.format(xx, baseline-hh-8, delta))
    svg.append('<text x="{}" y="{}" font-family="Arial" font-size="12" fill="#475569">23 trials: 0; one trial: +1. All 24 PCAPs still contain the exact oracle-derived record count.</text>'.format(left, height-18))
    svg.append('</svg>')
    (FIGURES / "figure-03-capture-accounting.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    rows = []
    for trial in validation["trials"]:
        row = dict(trial)
        row["expectedPcapPacketCount"] = expected_packets(row["direction"], row["N"])
        row["pcapExact"] = row["pcapPacketCount"] == row["expectedPcapPacketCount"]
        row["receivedMinusCaptured"] = row["tcpdump"]["received"] - row["tcpdump"]["captured"]
        rows.append(row)

    if not validation["valid"] or len(rows) != 24:
        raise SystemExit("frozen validation is not a complete 24/24 pass")
    if not all(row["pcapExact"] for row in rows):
        raise SystemExit("one or more PCAP counts violate the topology oracle")

    fields = [
        "trialId", "N", "direction", "replicate", "dropCounter",
        "expectedPcapPacketCount", "pcapPacketCount", "pcapExact",
        "captured", "received", "dropped", "receivedMinusCaptured", "valid",
    ]
    with (HERE / "trial-summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "trialId": row["trialId"], "N": row["N"], "direction": row["direction"],
                "replicate": row["replicate"], "dropCounter": row["dropCounter"],
                "expectedPcapPacketCount": row["expectedPcapPacketCount"],
                "pcapPacketCount": row["pcapPacketCount"], "pcapExact": row["pcapExact"],
                "captured": row["tcpdump"]["captured"], "received": row["tcpdump"]["received"],
                "dropped": row["tcpdump"]["dropped"],
                "receivedMinusCaptured": row["receivedMinusCaptured"], "valid": row["valid"],
            })

    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["N"], row["direction"])].append(row)
    with (HERE / "cell-summary.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = ["N", "direction", "validTrials", "trials", "dropCounters", "pcapCounts", "expectedPcapCount"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for key in sorted(grouped):
            group = grouped[key]
            writer.writerow({
                "N": key[0], "direction": key[1], "validTrials": sum(r["valid"] for r in group),
                "trials": len(group), "dropCounters": ",".join(str(r["dropCounter"]) for r in group),
                "pcapCounts": ",".join(str(r["pcapPacketCount"]) for r in group),
                "expectedPcapCount": group[0]["expectedPcapPacketCount"],
            })

    audit = {
        "archive": {"path": str(ARCHIVE), "bytes": ARCHIVE.stat().st_size, "sha256": sha256(ARCHIVE)},
        "validation": {"path": str(VALIDATION), "sha256": sha256(VALIDATION), "valid": validation["valid"]},
        "trialCount": len(rows),
        "validTrials": sum(row["valid"] for row in rows),
        "exactPcapTrials": sum(row["pcapExact"] for row in rows),
        "pcapPacketTotal": sum(row["pcapPacketCount"] for row in rows),
        "tcpdump": {
            "captured": sum(row["tcpdump"]["captured"] for row in rows),
            "received": sum(row["tcpdump"]["received"] for row in rows),
            "dropped": sum(row["tcpdump"]["dropped"] for row in rows),
            "accountingDeltaTrials": [row["trialId"] for row in rows if row["receivedMinusCaptured"] != 0],
        },
        "decision": "CALIBRATION_PASS_PROTOCOL_MATRIX_AUTHORIZED",
    }
    (HERE / "analysis-data.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_packet_figure(rows)
    write_gate_figure(rows)
    write_capture_figure(rows)
    print(json.dumps(audit, sort_keys=True))


if __name__ == "__main__":
    main()
