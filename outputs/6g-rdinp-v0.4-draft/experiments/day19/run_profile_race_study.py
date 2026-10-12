"""Run Day-19 paired experiments and emit a strict analysis bundle."""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Iterable, List, Sequence

from profile_race_simulator import (
    DECLARED_BOUND_MS,
    METHOD_A2A,
    METHOD_FULL,
    METHOD_NO_PENDING,
    METHOD_RETRY,
    METHODS,
    make_trial_tape,
    run_trial,
)


HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
ANALYSIS_DIR = HERE / "analysis-output"
FIGURE_DIR = ANALYSIS_DIR / "figures"
N_SEEDS = 400
SEEDS = list(range(31001, 31001 + N_SEEDS))
LOSS_PROBABILITIES = [0.05, 0.15, 0.30]
REVOKE_PROBABILITIES = [0.0, 0.25, 0.50, 0.75]
DEADLINES_MS = [220, DECLARED_BOUND_MS, 360]
FOCAL = (0.15, 0.50, DECLARED_BOUND_MS)
BINARY_METRICS = [
    "deadlineSuccess",
    "safeDeadlineSuccess",
    "deterministicTermination",
    "safeDeterministicDecision",
    "resultInconsistent",
    "ambiguousOutcome",
    "oversold",
    "noOversell",
    "competitorBlocked",
    "assumptionViolated",
]
CONTINUOUS_METRICS = [
    "logicalMessages",
    "physicalTransmissions",
    "wireBytes",
    "pendingHoldUnitMs",
    "reservationWasteUnitMs",
]
COLORS = {
    METHOD_A2A: "#999999",
    METHOD_RETRY: "#E69F00",
    METHOD_NO_PENDING: "#D55E00",
    METHOD_FULL: "#0072B2",
}
SHORT = {
    METHOD_A2A: "A2A式一次发送",
    METHOD_RETRY: "超时重传",
    METHOD_NO_PENDING: "无待决RDINP",
    METHOD_FULL: "完整RDINP",
}


