#!/usr/bin/env python3
"""Build the two SVG figures for this descriptive sensitivity bundle."""

from __future__ import annotations

import json
from pathlib import Path


BUNDLE = Path(__file__).resolve().parent
ROOT = BUNDLE.parents[1]
ROWS_PATH = ROOT / "outputs" / "6g-rdinp-v0.4-draft" / "experiments" / "day55" / "data" / "absolute-scheduler-results.jsonl"
RECONCILIATION = ROOT / "outputs" / "rdinp-day55-v3b0-scheduler-freshness-reconciliation-20260923.json"


def svg_header(title: str, subtitle: str, width: int, height: int) -> list:
    return [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'.format(width, height, width, height),
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        '<text x="48" y="40" font-family="Segoe UI,Arial,sans-serif" font-size="23" font-weight="700" fill="#111827">{}</text>'.format(title),
        '<text x="48" y="67" font-family="Segoe UI,Arial,sans-serif" font-size="13" fill="#4b5563">{}</text>'.format(subtitle),
    ]


def save_new(name: str, lines: list) -> None:
    path = BUNDLE / "figures" / name
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise SystemExit("refusing to overwrite figure: {}".format(path))
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines + ["</svg>"]))


def load_rows():
    with ROWS_PATH.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def make_ecdf(send_values, guard_values):
    width, height = 980, 580
    left, right, top, bottom = 92, 920, 105, 455
    plot_w, plot_h = right - left, bottom - top

    def xmap(value):
        return left + float(value) / 85.0 * plot_w

    def ymap(value):
        return bottom - float(value) * plot_h

    lines = svg_header(
        "Day55 observed scheduler jitter (empirical CDF)",
        "Per-execution send maximum (n=176) and terminal guard dispatch (n=76); Windows localhost only",
        width, height,
    )
    for tick in (0, 0.25, 0.5, 0.75, 1.0):
        y = ymap(tick)
        lines.append('<line x1="{}" y1="{:.1f}" x2="{}" y2="{:.1f}" stroke="#e5e7eb"/>'.format(left, y, right, y))
        lines.append('<text x="{}" y="{:.1f}" text-anchor="end" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#4b5563">{:.2f}</text>'.format(left - 12, y + 4, tick))
    for tick in (0, 20, 40, 60, 80):
        x = xmap(tick)
        lines.append('<line x1="{:.1f}" y1="{}" x2="{:.1f}" y2="{}" stroke="#f3f4f6"/>'.format(x, top, x, bottom))
        lines.append('<text x="{:.1f}" y="{}" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#4b5563">{}</text>'.format(x, bottom + 23, tick))
    threshold_x = xmap(20)
    lines.append('<line x1="{:.1f}" y1="{}" x2="{:.1f}" y2="{}" stroke="#dc2626" stroke-width="2" stroke-dasharray="7 5"/>'.format(threshold_x, top, threshold_x, bottom))
    lines.append('<text x="{:.1f}" y="{}" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="11" fill="#b91c1c">Day55 diagnostic 20 ms</text>'.format(threshold_x, top - 10))
    lines.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#374151" stroke-width="1.4"/>'.format(left, bottom, right, bottom))
    lines.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#374151" stroke-width="1.4"/>'.format(left, top, left, bottom))
    lines.append('<text x="{}" y="{}" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="14" fill="#111827">Observed delay (ms)</text>'.format((left + right) / 2, bottom + 55))
    lines.append('<text x="25" y="{}" transform="rotate(-90 25 {})" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="14" fill="#111827">Empirical cumulative fraction</text>'.format((top + bottom) / 2, (top + bottom) / 2))

    def ecdf_path(values):
        ordered = sorted(values)
        coords = [(xmap(0), ymap(0))]
        cumulative = 0
        i = 0
        while i < len(ordered):
            value = ordered[i]
            j = i + 1
            while j < len(ordered) and ordered[j] == value:
                j += 1
            x = xmap(value)
            coords.append((x, ymap(float(cumulative) / len(ordered))))
            cumulative = j
            coords.append((x, ymap(float(cumulative) / len(ordered))))
            i = j
        return " ".join("{:.1f},{:.1f}".format(x, y) for x, y in coords)

    lines.append('<polyline points="{}" fill="none" stroke="#0072B2" stroke-width="3"/>'.format(ecdf_path(send_values)))
    lines.append('<polyline points="{}" fill="none" stroke="#D55E00" stroke-width="3"/>'.format(ecdf_path(guard_values)))
    lines.append('<line x1="630" y1="505" x2="666" y2="505" stroke="#0072B2" stroke-width="3"/><text x="674" y="510" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#111827">Send max per execution (n=176; max 46.515 ms)</text>')
    lines.append('<line x1="630" y1="530" x2="666" y2="530" stroke="#D55E00" stroke-width="3"/><text x="674" y="535" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#111827">Final-guard dispatch (n=76; max 76.850 ms)</text>')
    lines.append('<text x="48" y="565" font-family="Segoe UI,Arial,sans-serif" font-size="11" fill="#6b7280">Descriptive finite-sample observations; curves are not confidence bounds or WCET estimates.</text>')
    return lines


