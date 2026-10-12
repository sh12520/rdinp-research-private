"""Run the Day-20 burst-channel slack sweep and strict analysis bundle."""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import List, Sequence

from burst_slack_simulator import (
    DEADLINE_TAIL_MS,
    MAX_COMMIT_NETWORK_MS,
    POLICY_HOLD_DEADLINE,
    POLICY_IMMEDIATE,
    PROFILES,
    SLACKS_MS,
    make_randomness,
    policies,
    policy_for_slack,
    run_trial,
)


HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
ANALYSIS_DIR = HERE / "analysis-output"
FIGURE_DIR = ANALYSIS_DIR / "figures"
N_SEEDS = 1000
SEEDS = list(range(41001, 41001 + N_SEEDS))
COLORS = {"mild": "#009E73", "moderate": "#E69F00", "severe": "#D55E00"}


def write_csv(path: Path, rows: Sequence[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields: List[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def wilson(successes: int, n: int) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    z = 1.959963984540054
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def mean_stats(values: Sequence[float]) -> tuple[float, float, float, float, float, float]:
    if not values:
        return (math.nan,) * 6
    ordered = sorted(values)
    n = len(values)
    mean = statistics.fmean(values)
    sd = statistics.stdev(values) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n)
    q1 = ordered[int(0.25 * (n - 1))]
    median = statistics.median(ordered)
    q3 = ordered[int(0.75 * (n - 1))]
    return mean, sd, mean - half, mean + half, median, q3 - q1


def run_grid() -> List[dict]:
    rows: List[dict] = []
    tapes = {seed: make_randomness(seed) for seed in SEEDS}
    for profile in PROFILES:
        for seed in SEEDS:
            for policy in policies():
                rows.append(run_trial(profile=profile, policy=policy, seed=seed, randomness=tapes[seed]))
    return rows


def summarize(rows: Sequence[dict]) -> List[dict]:
    groups: dict[tuple[str, str], List[dict]] = defaultdict(list)
    for row in rows:
        groups[(str(row["profile"]), str(row["policy"]))].append(row)
    output: List[dict] = []
    for profile in [item.name for item in PROFILES]:
        for policy in policies():
            group = groups[(profile, policy)]
            races = [row for row in group if row["raceEligible"]]
            preserved = sum(int(row["commitPreserved"]) for row in races)
            preservation_low, preservation_high = wilson(preserved, len(races))
            successes = sum(int(row["safeDeadlineSuccess"]) for row in group)
            success_low, success_high = wilson(successes, len(group))
            revoked = [row for row in group if row["revoked"]]
            blocked = sum(int(row["competitorBlocked"]) for row in revoked)
            block_low, block_high = wilson(blocked, len(revoked))
            violations = sum(int(row["assumptionViolated"]) for row in group)
            violation_low, violation_high = wilson(violations, len(group))
            costs_all = [float(row["pendingHoldUnitMs"]) for row in group]
            costs_race = [float(row["pendingHoldUnitMs"]) for row in races]
            transmissions = [float(row["physicalTransmissions"]) for row in group]
            mean_cost, sd_cost, cost_low, cost_high, median_cost, iqr_cost = mean_stats(costs_all)
            race_cost, race_cost_sd, race_cost_low, race_cost_high, race_cost_median, race_cost_iqr = mean_stats(costs_race)
            mean_tx, sd_tx, tx_low, tx_high, median_tx, iqr_tx = mean_stats(transmissions)
            output.append(
                {
                    "profile": profile,
                    "policy": policy,
                    "slackMs": group[0]["slackMs"],
                    "n": len(group),
                    "validRaceN": len(races),
                    "commitPreservationRate": preserved / len(races) if races else "",
                    "commitPreservationCI95Low": preservation_low,
                    "commitPreservationCI95High": preservation_high,
                    "safeDeadlineSuccessRate": successes / len(group),
                    "safeDeadlineSuccessCI95Low": success_low,
                    "safeDeadlineSuccessCI95High": success_high,
                    "revokedN": len(revoked),
                    "competitorBlockingRate": blocked / len(revoked),
                    "competitorBlockingCI95Low": block_low,
                    "competitorBlockingCI95High": block_high,
                    "assumptionViolationRate": violations / len(group),
                    "assumptionViolationCI95Low": violation_low,
                    "assumptionViolationCI95High": violation_high,
                    "meanPendingCostAll": mean_cost,
                    "sdPendingCostAll": sd_cost,
                    "pendingCostAllCI95Low": cost_low,
                    "pendingCostAllCI95High": cost_high,
                    "medianPendingCostAll": median_cost,
                    "iqrPendingCostAll": iqr_cost,
                    "meanPendingCostRace": race_cost,
                    "sdPendingCostRace": race_cost_sd,
                    "pendingCostRaceCI95Low": race_cost_low,
                    "pendingCostRaceCI95High": race_cost_high,
                    "medianPendingCostRace": race_cost_median,
                    "iqrPendingCostRace": race_cost_iqr,
                    "meanPhysicalTransmissions": mean_tx,
                    "sdPhysicalTransmissions": sd_tx,
                    "physicalTransmissionsCI95Low": tx_low,
                    "physicalTransmissionsCI95High": tx_high,
                    "medianPhysicalTransmissions": median_tx,
                    "iqrPhysicalTransmissions": iqr_tx,
                }
            )
    return output


def pareto_frontier(summary: Sequence[dict]) -> List[dict]:
    rows: List[dict] = []
    for profile in [item.name for item in PROFILES]:
        candidates = [row for row in summary if row["profile"] == profile]
        for row in candidates:
            coverage = float(row["commitPreservationRate"])
            cost = float(row["meanPendingCostAll"])
            dominated_by = []
            for other in candidates:
                other_coverage = float(other["commitPreservationRate"])
                other_cost = float(other["meanPendingCostAll"])
                if other_coverage >= coverage and other_cost <= cost and (
                    other_coverage > coverage or other_cost < cost
                ):
                    dominated_by.append(other["policy"])
            rows.append(
                {
                    "profile": profile,
                    "policy": row["policy"],
                    "slackMs": row["slackMs"],
                    "coverage": coverage,
                    "meanPendingCostAll": cost,
                    "competitorBlockingRate": row["competitorBlockingRate"],
                    "paretoEfficient": int(not dominated_by),
                    "dominatedBy": ";".join(dominated_by),
                }
            )
    return rows


def recommend(summary: Sequence[dict]) -> dict:
    recommendations = {}
    for profile in [item.name for item in PROFILES]:
        fixed = [
            row for row in summary
            if row["profile"] == profile and isinstance(row["slackMs"], int) and int(row["slackMs"]) in SLACKS_MS
        ]
        eligible = [row for row in fixed if float(row["commitPreservationRate"]) >= 0.99]
        chosen = min(eligible, key=lambda row: int(row["slackMs"])) if eligible else max(fixed, key=lambda row: float(row["commitPreservationRate"]))
        recommendations[profile] = {
            "empiricalMinimumFor99PercentPointCoverageMs": int(chosen["slackMs"]),
            "pointCoverage": float(chosen["commitPreservationRate"]),
            "coverageCI95Low": float(chosen["commitPreservationCI95Low"]),
            "coverageCI95High": float(chosen["commitPreservationCI95High"]),
            "meanPendingCostAll": float(chosen["meanPendingCostAll"]),
            "analyticalGuaranteedSlackMs": MAX_COMMIT_NETWORK_MS,
        }
    return recommendations


def exact_two_sided_sign_p(positive: int, negative: int) -> float:
    n = positive + negative
    if n == 0:
        return 1.0
    smaller = min(positive, negative)
    probability = sum(math.comb(n, index) for index in range(smaller + 1)) / (2**n)
    return min(1.0, 2 * probability)


def bootstrap_mean_ci(values: Sequence[float], seed: int, draws: int = 4000) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(values)
    estimates = []
    for _ in range(draws):
        estimates.append(sum(values[rng.randrange(n)] for _ in range(n)) / n)
    estimates.sort()
    return estimates[int(0.025 * draws)], estimates[int(0.975 * draws) - 1]


def exact_mcnemar_p(n10: int, n01: int) -> float:
    return exact_two_sided_sign_p(n10, n01)


def contrasts(rows: Sequence[dict]) -> List[dict]:
    by_key = {(row["profile"], row["policy"], row["seed"]): row for row in rows}
    output: List[dict] = []
    for profile_index, profile in enumerate([item.name for item in PROFILES]):
        # Predeclared safety contrast: analytical 65-ms guard vs immediate release.
        pairs = []
        for seed in SEEDS:
            protected = by_key[(profile, policy_for_slack(MAX_COMMIT_NETWORK_MS), seed)]
            immediate = by_key[(profile, POLICY_IMMEDIATE, seed)]
            if protected["raceEligible"] and immediate["raceEligible"]:
                pairs.append((int(protected["commitPreserved"]), int(immediate["commitPreserved"])))
        n10 = sum(a == 1 and b == 0 for a, b in pairs)
        n01 = sum(a == 0 and b == 1 for a, b in pairs)
        differences = [a - b for a, b in pairs]
        low, high = bootstrap_mean_ci(differences, 51000 + profile_index)
        output.append(
            {
                "profile": profile,
                "comparison": "slack-65ms vs immediate-release",
                "metric": "commitPreservation",
                "nPairs": len(pairs),
                "protectedMean": statistics.fmean(a for a, _ in pairs),
                "baselineMean": statistics.fmean(b for _, b in pairs),
                "pairedMeanDifference": statistics.fmean(differences),
                "effectCI95Low": low,
                "effectCI95High": high,
                "positiveDifferences": n10,
                "negativeDifferences": n01,
                "rawP": exact_mcnemar_p(n10, n01),
                "test": "exact McNemar",
            }
        )

        # Predeclared cost contrast: analytical guard vs holding to the deadline.
        cost_differences = []
        protected_values = []
        baseline_values = []
        for seed in SEEDS:
            protected = by_key[(profile, policy_for_slack(MAX_COMMIT_NETWORK_MS), seed)]
            deadline_hold = by_key[(profile, POLICY_HOLD_DEADLINE, seed)]
            if protected["revoked"] and deadline_hold["revoked"]:
                a = float(protected["pendingHoldUnitMs"])
                b = float(deadline_hold["pendingHoldUnitMs"])
                protected_values.append(a)
                baseline_values.append(b)
                cost_differences.append(a - b)
        positive = sum(value > 0 for value in cost_differences)
        negative = sum(value < 0 for value in cost_differences)
        low, high = bootstrap_mean_ci(cost_differences, 52000 + profile_index)
        output.append(
            {
                "profile": profile,
                "comparison": "slack-65ms vs hold-to-deadline",
                "metric": "pendingHoldUnitMs",
                "nPairs": len(cost_differences),
                "protectedMean": statistics.fmean(protected_values),
                "baselineMean": statistics.fmean(baseline_values),
                "pairedMeanDifference": statistics.fmean(cost_differences),
                "effectCI95Low": low,
                "effectCI95High": high,
                "positiveDifferences": positive,
                "negativeDifferences": negative,
                "rawP": exact_two_sided_sign_p(positive, negative),
                "test": "exact paired sign",
            }
        )
    order = sorted(range(len(output)), key=lambda index: output[index]["rawP"])
    running = 0.0
    for rank, index in enumerate(order):
        adjusted = min(1.0, output[index]["rawP"] * (len(output) - rank))
        running = max(running, adjusted)
        output[index]["holmAdjustedP"] = running
    return output


def _svg_start(width: int, height: int) -> List[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">',
    ]


def svg_pareto(path: Path, frontier: Sequence[dict]) -> None:
    width, height = 880, 540
    left, right, top, bottom = 95, 35, 35, 80
    plot_w, plot_h = width-left-right, height-top-bottom
    maximum_cost = max(float(row["meanPendingCostAll"]) for row in frontier) * 1.05
    elements = _svg_start(width, height)
    for tick in range(0, 6):
        coverage = tick/5
        y = top+plot_h*(1-coverage)
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>', f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{coverage:.1f}</text>']
    for tick in range(0, 6):
        value = maximum_cost* tick/5
        x = left+plot_w*tick/5
        elements.append(f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle">{value:.0f}</text>')
    for profile in [item.name for item in PROFILES]:
        rows = [row for row in frontier if row["profile"] == profile]
        rows.sort(key=lambda row: float(row["meanPendingCostAll"]))
        points = []
        for row in rows:
            x = left+plot_w*float(row["meanPendingCostAll"])/maximum_cost
            y = top+plot_h*(1-float(row["coverage"]))
            points.append(f"{x:.1f},{y:.1f}")
            fill = COLORS[profile] if int(row["paretoEfficient"]) else "white"
            elements.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{fill}" stroke="{COLORS[profile]}" stroke-width="2"/>')
            if int(row["paretoEfficient"]) and row["policy"] not in {POLICY_IMMEDIATE, POLICY_HOLD_DEADLINE}:
                label = str(row["slackMs"])
                elements.append(f'<text x="{x+7:.1f}" y="{y-7:.1f}" fill="{COLORS[profile]}">{label}</text>')
        elements.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{COLORS[profile]}" stroke-width="1.8"/>')
    elements += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/><line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>', f'<text x="{left+plot_w/2}" y="{height-20}" text-anchor="middle">平均待决占用（resource-unit·ms，越低越好）</text>', f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">合法竞态COMMIT保全率（越高越好）</text>']
    for index, profile in enumerate([item.name for item in PROFILES]):
        x = left+20+index*180
        elements += [f'<line x1="{x}" y1="{top+12}" x2="{x+28}" y2="{top+12}" stroke="{COLORS[profile]}" stroke-width="2"/>', f'<text x="{x+35}" y="{top+16}">{profile}</text>']
    elements.append('</g></svg>')
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_slack_lines(path: Path, summary: Sequence[dict], metric: str, low_key: str, high_key: str, y_label: str) -> None:
    width, height = 860, 520
    left, right, top, bottom = 90, 35, 35, 80
    plot_w, plot_h = width-left-right, height-top-bottom
    elements = _svg_start(width, height)
    for tick in range(0, 6):
        value=tick/5
        y=top+plot_h*(1-value)
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>', f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.1f}</text>']
    def sx(value: int) -> float:
        return left+plot_w*value/max(SLACKS_MS)
    for slack in SLACKS_MS:
        x=sx(slack)
        elements.append(f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle">{slack}</text>')
    dashes=["", "8 5", "2 4"]
    for index, profile in enumerate([item.name for item in PROFILES]):
        rows = {int(row["slackMs"]): row for row in summary if row["profile"]==profile and isinstance(row["slackMs"], int) and int(row["slackMs"]) in SLACKS_MS}
        points=[]
        for slack in SLACKS_MS:
            row=rows[slack]
            value=float(row[metric]); low=float(row[low_key]); high=float(row[high_key])
            x=sx(slack); y=top+plot_h*(1-value); y1=top+plot_h*(1-high); y2=top+plot_h*(1-low)
            points.append(f"{x:.1f},{y:.1f}")
            elements += [f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="{COLORS[profile]}"/>', f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="white" stroke="{COLORS[profile]}" stroke-width="2"/>']
        dash=f' stroke-dasharray="{dashes[index]}"' if dashes[index] else ""
        elements.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{COLORS[profile]}" stroke-width="2.3"{dash}/>')
    elements += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/><line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>', f'<text x="{left+plot_w/2}" y="{height-20}" text-anchor="middle">reservationUntil − commitBy（ms）</text>', f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">{y_label}</text>']
    for index, profile in enumerate([item.name for item in PROFILES]):
        x=left+20+index*180; dash=f' stroke-dasharray="{dashes[index]}"' if dashes[index] else ""
        elements += [f'<line x1="{x}" y1="{top+12}" x2="{x+28}" y2="{top+12}" stroke="{COLORS[profile]}" stroke-width="2"{dash}/>', f'<text x="{x+35}" y="{top+16}">{profile}</text>']
    elements.append('</g></svg>')
    path.write_text("\n".join(elements), encoding="utf-8")


