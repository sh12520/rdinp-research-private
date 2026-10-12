"""Run Day-22 adaptive-vs-fixed paired study and strict analysis bundle."""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Sequence

from adaptive_slack_simulator import ADAPTIVE_POLICY, CANDIDATE_SLACKS_MS, run_adaptive_trial

DAY20 = Path(__file__).resolve().parents[1] / "day20"
import sys
sys.path.insert(0, str(DAY20))

from burst_slack_simulator import PROFILES, make_randomness, policy_for_slack, run_trial  # noqa: E402


HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
ANALYSIS_DIR = HERE / "analysis-output"
FIGURE_DIR = ANALYSIS_DIR / "figures"
N_SEEDS = 1000
SEEDS = list(range(41001, 41001 + N_SEEDS))
FIXED_POLICIES = tuple(policy_for_slack(value) for value in CANDIDATE_SLACKS_MS)
POLICIES = FIXED_POLICIES + (ADAPTIVE_POLICY,)
COLORS = {
    "slack-30ms": "#56B4E9",
    "slack-50ms": "#E69F00",
    "slack-65ms": "#D55E00",
    ADAPTIVE_POLICY: "#0072B2",
}
PROFILE_ORACLE = {"mild": "slack-30ms", "moderate": "slack-50ms", "severe": "slack-65ms"}