def make_freshness_curve(reconciliation):
    model = reconciliation["v3b0CandidateMidArithmetic"]
    width, height = 980, 590
    left, right, top, bottom = 100, 900, 100, 455
    plot_w, plot_h = right - left, bottom - top
    xmin, xmax, ymin, ymax = 0.0, 100.0, 7900.0, 8100.0
    validity = int(model["certificateValidityNs"])
    rho = int(model["relativeDriftPpb"])
    guard = int(model["freshnessGuardNs"])
    base_age = int(model["baseClientCompletionAgeNs"])
    minimum = int(model["minimumRemainingValidityNs"])

    def remaining_ms(extra_ms):
        age_ns = base_age + int(round(extra_ms * 1_000_000))
        drift = (age_ns * rho + 999_999_999) // 1_000_000_000
        return (validity - age_ns - drift - guard) / 1_000_000.0

    def xmap(value):
        return left + (float(value) - xmin) / (xmax - xmin) * plot_w

    def ymap(value):
        return top + (ymax - float(value)) / (ymax - ymin) * plot_h

    lines = svg_header(
        "V3-B0 MID freshness margin vs hypothetical extra age reserve",
        "Candidate arithmetic only: target 1,000 ms; J=25 ms; A=9; RTO=80 ms; drift=100,000 ppb; guard=200 ms",
        width, height,
    )
    for tick in (7900, 7950, 8000, 8050, 8100):
        y = ymap(tick)
        color = "#dc2626" if tick == 8000 else "#e5e7eb"
        stroke = "2" if tick == 8000 else "1"
        dash = ' stroke-dasharray="7 5"' if tick == 8000 else ""
        lines.append('<line x1="{}" y1="{:.1f}" x2="{}" y2="{:.1f}" stroke="{}" stroke-width="{}"{}/>'.format(left, y, right, y, color, stroke, dash))
        lines.append('<text x="{}" y="{:.1f}" text-anchor="end" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#4b5563">{}</text>'.format(left - 12, y + 4, tick))
    for tick in (0, 20, 40, 60, 80, 100):
        x = xmap(tick)
        lines.append('<line x1="{:.1f}" y1="{}" x2="{:.1f}" y2="{}" stroke="#f3f4f6"/>'.format(x, top, x, bottom))
        lines.append('<text x="{:.1f}" y="{}" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#4b5563">{}</text>'.format(x, bottom + 23, tick))
    lines.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#374151" stroke-width="1.4"/>'.format(left, bottom, right, bottom))
    lines.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#374151" stroke-width="1.4"/>'.format(left, top, left, bottom))
    lines.append('<text x="{}" y="{}" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="14" fill="#111827">Hypothetical one-time extra age reserve (ms)</text>'.format((left + right) / 2, bottom + 55))
    lines.append('<text x="24" y="{}" transform="rotate(-90 24 {})" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="14" fill="#111827">Remaining validity after guard (ms)</text>'.format((top + bottom) / 2, (top + bottom) / 2))
    lines.append('<text x="{}" y="{:.1f}" font-family="Segoe UI,Arial,sans-serif" font-size="12" fill="#b91c1c">8,000 ms admission threshold</text>'.format(right - 175, ymap(8000) - 8))

    curve_points = []
    for i in range(201):
        x = xmin + (xmax - xmin) * i / 200.0
        curve_points.append((xmap(x), ymap(remaining_ms(x))))
    lines.append('<polyline points="{}" fill="none" stroke="#0072B2" stroke-width="3"/>'.format(" ".join("{:.1f},{:.1f}".format(x, y) for x, y in curve_points)))

    examples = model["sensitivityExamplesNotBounds"]
    marks = [
        (examples[0]["observedValueMs"], "#D55E00", "Day55 send max 46.515 ms (observed; not a bound)"),
        (model["largestOneTimeAdditionalAgeReserveNsThatStillPasses"] / 1_000_000.0, "#111827", "Arithmetic limit 54.820017 ms"),
        (examples[1]["observedValueMs"], "#CC79A7", "Day55 guard max 76.850 ms (observed; not a bound)"),
    ]
    for value, color, label in marks:
        x = xmap(value)
        y = ymap(remaining_ms(value))
        lines.append('<line x1="{:.1f}" y1="{}" x2="{:.1f}" y2="{}" stroke="{}" stroke-width="1.7" stroke-dasharray="5 4"/>'.format(x, top, x, bottom, color))
        lines.append('<circle cx="{:.1f}" cy="{:.1f}" r="5" fill="{}" stroke="#ffffff" stroke-width="1.5"/>'.format(x, y, color))
        lines.append('<text x="{:.1f}" y="{}" transform="rotate(-90 {:.1f} {})" text-anchor="start" font-family="Segoe UI,Arial,sans-serif" font-size="10" fill="{}">{}</text>'.format(x + 4, top + 125, x + 4, top + 125, color, label))
    lines.append('<text x="48" y="565" font-family="Segoe UI,Arial,sans-serif" font-size="11" fill="#6b7280">Day55 markers are separate hypothetical single reserves; they are not measurements of V3-B0 or certified limits.</text>')
    return lines


def main():
    rows = load_rows()
    send_values = [float(row["maxSendJitterMs"]) for row in rows]
    guard_values = [
        max(0.0, float(row["terminalAtMs"]) - float(row["plannedGuardMs"]))
        for row in rows
        if row["outcome"] in {"ASSUMPTION_BOUND_EXCEEDED", "LOCAL_SCHEDULER_OVERRUN"}
    ]
    with RECONCILIATION.open("r", encoding="utf-8") as handle:
        reconciliation = json.load(handle)
    save_new("figure-01-day55-jitter-ecdf.svg", make_ecdf(send_values, guard_values))
    save_new("figure-02-v3b0-mid-freshness-reserve.svg", make_freshness_curve(reconciliation))
    print("figures-created=2")


if __name__ == "__main__":
    main()