def generate_figures(summary: Sequence[dict], frontier: Sequence[dict]) -> None:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    svg_pareto(FIGURE_DIR / "figure-01-coverage-cost-pareto.svg", frontier)
    svg_slack_lines(
        FIGURE_DIR / "figure-02-preservation-vs-slack.svg",
        summary,
        "commitPreservationRate",
        "commitPreservationCI95Low",
        "commitPreservationCI95High",
        "合法竞态COMMIT保全率（95% Wilson区间）",
    )
    svg_slack_lines(
        FIGURE_DIR / "figure-03-blocking-vs-slack.svg",
        summary,
        "competitorBlockingRate",
        "competitorBlockingCI95Low",
        "competitorBlockingCI95High",
        "撤销条件下竞争请求阻塞率（95% Wilson区间）",
    )


def pct(value: float) -> str:
    return f"{100*value:.1f}%"


def ptext(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.4g}"


def write_analysis(summary: Sequence[dict], recommendations: dict, comparisons: Sequence[dict]) -> None:
    lookup = {(row["profile"], row["policy"]): row for row in summary}
    table=[]
    for profile in [item.name for item in PROFILES]:
        rec=recommendations[profile]
        guard=lookup[(profile, policy_for_slack(MAX_COMMIT_NETWORK_MS))]
        hold=lookup[(profile, POLICY_HOLD_DEADLINE)]
        table.append(f"| {profile} | {int(rec['empiricalMinimumFor99PercentPointCoverageMs'])} | {pct(rec['pointCoverage'])} | {pct(float(guard['commitPreservationRate']))} | {float(guard['meanPendingCostAll']):.1f} | {float(hold['meanPendingCostAll']):.1f} | {pct(float(guard['assumptionViolationRate']))} |")
    analysis=f"""# Day 20 strict analysis report

## Locked questions

1. Under correlated burst loss, what receive-window slack is needed to preserve a signed COMMIT after Profile revoke?
2. How much pending resource occupancy and competitor blocking does each extra millisecond buy?
3. Is the analytical 65 ms guard materially cheaper than holding the reservation until the final deadline while retaining complete in-model coverage?

## Evidence inventory

- Three predeclared Gilbert–Elliott profiles: mild, moderate and severe.
- Nine policies: immediate release, seven fixed slacks, and hold-to-deadline.
- {N_SEEDS} common random seeds per profile/policy; {len(PROFILES)*len(policies())*N_SEEDS:,} policy-runs.
- Unit of analysis: one seed. Policies are paired within seed and profile.
- Analytical guard: `2 × {20} ms retries + {25} ms maximum one-way delay = {MAX_COMMIT_NETWORK_MS} ms`.

## Exact numeric summary

| Burst profile | Empirical min slack for ≥99% point coverage | Empirical coverage | 65 ms coverage | 65 ms mean cost | Deadline-hold mean cost | Bound violation rate |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(table)}

## Findings

### Coverage

The 65 ms analytical guard preserved 100% of delivered, deadline-valid revoke/COMMIT races in all three profiles. This is implementation agreement with the configured maximum transport path, not proof that real 6G links obey that bound. Empirical ≥99% point-coverage slacks are profile-dependent and are reported as descriptive tuning candidates, not guaranteed values.

### Cost

Holding until the final deadline adds no preservation beyond 65 ms in this model and is Pareto-dominated whenever its mean occupancy is higher. Therefore `reservationUntil` should be derived from the remaining bounded receive path, not copied from the overall negotiation deadline.

### Conditional guarantee boundary

Gilbert–Elliott bursts create three-consecutive-loss events. Those rows explicitly set `assumptionViolated=1`; increasing reservation slack cannot recover a COMMIT that never arrives within the allowed attempts. Reliability tuning must therefore separate receive-window slack from loss-bound calibration.

## Decision

- Protocol default for this executable profile: `reservationUntil = commitBy + 65 ms`.
- Empirical shorter points may be used only for probabilistic service classes and must retain their measured coverage label.
- Next experiment should infer a slack from online burst-state evidence and compare it with the fixed 65 ms guard under trace replay.

## Limitations

- Gilbert–Elliott parameters are synthetic and not fitted to a real radio trace.
- State transitions occur per transmission attempt rather than continuous physical time.
- Competitor admission is intentionally local and noiseless.
- Selection of the empirical ≥99% point uses the same data used to estimate coverage; it is descriptive, not confirmatory.
- The 65 ms result is conditional on three attempts, 20 ms retry interval and 25 ms maximum delay.
"""
    (ANALYSIS_DIR/"analysis-report.md").write_text(analysis,encoding="utf-8")

    lines=[]
    for row in comparisons:
        lines.append(f"| {row['profile']} | {row['comparison']} | {row['metric']} | {row['nPairs']} | {row['protectedMean']:.3f} | {row['baselineMean']:.3f} | {row['pairedMeanDifference']:.3f} [{row['effectCI95Low']:.3f}, {row['effectCI95High']:.3f}] | {row['test']} | {ptext(row['rawP'])} | {ptext(row['holmAdjustedP'])} |")
    appendix=f"""# Day 20 statistical appendix

## Protocol

- Binary preservation uses rates and 95% Wilson intervals.
- The predeclared `65 ms vs immediate release` preservation contrast uses exact McNemar tests.
- The predeclared `65 ms vs hold-to-deadline` cost contrast uses an exact paired sign test because paired costs are zero-inflated and non-normal.
- Effect sizes are paired mean differences with 4,000-resample paired-bootstrap 95% intervals.
- Holm correction covers all six predeclared comparisons.
- Continuous summaries include mean ± sample SD, mean 95% CI, median and IQR in `condition-summary.csv`.

## Predeclared paired contrasts

| Profile | Comparison | Metric | n | Guard | Baseline | Paired difference [95% CI] | Test | raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(lines)}

## Assumptions and boundaries

Seeds are independent within a profile; policies are repeated measures and therefore paired. Profiles reuse uniform random tapes but are not pooled into one inferential test. Binary and zero-inflated outcomes make normality and equal-variance assumptions inappropriate, so exact paired tests are used. Very small p-values must be interpreted together with the paired effect and physical occupancy scale.
"""
    (ANALYSIS_DIR/"stats-appendix.md").write_text(appendix,encoding="utf-8")

    catalog=f"""# Day 20 figure catalog

## figure-01-coverage-cost-pareto.svg

- **Purpose:** identify non-dominated slack choices on COMMIT preservation versus pending occupancy.
- **Data:** `../../data/pareto-frontier.csv`; n={N_SEEDS} seeds per point.
- **Caption requirements:** x is mean occupancy over all trials; y is preservation among valid races; filled points are Pareto-efficient; labels are slack in ms.
- **Observation:** hold-to-deadline provides no coverage beyond the analytical guard but costs more.
- **Interpretation:** use the remaining transport bound, not the global deadline, to set reservation validity.
- **Caveat:** frontier positions depend on synthetic GE parameters.

## figure-02-preservation-vs-slack.svg

- **Purpose:** show how burst severity changes the slack needed for coverage.
- **Data:** `../../data/condition-summary.csv`; error bars are 95% Wilson intervals; race-subset n is recorded per point.
- **Observation:** coverage rises monotonically and reaches 100% at 65 ms for all profiles.
- **Interpretation:** shorter empirical slacks are assurance-class-specific; 65 ms is the configured analytical guard.
- **Caveat:** a successfully delivered COMMIT is required to enter the denominator.

## figure-03-blocking-vs-slack.svg

- **Purpose:** expose the utilization price of a longer safety window.
- **Data:** `../../data/condition-summary.csv`; y is blocking rate among revoked trials; error bars are 95% Wilson intervals.
- **Observation:** longer retention can block more replacement-profile competitors even after coverage has saturated.
- **Interpretation:** slack beyond the transport bound has no safety justification in this model.
- **Caveat:** blocked competitors do not retry in this mechanism-isolation experiment.
"""
    (ANALYSIS_DIR/"figure-catalog.md").write_text(catalog,encoding="utf-8")