def write_csv(path: Path, rows: Sequence[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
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
    ordered = sorted(values)
    n = len(values)
    mean = statistics.fmean(values)
    sd = statistics.stdev(values) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n)
    return (
        mean,
        sd,
        mean - half,
        mean + half,
        statistics.median(ordered),
        ordered[int(0.75 * (n - 1))] - ordered[int(0.25 * (n - 1))],
    )


def run_grid() -> list[dict]:
    rows: list[dict] = []
    tapes = {seed: make_randomness(seed) for seed in SEEDS}
    for profile in PROFILES:
        for seed in SEEDS:
            for policy in FIXED_POLICIES:
                row = run_trial(profile=profile, policy=policy, seed=seed, randomness=tapes[seed])
                row["assuranceClass"] = "EMPIRICAL_PROBABILISTIC"
                row["eligibleForDeterministicAdmission"] = 0
                rows.append(row)
            rows.append(run_adaptive_trial(profile=profile, seed=seed, randomness=tapes[seed]))
    return rows


def summarize(rows: Sequence[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(str(row["profile"]), str(row["policy"]))].append(row)
    output: list[dict] = []
    for profile in [item.name for item in PROFILES]:
        for policy in POLICIES:
            group = groups[(profile, policy)]
            races = [row for row in group if row["raceEligible"]]
            preserved = sum(int(row["commitPreserved"]) for row in races)
            low, high = wilson(preserved, len(races))
            costs = [float(row["pendingHoldUnitMs"]) for row in group]
            mean, sd, mean_low, mean_high, median, iqr = mean_stats(costs)
            blocked = sum(int(row["competitorBlocked"]) for row in group if row["revoked"])
            revoked_n = sum(int(row["revoked"]) for row in group)
            block_low, block_high = wilson(blocked, revoked_n)
            selections = Counter(int(row["slackMs"]) for row in group)
            output.append({
                "profile": profile,
                "policy": policy,
                "n": len(group),
                "validRaceN": len(races),
                "preservedN": preserved,
                "commitPreservationRate": preserved / len(races) if races else "",
                "commitPreservationCI95Low": low,
                "commitPreservationCI95High": high,
                "meanPendingCostAll": mean,
                "sdPendingCostAll": sd,
                "pendingCostCI95Low": mean_low,
                "pendingCostCI95High": mean_high,
                "medianPendingCostAll": median,
                "iqrPendingCostAll": iqr,
                "competitorBlockingRate": blocked / revoked_n if revoked_n else "",
                "competitorBlockingCI95Low": block_low,
                "competitorBlockingCI95High": block_high,
                "selected30N": selections[30],
                "selected50N": selections[50],
                "selected65N": selections[65],
                "deterministicClaimCount": sum(int(row["eligibleForDeterministicAdmission"]) for row in group),
            })
    return output


def exact_sign_p(positive: int, negative: int) -> float:
    n = positive + negative
    if n == 0:
        return 1.0
    smaller = min(positive, negative)
    probability = sum(math.comb(n, i) for i in range(smaller + 1)) / (2**n)
    return min(1.0, 2 * probability)


def bootstrap_mean_ci(values: Sequence[float], seed: int, draws: int = 2000) -> tuple[float, float]:
    if not values:
        return math.nan, math.nan
    rng = random.Random(seed)
    n = len(values)
    estimates = [sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(draws)]
    estimates.sort()
    return estimates[int(0.025 * draws)], estimates[int(0.975 * draws) - 1]


def paired_contrasts(rows: Sequence[dict]) -> list[dict]:
    keyed = {(row["profile"], row["policy"], row["seed"]): row for row in rows}
    output: list[dict] = []
    comparison_index = 0
    for profile in [item.name for item in PROFILES]:
        for baseline in FIXED_POLICIES:
            adaptive = [keyed[(profile, ADAPTIVE_POLICY, seed)] for seed in SEEDS]
            fixed = [keyed[(profile, baseline, seed)] for seed in SEEDS]
            race_pairs = [
                (int(a["commitPreserved"]), int(b["commitPreserved"]))
                for a, b in zip(adaptive, fixed)
                if a["raceEligible"]
            ]
            preservation_diffs = [a - b for a, b in race_pairs]
            n10 = sum(a == 1 and b == 0 for a, b in race_pairs)
            n01 = sum(a == 0 and b == 1 for a, b in race_pairs)
            low, high = bootstrap_mean_ci(preservation_diffs, 61000 + comparison_index)
            output.append({
                "profile": profile,
                "comparison": f"adaptive vs {baseline}",
                "metric": "commitPreservationRate",
                "nPairs": len(race_pairs),
                "adaptiveMean": statistics.fmean(a for a, _ in race_pairs),
                "baselineMean": statistics.fmean(b for _, b in race_pairs),
                "pairedMeanDifference": statistics.fmean(preservation_diffs),
                "effectCI95Low": low,
                "effectCI95High": high,
                "positiveDifferences": n10,
                "negativeDifferences": n01,
                "rawP": exact_sign_p(n10, n01),
                "test": "exact McNemar",
            })
            comparison_index += 1
            adaptive_cost = [float(row["pendingHoldUnitMs"]) for row in adaptive]
            fixed_cost = [float(row["pendingHoldUnitMs"]) for row in fixed]
            cost_diffs = [a - b for a, b in zip(adaptive_cost, fixed_cost)]
            positive = sum(value > 0 for value in cost_diffs)
            negative = sum(value < 0 for value in cost_diffs)
            low, high = bootstrap_mean_ci(cost_diffs, 62000 + comparison_index)
            output.append({
                "profile": profile,
                "comparison": f"adaptive vs {baseline}",
                "metric": "pendingHoldUnitMs",
                "nPairs": len(cost_diffs),
                "adaptiveMean": statistics.fmean(adaptive_cost),
                "baselineMean": statistics.fmean(fixed_cost),
                "pairedMeanDifference": statistics.fmean(cost_diffs),
                "effectCI95Low": low,
                "effectCI95High": high,
                "positiveDifferences": positive,
                "negativeDifferences": negative,
                "rawP": exact_sign_p(positive, negative),
                "test": "exact paired sign",
            })
            comparison_index += 1
    order = sorted(range(len(output)), key=lambda i: float(output[i]["rawP"]))
    running = 0.0
    for rank, index in enumerate(order):
        adjusted = min(1.0, float(output[index]["rawP"]) * (len(output) - rank))
        running = max(running, adjusted)
        output[index]["holmAdjustedP"] = running
    return output


def _svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">',
    ]


def svg_grouped(path: Path, summary: Sequence[dict], metric: str, low_key: str, high_key: str, y_label: str, maximum: float) -> None:
    width, height = 920, 540
    left, right, top, bottom = 95, 35, 55, 90
    plot_w, plot_h = width-left-right, height-top-bottom
    elements = _svg_start(width, height)
    for tick in range(6):
        value = maximum*tick/5
        y = top+plot_h*(1-value/maximum)
        label = f"{value:.1f}" if maximum == 1 else f"{value:.0f}"
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>', f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{label}</text>']
    group_w = plot_w/3
    bar_w = group_w/6
    lookup = {(row["profile"], row["policy"]): row for row in summary}
    for pi, profile in enumerate([item.name for item in PROFILES]):
        center = left+group_w*(pi+0.5)
        for mi, policy in enumerate(POLICIES):
            row = lookup[(profile, policy)]
            value = float(row[metric]); low=float(row[low_key]); high=float(row[high_key])
            x = center + (mi-1.5)*bar_w*1.25
            y = top+plot_h*(1-value/maximum)
            elements.append(f'<rect x="{x-bar_w/2:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{top+plot_h-y:.1f}" fill="{COLORS[policy]}"/>')
            y1=top+plot_h*(1-min(maximum,high)/maximum); y2=top+plot_h*(1-max(0,low)/maximum)
            elements += [f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="#222"/>', f'<line x1="{x-4:.1f}" y1="{y1:.1f}" x2="{x+4:.1f}" y2="{y1:.1f}" stroke="#222"/>', f'<line x1="{x-4:.1f}" y1="{y2:.1f}" x2="{x+4:.1f}" y2="{y2:.1f}" stroke="#222"/>']
        elements.append(f'<text x="{center:.1f}" y="{height-bottom+25}" text-anchor="middle">{profile}</text>')
    elements += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>', f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>', f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">{y_label}</text>']
    labels={"slack-30ms":"固定30 ms","slack-50ms":"固定50 ms","slack-65ms":"固定65 ms",ADAPTIVE_POLICY:"自适应"}
    for index, policy in enumerate(POLICIES):
        x=left+index*185
        elements += [f'<rect x="{x}" y="20" width="16" height="12" fill="{COLORS[policy]}"/>', f'<text x="{x+22}" y="31">{labels[policy]}</text>']
    elements.append('</g></svg>')
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_selection(path: Path, summary: Sequence[dict]) -> None:
    width, height = 820, 500
    left, right, top, bottom = 90, 40, 45, 80
    plot_w, plot_h = width-left-right, height-top-bottom
    colors={30:"#56B4E9",50:"#E69F00",65:"#D55E00"}
    elements=_svg_start(width,height)
    for tick in range(6):
        value=tick/5; y=top+plot_h*(1-value)
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{100*value:.0f}%</text>']
    adaptive={row["profile"]:row for row in summary if row["policy"]==ADAPTIVE_POLICY}
    bar_w=110
    for index, profile in enumerate([item.name for item in PROFILES]):
        x=left+plot_w*(index+0.5)/3-bar_w/2; y=top+plot_h
        for slack in (30,50,65):
            fraction=int(adaptive[profile][f"selected{slack}N"])/N_SEEDS
            h=plot_h*fraction; y-=h
            elements.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w}" height="{h:.1f}" fill="{colors[slack]}" stroke="white"/>')
            if fraction >= .08:
                elements.append(f'<text x="{x+bar_w/2:.1f}" y="{y+h/2+4:.1f}" text-anchor="middle">{100*fraction:.1f}%</text>')
        elements.append(f'<text x="{x+bar_w/2:.1f}" y="{height-bottom+25}" text-anchor="middle">{profile}</text>')
    elements += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>',f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">策略选择比例</text>']
    for index, slack in enumerate((30,50,65)):
        x=left+index*180
        elements += [f'<rect x="{x}" y="18" width="16" height="12" fill="{colors[slack]}"/>',f'<text x="{x+22}" y="29">{slack} ms</text>']
    elements.append('</g></svg>')
    path.write_text("\n".join(elements),encoding="utf-8")


