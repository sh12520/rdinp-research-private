#!/usr/bin/env python3
"""Generate deterministic vector figures from the user-reported server summary."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "server-summary-user-reported.json").read_text(encoding="utf-8"))


def svg_start(width, height, title, description):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}" role="img">'.format(width, height, width, height),
        "<title>{}</title>".format(title),
        "<desc>{}</desc>".format(description),
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#202124}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd;stroke-width:1}.label{font-size:14px}.tick{font-size:12px}.value{font-size:13px;font-weight:bold}</style>',
    ]


def outcome_figure():
    width, height = 720, 430
    rows = [
        ("Assumption bound exceeded", DATA["terminalDistribution"]["ASSUMPTION_BOUND_EXCEEDED"], "#0072B2"),
        ("Resource committed", DATA["terminalDistribution"]["RESOURCE_COMMITTED"], "#009E73"),
        ("Resource rejected", DATA["terminalDistribution"]["RESOURCE_REJECTED"], "#E69F00"),
    ]
    lines = svg_start(width, height, "Day60 server diagnostic terminal coverage", "Counts across all 72 preregistered diagnostic trials; no error bars because this is a full deterministic matrix, not sampled estimates.")
    x0, y0, chart_w, chart_h = 235, 45, 420, 285
    for value in range(0, 41, 10):
        x = x0 + chart_w * value / 40.0
        lines.append('<line class="grid" x1="{0}" y1="{1}" x2="{0}" y2="{2}"/>'.format(x, y0, y0 + chart_h))
        lines.append('<text class="tick" x="{}" y="350" text-anchor="middle">{}</text>'.format(x, value))
    lines.append('<line class="axis" x1="{0}" y1="{1}" x2="{0}" y2="{2}"/>'.format(x0, y0, y0 + chart_h))
    lines.append('<line class="axis" x1="{0}" y1="{1}" x2="{2}" y2="{1}"/>'.format(x0, y0 + chart_h, x0 + chart_w))
    for index, (label, value, color) in enumerate(rows):
        y = 75 + index * 90
        bar_w = chart_w * value / 40.0
        lines.append('<text class="label" x="220" y="{}" text-anchor="end">{}</text>'.format(y + 24, label))
        lines.append('<rect x="{}" y="{}" width="{}" height="42" fill="{}"/>'.format(x0, y, bar_w, color))
        lines.append('<text class="value" x="{}" y="{}">{}</text>'.format(x0 + bar_w + 8, y + 27, value))
    lines.append('<text class="label" x="445" y="385" text-anchor="middle">Trial count (72/72 valid)</text>')
    lines.append('</svg>')
    (ROOT / "figures" / "figure-01-terminal-coverage.svg").write_text("\n".join(lines) + "\n", encoding="utf-8")


def timing_figure():
    width, height = 760, 470
    lines = svg_start(width, height, "Day60 old and candidate timing contracts", "Analytical old deadline, predicted final replay response, and candidate deadline for B=0,1,2. The dashed line shows the single aggregate maximum client elapsed time reported by the server diagnostic.")
    x0, y0, chart_w, chart_h = 85, 40, 600, 330
    for value in range(0, 401, 100):
        y = y0 + chart_h - chart_h * value / 400.0
        lines.append('<line class="grid" x1="{0}" y1="{1}" x2="{2}" y2="{1}"/>'.format(x0, y, x0 + chart_w))
        lines.append('<text class="tick" x="72" y="{}" text-anchor="end">{}</text>'.format(y + 4, value))
    lines.append('<line class="axis" x1="{0}" y1="{1}" x2="{0}" y2="{2}"/>'.format(x0, y0, y0 + chart_h))
    lines.append('<line class="axis" x1="{0}" y1="{1}" x2="{2}" y2="{1}"/>'.format(x0, y0 + chart_h, x0 + chart_w))
    colors = [("Old deadline", "oldDeadlineMs", "#D55E00"), ("Predicted final replay", "commitReplayResponseMs", "#0072B2"), ("Candidate deadline", "candidateDeadlineMs", "#009E73")]
    group_centers = [185, 385, 585]
    for group_index, row in enumerate(DATA["oldTimingCounterexamples"]):
        center = group_centers[group_index]
        for series_index, (_, key, color) in enumerate(colors):
            value = row[key]
            x = center - 54 + series_index * 54
            bar_h = chart_h * value / 400.0
            y = y0 + chart_h - bar_h
            lines.append('<rect x="{}" y="{}" width="42" height="{}" fill="{}"/>'.format(x, y, bar_h, color))
            lines.append('<text class="tick" x="{}" y="{}" text-anchor="middle">{}</text>'.format(x + 21, y - 5, value))
        lines.append('<text class="label" x="{}" y="397" text-anchor="middle">B={}</text>'.format(center, row["B"]))
    observed = DATA["maxClientElapsedMs"]
    observed_y = y0 + chart_h - chart_h * observed / 400.0
    lines.append('<line x1="{0}" y1="{1}" x2="{2}" y2="{1}" stroke="#000" stroke-width="2" stroke-dasharray="7 5"/>'.format(x0, observed_y, x0 + chart_w))
    lines.append('<text class="tick" x="{}" y="{}" text-anchor="end">server max {:.3f} ms</text>'.format(x0 + chart_w, observed_y - 6, observed))
    for index, (label, _, color) in enumerate(colors):
        x = 95 + index * 190
        lines.append('<rect x="{}" y="428" width="20" height="14" fill="{}"/><text class="tick" x="{}" y="440">{}</text>'.format(x, color, x + 27, label))
    lines.append('<text class="label" transform="translate(20 220) rotate(-90)" text-anchor="middle">Time from negotiation start (ms)</text>')
    lines.append('</svg>')
    (ROOT / "figures" / "figure-02-timing-contract.svg").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    if DATA["trials"] != 72 or DATA["validTrials"] != 72 or not DATA["valid"]:
        raise SystemExit("server diagnostic gate did not pass")
    if sum(DATA["terminalDistribution"].values()) != DATA["trials"]:
        raise SystemExit("terminal distribution does not cover all trials")
    if DATA["relayWireWeightTotal"] != 648 or DATA["kernelExperimentRuns"] != 0:
        raise SystemExit("evidence boundary mismatch")
    outcome_figure()
    timing_figure()
    print(json.dumps({
        "validTrials": DATA["validTrials"],
        "minimumGlobalDeadlineSlackMs": 300 - DATA["maxClientElapsedMs"],
        "sendJitterSlackMs": 20 - DATA["maxSendJitterNs"] / 1000000.0,
        "figures": 2,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