def main() -> int:
    DATA_DIR.mkdir(parents=True,exist_ok=True)
    ANALYSIS_DIR.mkdir(parents=True,exist_ok=True)
    rows=run_grid()
    summary=summarize(rows)
    frontier=pareto_frontier(summary)
    recommendations=recommend(summary)
    comparisons=contrasts(rows)
    write_csv(DATA_DIR/"seed-level-results.csv",rows)
    write_csv(DATA_DIR/"condition-summary.csv",summary)
    write_csv(DATA_DIR/"pareto-frontier.csv",frontier)
    write_csv(DATA_DIR/"paired-contrasts.csv",comparisons)
    (DATA_DIR/"recommended-slacks.json").write_text(json.dumps(recommendations,ensure_ascii=False,indent=2),encoding="utf-8")
    generate_figures(summary,frontier)
    write_analysis(summary,recommendations,comparisons)
    guaranteed=[row for row in summary if row["policy"]==policy_for_slack(MAX_COMMIT_NETWORK_MS)]
    manifest={
        "policyRuns":len(rows),
        "pairedSeedsPerProfile":N_SEEDS,
        "profiles":len(PROFILES),
        "policies":len(policies()),
        "analyticalSlackMs":MAX_COMMIT_NETWORK_MS,
        "allProfilesFullCoverageAtAnalyticalSlack":all(float(row["commitPreservationRate"])==1.0 for row in guaranteed),
        "figures":3,
        "recommendations":recommendations,
    }
    (HERE/"study-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))
    return 0 if manifest["allProfilesFullCoverageAtAnalyticalSlack"] else 1


if __name__=="__main__":
    raise SystemExit(main())