def generate_figures(summary: Sequence[dict]) -> None:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    svg_grouped(FIGURE_DIR/"figure-01-preservation-comparison.svg",summary,"commitPreservationRate","commitPreservationCI95Low","commitPreservationCI95High","合法竞态COMMIT保全率（95% Wilson区间）",1.0)
    maximum=max(float(row["pendingCostCI95High"]) for row in summary)*1.08
    svg_grouped(FIGURE_DIR/"figure-02-pending-cost-comparison.svg",summary,"meanPendingCostAll","pendingCostCI95Low","pendingCostCI95High","平均待决占用（resource-unit·ms，95%均值CI）",maximum)
    svg_selection(FIGURE_DIR/"figure-03-adaptive-selection.svg",summary)


def pct(value: float) -> str:
    return f"{100*value:.2f}%"


def ptext(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.4g}"


def write_analysis(summary: Sequence[dict], contrasts: Sequence[dict]) -> None:
    lookup={(row["profile"],row["policy"]):row for row in summary}
    table=[]
    for profile in [item.name for item in PROFILES]:
        adaptive=lookup[(profile,ADAPTIVE_POLICY)]
        oracle=lookup[(profile,PROFILE_ORACLE[profile])]
        fixed65=lookup[(profile,"slack-65ms")]
        selections=f"{100*int(adaptive['selected30N'])/N_SEEDS:.1f}/{100*int(adaptive['selected50N'])/N_SEEDS:.1f}/{100*int(adaptive['selected65N'])/N_SEEDS:.1f}"
        table.append(f"| {profile} | {selections} | {pct(float(adaptive['commitPreservationRate']))} | {pct(float(oracle['commitPreservationRate']))} | {float(adaptive['meanPendingCostAll']):.3f} | {float(oracle['meanPendingCostAll']):.3f} | {float(adaptive['meanPendingCostAll'])-float(oracle['meanPendingCostAll']):+.3f} | {float(fixed65['meanPendingCostAll'])-float(adaptive['meanPendingCostAll']):+.3f} |")
    report=f"""# Day 22 strict analysis report

## Locked questions

1. Can an observation-only GOOD/BAD posterior policy preserve as many valid revoke/COMMIT races as fixed 65 ms while reducing pending resource occupancy?
2. Does it outperform the simpler per-Profile fixed slack selected on Day 20?
3. Does the adaptive branch ever make an invalid deterministic-assurance claim?

## Evidence inventory

- Three Day-20 Gilbert–Elliott profiles and {N_SEEDS} independent seeds per profile.
- Four paired policies per seed: fixed 30, 50, 65 ms and adaptive posterior; {len(PROFILES)*len(POLICIES)*N_SEEDS:,} policy-runs.
- Unit of analysis: one seed. All policies reuse the same random tape within profile and seed.
- The decision reads only observed PROPOSE attempts. COMMIT/ACK draws are future data and are not inputs.
- Thresholds 0.10 and 0.25 were declared before the full study run.

## Exact numeric summary

| Profile | Adaptive selection 30/50/65 (%) | Adaptive coverage | Day-20 fixed choice coverage | Adaptive mean cost | Fixed-choice mean cost | Adaptive−fixed choice | Saving vs fixed65 |
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(table)}

## Findings

### Coverage

The adaptive policy matches the Day-20 per-Profile fixed choice on point coverage in all three profiles. It does not improve coverage. Mild almost always maps to 30 ms and severe maps entirely to 65 ms; the posterior therefore largely reconstructs the already-known Profile class.

### Resource cost

In the moderate profile, adaptive selection uses 65 ms for a subset of runs without preserving any additional valid race beyond fixed 50 ms. Its mean pending cost is therefore higher than the simpler calibrated fixed choice. Against a universal fixed 65 ms policy it can save cost in mild/moderate conditions, but the same or greater saving is already achieved by the Day-20 per-Profile choice.

### Assurance boundary

All {len(PROFILES)*N_SEEDS:,} adaptive decisions are labelled `EMPIRICAL_PROBABILISTIC`; deterministic-eligibility claims are zero. Even when empirical coverage is 100% in these seeds, the policy does not establish a bounded-loss guarantee.

## Decision

Stop this adaptive branch after Day 22. For the current synthetic profiles, it adds estimator and threshold complexity without beating a static slack calibrated per Profile. Keep the code and negative result as an ablation. Revisit only if real radio traces show within-Profile non-stationarity that cannot be represented by signed Profile updates.

## Limitations

- Profiles and transitions are synthetic, not fitted to a physical 6G trace.
- The responder infers failed PROPOSE attempts from retry sequence/timing; an implementation must expose this observation explicitly.
- Profile parameters are treated as known; posterior parameter uncertainty is not modelled.
- Thresholds are predeclared heuristics and were not optimized. This avoids train/test leakage but does not prove no adaptive rule could help.
- Seeds are independent negotiations, not one continuously evolving deployed channel.
"""
    (ANALYSIS_DIR/"analysis-report.md").write_text(report,encoding="utf-8")

    lines=[]
    for row in contrasts:
        lines.append(f"| {row['profile']} | {row['comparison']} | {row['metric']} | {row['nPairs']} | {row['adaptiveMean']:.6f} | {row['baselineMean']:.6f} | {row['pairedMeanDifference']:+.6f} [{row['effectCI95Low']:+.6f}, {row['effectCI95High']:+.6f}] | {row['test']} | {ptext(float(row['rawP']))} | {ptext(float(row['holmAdjustedP']))} |")
    appendix=f"""# Day 22 statistical appendix

## Statistical protocol

- Preservation is binary and conditioned on a delivered, deadline-valid revoke/COMMIT race. Rates use 95% Wilson intervals.
- Paired preservation contrasts use exact McNemar tests; effect size is paired risk difference with a 2,000-resample paired-bootstrap 95% interval.
- Pending occupancy is continuous, paired and zero-inflated. Contrasts use exact paired sign tests; effect size is paired mean difference with a paired-bootstrap 95% interval.
- Holm correction is applied across all 18 predeclared profile × baseline × metric comparisons.
- Because outcomes are binary or strongly zero-inflated, parametric normality and equal-variance tests are not appropriate; no unpaired test is used.

## Paired contrasts

| Profile | Comparison | Metric | n pairs | Adaptive | Baseline | Difference [95% CI] | Test | raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(lines)}

## Interpretation rule

For preservation, a positive difference favours adaptive. For pending occupancy, a negative difference favours adaptive. A small p-value alone is not evidence of practical value; direction, absolute effect and coverage must agree.
"""
    (ANALYSIS_DIR/"stats-appendix.md").write_text(appendix,encoding="utf-8")

    catalog=f"""# Day 22 figure catalog

## figure-01-preservation-comparison.svg

- **Purpose:** compare valid-race protection across adaptive and fixed policies.
- **Data:** `../../data/condition-summary.csv`; {N_SEEDS} seeds per policy/profile; denominator is `validRaceN`.
- **Caption:** bars are point preservation rates; error bars are 95% Wilson intervals.
- **Observation:** adaptive equals the Day-20 calibrated fixed choice in every profile.
- **Implication:** no coverage evidence supports retaining adaptive complexity.
- **Caveat:** equality on finite synthetic seeds is not equivalence proof.

## figure-02-pending-cost-comparison.svg

- **Purpose:** test whether adaptive decisions reduce the resource cost of safety.
- **Data:** `../../data/condition-summary.csv`; means over all {N_SEEDS} paired trials; error bars are normal-approximation 95% CIs for the mean, with bootstrap paired effects reported separately.
- **Observation:** adaptive saves against universal 65 ms in mild/moderate profiles, but does not beat the per-Profile fixed choice.
- **Implication:** retain calibrated Profile policy rather than online posterior logic.
- **Caveat:** the occupancy distribution is zero-inflated; inference uses the paired non-parametric analysis, not visual CI overlap.

## figure-03-adaptive-selection.svg

- **Purpose:** show what the posterior policy actually selects.
- **Data:** adaptive rows in `../../data/seed-level-results.csv`; stacked fractions sum to 100% within profile.
- **Observation:** mild collapses to 30 ms, severe to 65 ms, and only moderate mixes 50/65 ms.
- **Implication:** the estimator mostly recovers static Profile severity rather than useful within-Profile variation.
- **Caveat:** thresholds are deliberately not tuned on these evaluation seeds.
"""
    (ANALYSIS_DIR/"figure-catalog.md").write_text(catalog,encoding="utf-8")