def write_csv(path: Path, rows: Sequence[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields: List[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def wilson(successes: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    z = 1.959963984540054
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return center - half, center + half


def mean_ci(values: Sequence[float]) -> tuple[float, float, float, float]:
    n = len(values)
    mean = statistics.fmean(values) if values else math.nan
    sd = statistics.stdev(values) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n) if n else math.nan
    return mean, sd, mean - half, mean + half


def run_grid() -> List[dict]:
    rows: List[dict] = []
    tapes = {seed: make_trial_tape(seed) for seed in SEEDS}
    for loss in LOSS_PROBABILITIES:
        for revoke in REVOKE_PROBABILITIES:
            for deadline in DEADLINES_MS:
                for seed in SEEDS:
                    for method in METHODS:
                        result = run_trial(
                            method=method,
                            seed=seed,
                            loss_probability=loss,
                            revoke_probability=revoke,
                            deadline_ms=deadline,
                            tape=tapes[seed],
                        )
                        result.pop("trace", None)
                        result["resultConsistent"] = 1 - result["resultInconsistent"]
                        rows.append(result)
    return rows


def summarize(rows: Sequence[dict]) -> List[dict]:
    groups: dict[tuple, List[dict]] = defaultdict(list)
    for row in rows:
        key = (row["method"], row["lossProbability"], row["revokeProbability"], row["deadlineMs"])
        groups[key].append(row)
    output: List[dict] = []
    for key, group in sorted(groups.items(), key=lambda item: (METHODS.index(item[0][0]), *item[0][1:])):
        method, loss, revoke, deadline = key
        result = {
            "method": method,
            "lossProbability": loss,
            "revokeProbability": revoke,
            "deadlineMs": deadline,
            "n": len(group),
        }
        for metric in BINARY_METRICS + ["resultConsistent"]:
            values = [int(row[metric]) for row in group]
            successes = sum(values)
            low, high = wilson(successes, len(values))
            result[f"{metric}Rate"] = successes / len(values)
            result[f"{metric}CI95Low"] = low
            result[f"{metric}CI95High"] = high
        race_values = [int(row["safeCommitPreservation"]) for row in group if row["safeCommitPreservation"] is not None]
        if race_values:
            low, high = wilson(sum(race_values), len(race_values))
            result["validRaceN"] = len(race_values)
            result["safeCommitPreservationRate"] = sum(race_values) / len(race_values)
            result["safeCommitPreservationCI95Low"] = low
            result["safeCommitPreservationCI95High"] = high
        else:
            result["validRaceN"] = 0
            result["safeCommitPreservationRate"] = ""
            result["safeCommitPreservationCI95Low"] = ""
            result["safeCommitPreservationCI95High"] = ""
        for metric in CONTINUOUS_METRICS:
            values = [float(row[metric]) for row in group]
            mean, sd, low, high = mean_ci(values)
            result[f"mean{metric[0].upper()}{metric[1:]}"] = mean
            result[f"sd{metric[0].upper()}{metric[1:]}"] = sd
            result[f"{metric}MeanCI95Low"] = low
            result[f"{metric}MeanCI95High"] = high
        output.append(result)
    return output


def exact_mcnemar_p(n10: int, n01: int) -> float:
    discordant = n10 + n01
    if discordant == 0:
        return 1.0
    smaller = min(n10, n01)
    tail = sum(math.comb(discordant, k) for k in range(smaller + 1)) / (2 ** discordant)
    return min(1.0, 2 * tail)


def paired_bootstrap_ci(differences: Sequence[int], seed: int, draws: int = 4000) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(differences)
    estimates = []
    for _ in range(draws):
        estimates.append(sum(differences[rng.randrange(n)] for _ in range(n)) / n)
    estimates.sort()
    return estimates[int(0.025 * draws)], estimates[int(0.975 * draws) - 1]


def paired_contrasts(rows: Sequence[dict]) -> List[dict]:
    loss, revoke, deadline = FOCAL
    selected = [
        row for row in rows
        if row["lossProbability"] == loss
        and row["revokeProbability"] == revoke
        and row["deadlineMs"] == deadline
    ]
    by_method = {method: {row["seed"]: row for row in selected if row["method"] == method} for method in METHODS}
    metrics = [
        ("safeDeterministicDecision", False),
        ("safeDeadlineSuccess", False),
        ("noOversell", False),
        ("resultConsistent", False),
        ("safeCommitPreservation", True),
    ]
    output: List[dict] = []
    for baseline in [METHOD_A2A, METHOD_RETRY, METHOD_NO_PENDING]:
        for metric, race_only in metrics:
            pairs = []
            for seed in SEEDS:
                full = by_method[METHOD_FULL][seed]
                other = by_method[baseline][seed]
                if race_only and (full[metric] is None or other[metric] is None):
                    continue
                pairs.append((int(full[metric]), int(other[metric])))
            n10 = sum(a == 1 and b == 0 for a, b in pairs)
            n01 = sum(a == 0 and b == 1 for a, b in pairs)
            differences = [a - b for a, b in pairs]
            effect = statistics.fmean(differences)
            low, high = paired_bootstrap_ci(
                differences,
                seed=70000 + METHODS.index(baseline) * 100 + metrics.index((metric, race_only)),
            )
            output.append(
                {
                    "comparison": f"{METHOD_FULL} vs {baseline}",
                    "metric": metric,
                    "nPairs": len(pairs),
                    "fullRate": statistics.fmean(a for a, _ in pairs),
                    "baselineRate": statistics.fmean(b for _, b in pairs),
                    "pairedRiskDifference": effect,
                    "effectCI95Low": low,
                    "effectCI95High": high,
                    "discordantFullOnly": n10,
                    "discordantBaselineOnly": n01,
                    "rawP": exact_mcnemar_p(n10, n01),
                }
            )
    order = sorted(range(len(output)), key=lambda index: output[index]["rawP"])
    running = 0.0
    m = len(output)
    for rank, index in enumerate(order):
        adjusted = min(1.0, output[index]["rawP"] * (m - rank))
        running = max(running, adjusted)
        output[index]["holmAdjustedP"] = running
    return output


def esc(value: object) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_grouped_bars(path: Path, labels: Sequence[str], series: Sequence[tuple[str, Sequence[float], Sequence[tuple[float, float]]]], y_label: str) -> None:
    width, height = 1040, 520
    left, right, top, bottom = 90, 30, 35, 100
    plot_w, plot_h = width - left - right, height - top - bottom
    group_w = plot_w / len(labels)
    bar_w = group_w / (len(series) + 1)
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>', '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">']
    for tick in range(0, 11, 2):
        value = tick / 10
        y = top + plot_h * (1 - value)
        elements.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>')
        elements.append(f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end">{value:.1f}</text>')
    for group_index, label in enumerate(labels):
        center = left + (group_index + 0.5) * group_w
        elements.append(f'<text x="{center:.1f}" y="{height-bottom+28}" text-anchor="middle">{esc(label)}</text>')
        for series_index, (name, values, intervals) in enumerate(series):
            value = values[group_index]
            low, high = intervals[group_index]
            x = center - len(series) * bar_w / 2 + series_index * bar_w
            y = top + plot_h * (1 - value)
            h = plot_h * value
            color = COLORS[name]
            elements.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w*0.82:.1f}" height="{h:.1f}" fill="{color}" stroke="#222" stroke-width="0.7"/>')
            ey1 = top + plot_h * (1 - high)
            ey2 = top + plot_h * (1 - low)
            cx = x + bar_w * 0.41
            elements.extend([f'<line x1="{cx:.1f}" y1="{ey1:.1f}" x2="{cx:.1f}" y2="{ey2:.1f}" stroke="#111"/>', f'<line x1="{cx-4:.1f}" y1="{ey1:.1f}" x2="{cx+4:.1f}" y2="{ey1:.1f}" stroke="#111"/>', f'<line x1="{cx-4:.1f}" y1="{ey2:.1f}" x2="{cx+4:.1f}" y2="{ey2:.1f}" stroke="#111"/>'])
    elements.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>')
    elements.append(f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>')
    elements.append(f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">{esc(y_label)}</text>')
    legend_y = height - 35
    for index, (name, _, _) in enumerate(series):
        x = 110 + index * 220
        elements.append(f'<rect x="{x}" y="{legend_y-12}" width="18" height="12" fill="{COLORS[name]}" stroke="#222"/>')
        elements.append(f'<text x="{x+25}" y="{legend_y-1}">{esc(SHORT[name])}</text>')
    elements.append('</g></svg>')
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_lines(path: Path, x_values: Sequence[float], series: Sequence[tuple[str, Sequence[float], Sequence[tuple[float, float]]]], x_label: str, y_label: str) -> None:
    width, height = 850, 500
    left, right, top, bottom = 85, 35, 30, 80
    plot_w, plot_h = width-left-right, height-top-bottom
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>', '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">']
    for tick in range(0, 11, 2):
        value = tick/10
        y = top + plot_h*(1-value)
        elements.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>')
        elements.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.1f}</text>')
    x_min, x_max = min(x_values), max(x_values)
    def sx(value: float) -> float:
        return left + (value-x_min)/(x_max-x_min)*plot_w if x_max != x_min else left+plot_w/2
    for value in x_values:
        x = sx(value)
        elements.append(f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle">{value:.2f}</text>')
    dashes = ["", "8 5", "2 4", "10 4 2 4"]
    for index, (name, values, intervals) in enumerate(series):
        points = []
        for x_value, value, interval in zip(x_values, values, intervals):
            x, y = sx(x_value), top+plot_h*(1-value)
            points.append(f"{x:.1f},{y:.1f}")
            low, high = interval
            y1, y2 = top+plot_h*(1-high), top+plot_h*(1-low)
            elements.append(f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="{COLORS[name]}"/>')
            elements.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="white" stroke="{COLORS[name]}" stroke-width="2"/>')
        dash = f' stroke-dasharray="{dashes[index]}"' if dashes[index] else ""
        elements.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{COLORS[name]}" stroke-width="2.4"{dash}/>')
    elements.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/><line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>')
    elements.append(f'<text x="{left+plot_w/2}" y="{height-22}" text-anchor="middle">{esc(x_label)}</text>')
    elements.append(f'<text x="20" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 20 {top+plot_h/2})">{esc(y_label)}</text>')
    for index, (name, _, _) in enumerate(series):
        x, y = left+20+index*180, top+15
        dash = f' stroke-dasharray="{dashes[index]}"' if dashes[index] else ""
        elements.append(f'<line x1="{x}" y1="{y}" x2="{x+25}" y2="{y}" stroke="{COLORS[name]}" stroke-width="2.4"{dash}/><text x="{x+32}" y="{y+4}">{esc(SHORT[name])}</text>')
    elements.append('</g></svg>')
    path.write_text("\n".join(elements), encoding="utf-8")


def generate_figures(summary: Sequence[dict]) -> None:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    lookup = {(r["method"], r["lossProbability"], r["revokeProbability"], r["deadlineMs"]): r for r in summary}
    loss, revoke, deadline = FOCAL
    metric_specs = [
        ("安全确定性终止", "safeDeterministicDecision"),
        ("安全截止成功", "safeDeadlineSuccess"),
        ("无资源超卖", "noOversell"),
        ("结果一致", "resultConsistent"),
    ]
    series = []
    for method in METHODS:
        values, intervals = [], []
        row = lookup[(method, loss, revoke, deadline)]
        for _, metric in metric_specs:
            values.append(float(row[f"{metric}Rate"]))
            intervals.append((float(row[f"{metric}CI95Low"]), float(row[f"{metric}CI95High"])))
        series.append((method, values, intervals))
    svg_grouped_bars(
        FIGURE_DIR / "figure-01-four-method-main-comparison.svg",
        [label for label, _ in metric_specs],
        series,
        "概率（95% Wilson区间）",
    )

    line_series = []
    for method in METHODS:
        values, intervals = [], []
        for p_revoke in REVOKE_PROBABILITIES:
            row = lookup[(method, loss, p_revoke, deadline)]
            values.append(float(row["safeDeadlineSuccessRate"]))
            intervals.append((float(row["safeDeadlineSuccessCI95Low"]), float(row["safeDeadlineSuccessCI95High"])))
        line_series.append((method, values, intervals))
    svg_lines(
        FIGURE_DIR / "figure-02-revocation-robustness.svg",
        REVOKE_PROBABILITIES,
        line_series,
        "Profile撤销概率",
        "安全截止成功率（95% Wilson区间）",
    )

    cost_series = []
    max_cost = 1.0
    for method in [METHOD_NO_PENDING, METHOD_FULL]:
        values, intervals = [], []
        for p_revoke in REVOKE_PROBABILITIES:
            row = lookup[(method, loss, p_revoke, deadline)]
            mean = float(row["meanPendingHoldUnitMs"])
            low = float(row["pendingHoldUnitMsMeanCI95Low"])
            high = float(row["pendingHoldUnitMsMeanCI95High"])
            values.append(mean)
            intervals.append((low, high))
            max_cost = max(max_cost, high)
        cost_series.append((method, values, intervals))
    # Reuse the line renderer after normalization and state the scale explicitly.
    normalized = [
        (name, [v/max_cost for v in values], [(lo/max_cost, hi/max_cost) for lo, hi in intervals])
        for name, values, intervals in cost_series
    ]
    svg_lines(
        FIGURE_DIR / "figure-03-pending-resource-cost.svg",
        REVOKE_PROBABILITIES,
        normalized,
        "Profile撤销概率",
        f"待决占用 / {max_cost:.0f} resource-unit·ms",
    )


def pct(value: float) -> str:
    return f"{100*value:.1f}%"


def ptext(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.4g}"


def write_analysis(summary: Sequence[dict], contrasts: Sequence[dict]) -> None:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    lookup = {(r["method"], r["lossProbability"], r["revokeProbability"], r["deadlineMs"]): r for r in summary}
    loss, revoke, deadline = FOCAL
    focal_rows = [lookup[(method, loss, revoke, deadline)] for method in METHODS]
    table = []
    for row in focal_rows:
        table.append(
            f"| {SHORT[row['method']]} | {pct(float(row['safeDeterministicDecisionRate']))} | "
            f"{pct(float(row['safeDeadlineSuccessRate']))} | {pct(float(row['resultInconsistentRate']))} | "
            f"{pct(float(row['oversoldRate']))} | {float(row['meanPhysicalTransmissions']):.2f} | "
            f"{float(row['meanPendingHoldUnitMs']):.1f} |"
        )
    full = lookup[(METHOD_FULL, loss, revoke, deadline)]
    no_pending = lookup[(METHOD_NO_PENDING, loss, revoke, deadline)]
    retry = lookup[(METHOD_RETRY, loss, revoke, deadline)]
    analysis = f"""# Day 19 strict analysis report

## Locked questions and design

1. When a destructive Profile revoke overtakes an already signed COMMIT, does `REVOKE_PENDING` preserve the valid in-flight decision without overselling?
2. Does resource-aware deterministic admission improve safe termination relative to constructed Internet-style exchanges under the same channel realization?
3. What temporary resource-holding cost is introduced by pending protection?

The unit of analysis is one random seed. Each condition uses {N_SEEDS} seeds, and all four methods consume the same immutable loss, delay, demand and revoke draws within a seed. The full grid contains {len(METHODS)} methods × {len(LOSS_PROBABILITIES)} loss rates × {len(REVOKE_PROBABILITIES)} revoke rates × {len(DEADLINES_MS)} deadlines × {N_SEEDS} seeds = {len(METHODS)*len(LOSS_PROBABILITIES)*len(REVOKE_PROBABILITIES)*len(DEADLINES_MS)*N_SEEDS:,} method-runs.

The two A2A-style methods are constructed mechanism baselines, not normative A2A implementations or performance measurements of A2A.

## Primary numeric summary

Focal condition: packet loss={loss:.2f}, revoke probability={revoke:.2f}, deadline={deadline} ms; n={N_SEEDS} paired seeds per method.

| Method | Safe deterministic decision | Safe deadline success | Result inconsistency | Resource oversell | Physical tx mean | Pending cost (resource-unit·ms) |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(table)}

## Evidence-backed findings

### In-flight COMMIT protection

In the focal condition, the full mechanism safely preserved {pct(float(full['safeCommitPreservationRate']))} of valid revoke/COMMIT races (n={full['validRaceN']} races), compared with {pct(float(no_pending['safeCommitPreservationRate']))} for the ablation that releases immediately. This isolates the contribution of `REVOKE_PENDING`: both variants otherwise use the same resource reservation and retry rules.

### Safety and deadline outcome

The complete mechanism achieved a safe deterministic-decision rate of {pct(float(full['safeDeterministicDecisionRate']))}; the timeout-retry baseline achieved {pct(float(retry['safeDeterministicDecisionRate']))}. Read this jointly with deadline success and not as a throughput-only comparison: at 220 ms RDINP rejects before sending because the declared {DECLARED_BOUND_MS} ms path cannot fit.

### Cost of protection

The full mechanism's mean pending-only occupancy in the focal condition was {float(full['meanPendingHoldUnitMs']):.1f} resource-unit·ms. The immediate-release ablation has zero pending occupancy by construction, but loses valid in-flight commits. This is the measurable safety–utilization trade-off to carry into the next experiment.

## Decision

Keep `REVOKE_PENDING` in the protocol: it is the only tested mechanism that combines valid in-flight COMMIT preservation with ledger no-oversell in the constructed race. Next, replace the synthetic channel tape with Gilbert–Elliott or ns-3 traces and sweep `reservationUntil` slack to locate the minimum protection window that retains coverage.

## Boundaries

- This is a discrete-event mechanism experiment, not a real-radio benchmark.
- Competitor admission is local and noiseless to isolate resource semantics.
- A2A itself does not define the stale resource ledger used by the constructed baselines; no claim about normative A2A performance follows.
- Cryptographic verification, serialization, queueing and scheduler jitter are not timed.
- Bernoulli attempt loss is memoryless; burst correlation remains for the next stage.
"""
    (ANALYSIS_DIR / "analysis-report.md").write_text(analysis, encoding="utf-8")

    contrast_lines = []
    for row in contrasts:
        contrast_lines.append(
            f"| {row['comparison']} | {row['metric']} | {row['nPairs']} | {row['fullRate']:.3f} | "
            f"{row['baselineRate']:.3f} | {row['pairedRiskDifference']:.3f} "
            f"[{row['effectCI95Low']:.3f}, {row['effectCI95High']:.3f}] | "
            f"{row['discordantFullOnly']}/{row['discordantBaselineOnly']} | {ptext(row['rawP'])} | {ptext(row['holmAdjustedP'])} |"
        )
    appendix = f"""# Day 19 statistical appendix

## Analysis protocol

- Unit: one seed-level trial; n={N_SEEDS} paired seeds in each condition.
- Binary outcomes: rates with 95% Wilson intervals.
- Paired inference: exact two-sided McNemar test.
- Effect size: paired risk difference with 4,000-resample paired-bootstrap 95% percentile interval.
- Multiplicity: Holm correction across the {len(contrasts)} predeclared focal contrasts.
- Continuous costs: mean ± sample SD and normal-approximation 95% CI of the mean; distributions remain available at seed level.
- Independence applies across generated seeds within one condition. Repeated conditions reuse seeds and are not pooled for inference.

Binary paired differences are discrete and strongly non-normal, so no t-test or equal-variance assumption is used. The exact McNemar test only uses discordant pairs.

## Focal paired contrasts

| Comparison | Metric | n | Full | Baseline | Paired risk difference [95% CI] | Discordant F-only/B-only | raw p | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(contrast_lines)}

## Metric definitions

- `safeDeterministicDecision`: both endpoints share CONFIRMED/REJECTED by deadline, with neither oversell nor result inconsistency.
- `safeDeadlineSuccess`: primary intent is confirmed at both endpoints by deadline and capacity is not exceeded.
- `noOversell`: total committed demand does not exceed capacity 100.
- `resultConsistent`: no case where the responder committed while the initiator lacked confirmation by deadline.
- `safeCommitPreservation`: among valid races only, the signed in-window COMMIT is committed without oversell.
- `pendingHoldUnitMs`: demand multiplied by time held specifically after revoke in `REVOKE_PENDING`.

## Limitations

The synthetic generator, fixed retry cap and local competitor transaction limit external validity. Very small p-values can be driven by deterministic mechanism differences and n=400; practical meaning must be read from paired risk differences. Safe preservation uses only the race subset, so its n is reported separately.
"""
    (ANALYSIS_DIR / "stats-appendix.md").write_text(appendix, encoding="utf-8")

    catalog = f"""# Day 19 figure catalog

## figure-01-four-method-main-comparison.svg

- **Purpose:** compare the four mechanisms on the focal safety/deadline outcomes.
- **Data:** `../../data/condition-summary.csv`; loss={loss}, revoke={revoke}, deadline={deadline} ms; n={N_SEEDS} paired seeds per bar.
- **Caption requirements:** bars are rates; error bars are 95% Wilson intervals; state that A2A-style methods are constructed baselines.
- **Observation:** inspect safe termination jointly with deadline success, consistency and no-oversell; no single bar is a sufficient performance claim.
- **Interpretation:** the full mechanism's value is the conjunction of deadline semantics and resource safety.
- **Caveat:** the short-deadline pre-admission trade-off appears in the CSV, not this focal panel.

## figure-02-revocation-robustness.svg

- **Purpose:** test whether successful safe completion degrades as destructive-revoke probability rises.
- **Data:** `../../data/condition-summary.csv`; loss=0.15, deadline={deadline} ms; n={N_SEEDS} per point.
- **Caption requirements:** y is safe deadline-success rate; intervals are 95% Wilson; colors and line patterns jointly identify methods.
- **Observation:** compare the slope of the full mechanism with the no-pending ablation.
- **Interpretation:** divergence under revoke, but not at revoke=0, attributes commit preservation to the pending rule rather than the shared RDINP core.
- **Caveat:** revoke timing is deliberately placed inside the COMMIT flight when the race is sampled.

## figure-03-pending-resource-cost.svg

- **Purpose:** quantify the temporary capacity cost paid for race safety.
- **Data:** `../../data/condition-summary.csv`; loss=0.15, deadline={deadline} ms; n={N_SEEDS} per point.
- **Caption requirements:** y is normalized by the displayed maximum resource-unit·ms; intervals are 95% CIs of the mean.
- **Observation:** only the full mechanism retains capacity after revoke; cost rises with race frequency.
- **Interpretation:** `reservationUntil` should be tuned as a minimum sufficient receive window, not made arbitrarily long.
- **Caveat:** resource-unit·ms is a simulator occupancy measure, not monetary or energy cost.
"""
    (ANALYSIS_DIR / "figure-catalog.md").write_text(catalog, encoding="utf-8")


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = run_grid()
    summary = summarize(rows)
    contrasts = paired_contrasts(rows)
    write_csv(DATA_DIR / "seed-level-results.csv", rows)
    write_csv(DATA_DIR / "condition-summary.csv", summary)
    write_csv(DATA_DIR / "paired-contrasts.csv", contrasts)
    generate_figures(summary)
    write_analysis(summary, contrasts)

    example_tape = make_trial_tape(31001)
    example = {
        method: run_trial(
            method=method,
            seed=31001,
            loss_probability=FOCAL[0],
            revoke_probability=1.0,
            deadline_ms=FOCAL[2],
            tape=example_tape,
        )
        for method in METHODS
    }
    (DATA_DIR / "paired-race-example.json").write_text(json.dumps(example, ensure_ascii=False, indent=2), encoding="utf-8")

    full_rows = [row for row in rows if row["method"] == METHOD_FULL and row["deadlineMs"] >= DECLARED_BOUND_MS]
    no_pending_races = [row for row in rows if row["method"] == METHOD_NO_PENDING and row["validInFlightRace"]]
    full_races = [row for row in rows if row["method"] == METHOD_FULL and row["validInFlightRace"]]
    manifest = {
        "methodRuns": len(rows),
        "pairedSeedsPerCondition": N_SEEDS,
        "conditions": len(LOSS_PROBABILITIES) * len(REVOKE_PROBABILITIES) * len(DEADLINES_MS),
        "declaredBoundMs": DECLARED_BOUND_MS,
        "fullRDINPOversellCountAdmissible": sum(row["oversold"] for row in full_rows),
        "fullSafeRacePreservation": sum(row["safeCommitPreservation"] for row in full_races) / len(full_races),
        "noPendingSafeRacePreservation": sum(row["safeCommitPreservation"] for row in no_pending_races) / len(no_pending_races),
        "figures": 3,
    }
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if manifest["fullRDINPOversellCountAdmissible"] == 0 and manifest["fullSafeRacePreservation"] == 1.0 and manifest["noPendingSafeRacePreservation"] == 0.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