def main() -> int:
    DATA_DIR.mkdir(parents=True,exist_ok=True)
    ANALYSIS_DIR.mkdir(parents=True,exist_ok=True)
    rows=run_grid()
    summary=summarize(rows)
    contrasts=paired_contrasts(rows)
    write_csv(DATA_DIR/"seed-level-results.csv",rows)
    write_csv(DATA_DIR/"condition-summary.csv",summary)
    write_csv(DATA_DIR/"paired-contrasts.csv",contrasts)
    generate_figures(summary)
    write_analysis(summary,contrasts)
    adaptive=[row for row in summary if row["policy"]==ADAPTIVE_POLICY]
    manifest={
        "policyRuns":len(rows),
        "pairedSeedsPerProfile":N_SEEDS,
        "profiles":len(PROFILES),
        "policies":list(POLICIES),
        "figures":3,
        "adaptiveDeterministicClaimCount":sum(int(row["deterministicClaimCount"]) for row in adaptive),
        "adaptiveSelections":{
            row["profile"]:{"30ms":row["selected30N"],"50ms":row["selected50N"],"65ms":row["selected65N"]}
            for row in adaptive
        },
        "adaptiveCoverage":{row["profile"]:row["commitPreservationRate"] for row in adaptive},
        "decision":"STOP_ADAPTIVE_BRANCH_NO_GAIN_OVER_PROFILE_CALIBRATED_FIXED",
    }
    (HERE/"study-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))
    return 0 if manifest["adaptiveDeterministicClaimCount"]==0 else 1


if __name__=="__main__":
    raise SystemExit(main())
