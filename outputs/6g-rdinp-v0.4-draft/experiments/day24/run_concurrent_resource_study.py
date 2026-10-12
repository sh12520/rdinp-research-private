"""Run Day-24 paired concurrency/resource-change study and analysis."""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Sequence

from concurrent_resource_simulator import (
    METHOD_FULL,
    METHOD_MESSAGE,
    METHOD_NO_PENDING,
    METHOD_TIMEOUT,
    METHODS,
    make_scenario_tape,
    run_scenario,
)


HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
ANALYSIS_DIR = HERE / "analysis-output"
FIGURE_DIR = ANALYSIS_DIR / "figures"
N_SEEDS = 300
SEEDS = list(range(51001, 51001 + N_SEEDS))
CONCURRENCIES = (2, 4, 8, 16)
CHANGE_PROBABILITIES = (0.0, 0.25, 0.50, 0.75)
LOSS_PROBABILITIES = (0.05, 0.15, 0.30)
FOCAL = (8, 0.50, 0.15)
COLORS = {
    METHOD_MESSAGE: "#999999",
    METHOD_TIMEOUT: "#E69F00",
    METHOD_NO_PENDING: "#D55E00",
    METHOD_FULL: "#0072B2",
}
SHORT = {
    METHOD_MESSAGE: "构造一次发送",
    METHOD_TIMEOUT: "构造固定超时",
    METHOD_NO_PENDING: "无待决RDINP",
    METHOD_FULL: "完整RDINP",
}


def write_csv(path: Path, rows: Sequence[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def wilson(successes: int, n: int) -> tuple[float, float]:
    if not n:
        return math.nan, math.nan
    z = 1.959963984540054
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def mean_stats(values: Sequence[float]) -> dict:
    clean = [float(value) for value in values if not math.isnan(float(value))]
    if not clean:
        return {"n": 0, "mean": math.nan, "sd": math.nan, "low": math.nan, "high": math.nan, "median": math.nan, "iqr": math.nan}
    ordered = sorted(clean)
    n = len(clean)
    mean = statistics.fmean(clean)
    sd = statistics.stdev(clean) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n)
    return {
        "n": n, "mean": mean, "sd": sd, "low": mean-half, "high": mean+half,
        "median": statistics.median(ordered),
        "iqr": ordered[int(.75*(n-1))] - ordered[int(.25*(n-1))],
    }


def run_grid() -> list[dict]:
    rows = []
    tapes = {
        (concurrency, seed): make_scenario_tape(seed, concurrency)
        for concurrency in CONCURRENCIES for seed in SEEDS
    }
    for concurrency in CONCURRENCIES:
        for change in CHANGE_PROBABILITIES:
            for loss in LOSS_PROBABILITIES:
                for seed in SEEDS:
                    for method in METHODS:
                        row = run_scenario(
                            method=method,
                            concurrency=concurrency,
                            change_probability=change,
                            loss_probability=loss,
                            seed=seed,
                            tape=tapes[(concurrency, seed)],
                        )
                        row.pop("trace", None)
                        rows.append(row)
    return rows


CONTINUOUS = (
    "committedCount", "committedAmount", "safeUtilization", "feasibleUtilization",
    "meanConfirmedLatencyMs", "p95ConfirmedLatencyMs", "tentativeHoldUnitMs",
    "pendingHoldUnitMs", "physicalTransmissions", "wireBytes",
)


def summarize(rows: Sequence[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[(row["method"], row["concurrency"], row["changeProbability"], row["lossProbability"])].append(row)
    output = []
    for method in METHODS:
        for concurrency in CONCURRENCIES:
            for change in CHANGE_PROBABILITIES:
                for loss in LOSS_PROBABILITIES:
                    group = groups[(method, concurrency, change, loss)]
                    violation_n = sum(int(row["capacityViolation"]) for row in group)
                    low, high = wilson(violation_n, len(group))
                    race_n = sum(int(row["inFlightRaceN"]) for row in group)
                    preserved_n = sum(int(row["inFlightPreservedN"]) for row in group)
                    race_low, race_high = wilson(preserved_n, race_n)
                    result = {
                        "method": method, "concurrency": concurrency,
                        "changeProbability": change, "lossProbability": loss,
                        "n": len(group), "capacityViolationN": violation_n,
                        "capacityViolationRate": violation_n/len(group),
                        "capacityViolationCI95Low": low, "capacityViolationCI95High": high,
                        "lowerBoundViolationN": sum(int(row["lowerBoundViolated"]) for row in group),
                        "inFlightRaceN": race_n, "inFlightPreservedN": preserved_n,
                        "inFlightPreservationRate": preserved_n/race_n if race_n else "",
                        "inFlightPreservationCI95Low": race_low,
                        "inFlightPreservationCI95High": race_high,
                        "staleOfferCommitN": sum(int(row["staleOfferCommitCount"]) for row in group),
                    }
                    for metric in CONTINUOUS:
                        stats = mean_stats([row[metric] for row in group])
                        result[f"{metric}N"] = stats["n"]
                        result[f"mean{metric[0].upper()+metric[1:]}"] = stats["mean"]
                        result[f"sd{metric[0].upper()+metric[1:]}"] = stats["sd"]
                        result[f"{metric}MeanCI95Low"] = stats["low"]
                        result[f"{metric}MeanCI95High"] = stats["high"]
                        result[f"median{metric[0].upper()+metric[1:]}"] = stats["median"]
                        result[f"iqr{metric[0].upper()+metric[1:]}"] = stats["iqr"]
                    output.append(result)
    return output


def exact_sign_p(positive: int, negative: int) -> float:
    n = positive + negative
    if not n:
        return 1.0
    smaller = min(positive, negative)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(smaller+1)) / (2**n))


def bootstrap_ci(values: Sequence[float], seed: int, draws: int = 2000) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(values)
    estimates = [sum(values[rng.randrange(n)] for _ in range(n))/n for _ in range(draws)]
    estimates.sort()
    return estimates[int(.025*draws)], estimates[int(.975*draws)-1]


def paired_contrasts(rows: Sequence[dict]) -> list[dict]:
    concurrency, change, loss = FOCAL
    focal = [
        row for row in rows
        if row["concurrency"] == concurrency
        and row["changeProbability"] == change
        and row["lossProbability"] == loss
    ]
    keyed = {(row["method"], row["seed"]): row for row in focal}
    output = []
    contrast_index = 0

    def add(metric: str, baseline: str, binary: bool, pair_filter=None):
        nonlocal contrast_index
        pairs = []
        for seed in SEEDS:
            a = keyed[(METHOD_FULL, seed)]
            b = keyed[(baseline, seed)]
            if pair_filter and not pair_filter(a, b):
                continue
            av = float(a[metric])
            bv = float(b[metric])
            if math.isnan(av) or math.isnan(bv):
                continue
            pairs.append((av, bv))
        differences = [a-b for a, b in pairs]
        positive = sum(value > 0 for value in differences)
        negative = sum(value < 0 for value in differences)
        low, high = bootstrap_ci(differences, 71000+contrast_index)
        output.append({
            "comparison": f"full vs {baseline}", "metric": metric,
            "nPairs": len(pairs), "fullMean": statistics.fmean(a for a, _ in pairs),
            "baselineMean": statistics.fmean(b for _, b in pairs),
            "pairedMeanDifference": statistics.fmean(differences),
            "effectCI95Low": low, "effectCI95High": high,
            "positiveDifferences": positive, "negativeDifferences": negative,
            "rawP": exact_sign_p(positive, negative),
            "test": "exact McNemar" if binary else "exact paired sign",
        })
        contrast_index += 1

    for baseline in (METHOD_MESSAGE, METHOD_TIMEOUT, METHOD_NO_PENDING):
        add("capacityViolation", baseline, True)
    for baseline in (METHOD_MESSAGE, METHOD_TIMEOUT, METHOD_NO_PENDING):
        add("safeUtilization", baseline, False)
    add(
        "inFlightPreservationRate", METHOD_NO_PENDING, False,
        lambda a, b: a["inFlightRaceN"] > 0 and b["inFlightRaceN"] > 0,
    )
    add("pendingHoldUnitMs", METHOD_NO_PENDING, False)
    add("p95ConfirmedLatencyMs", METHOD_TIMEOUT, False)

    order = sorted(range(len(output)), key=lambda i: float(output[i]["rawP"]))
    running = 0.0
    for rank, index in enumerate(order):
        adjusted = min(1.0, float(output[index]["rawP"]) * (len(output)-rank))
        running = max(running, adjusted)
        output[index]["holmAdjustedP"] = running
    return output


def _svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">',
    ]


def svg_lines(path: Path, summary: Sequence[dict], x_values, metric: str, low_key: str, high_key: str, y_label: str, selector) -> None:
    width, height = 900, 530
    left, right, top, bottom = 90, 35, 45, 80
    plot_w, plot_h = width-left-right, height-top-bottom
    rows = [row for row in summary if selector(row)]
    maximum = max(1.0, max(float(row[high_key]) for row in rows if not math.isnan(float(row[high_key]))))
    elements = _svg_start(width, height)
    for tick in range(6):
        value = maximum*tick/5
        y = top+plot_h*(1-value/maximum)
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>', f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.2f}</text>']
    sx = lambda value: left+plot_w*(x_values.index(value)/(len(x_values)-1) if len(x_values)>1 else .5)
    dashes = ["", "8 5", "2 4", "10 4 2 4"]
    for mi, method in enumerate(METHODS):
        method_rows = {row["concurrency"] if tuple(x_values)==CONCURRENCIES else row["changeProbability"]: row for row in rows if row["method"]==method}
        points = []
        for xvalue in x_values:
            row = method_rows[xvalue]
            value=float(row[metric]); low=float(row[low_key]); high=float(row[high_key])
            x=sx(xvalue); y=top+plot_h*(1-value/maximum)
            points.append(f"{x:.1f},{y:.1f}")
            y1=top+plot_h*(1-high/maximum); y2=top+plot_h*(1-low/maximum)
            elements += [f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="{COLORS[method]}"/>', f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="white" stroke="{COLORS[method]}" stroke-width="2"/>']
        dash=f' stroke-dasharray="{dashes[mi]}"' if dashes[mi] else ""
        elements.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{COLORS[method]}" stroke-width="2.2"{dash}/>')
    for xvalue in x_values:
        x=sx(xvalue); elements.append(f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle">{xvalue}</text>')
    elements += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>', f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>', f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">{y_label}</text>']
    for index, method in enumerate(METHODS):
        x=left+index*190; dash=f' stroke-dasharray="{dashes[index]}"' if dashes[index] else ""
        elements += [f'<line x1="{x}" y1="20" x2="{x+28}" y2="20" stroke="{COLORS[method]}" stroke-width="2.2"{dash}/>', f'<text x="{x+34}" y="25">{SHORT[method]}</text>']
    elements.append("</g></svg>")
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_race(path: Path, summary: Sequence[dict]) -> None:
    relevant = [
        row for row in summary
        if row["concurrency"] == 8 and row["lossProbability"] == .15
        and row["method"] in {METHOD_NO_PENDING, METHOD_FULL}
    ]
    # Add placeholders for the two constructed methods so the shared renderer is not misused.
    width, height = 820, 500
    left, right, top, bottom = 90, 35, 40, 80
    plot_w, plot_h = width-left-right, height-top-bottom
    elements = _svg_start(width, height)
    for tick in range(6):
        value=tick/5; y=top+plot_h*(1-value)
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>', f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.1f}</text>']
    xvals=list(CHANGE_PROBABILITIES)
    sx=lambda v:left+plot_w*xvals.index(v)/(len(xvals)-1)
    for method,dash in ((METHOD_NO_PENDING,"8 5"),(METHOD_FULL,"")):
        points=[]
        lookup={row["changeProbability"]:row for row in relevant if row["method"]==method}
        for value in xvals:
            row=lookup[value]
            rate=float(row["inFlightPreservationRate"]) if row["inFlightPreservationRate"]!="" else 0.0
            low=float(row["inFlightPreservationCI95Low"]) if row["inFlightRaceN"] else 0.0
            high=float(row["inFlightPreservationCI95High"]) if row["inFlightRaceN"] else 0.0
            x=sx(value); y=top+plot_h*(1-rate); points.append(f"{x:.1f},{y:.1f}")
            y1=top+plot_h*(1-high); y2=top+plot_h*(1-low)
            elements += [f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="{COLORS[method]}"/>',f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="white" stroke="{COLORS[method]}" stroke-width="2"/>',f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle">{value}</text>']
        dash_attr=f' stroke-dasharray="{dash}"' if dash else ""
        elements.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{COLORS[method]}" stroke-width="2.3"{dash_attr}/>')
    elements += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>',f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',f'<text x="{left+plot_w/2}" y="{height-18}" text-anchor="middle">资源变化概率γ</text>',f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">在途COMMIT保全率（95% Wilson区间）</text>']
    for i,method in enumerate((METHOD_NO_PENDING,METHOD_FULL)):
        x=left+i*210; dash=' stroke-dasharray="8 5"' if method==METHOD_NO_PENDING else ""
        elements += [f'<line x1="{x}" y1="20" x2="{x+30}" y2="20" stroke="{COLORS[method]}" stroke-width="2.2"{dash}/>',f'<text x="{x+37}" y="25">{SHORT[method]}</text>']
    elements.append("</g></svg>"); path.write_text("\n".join(elements),encoding="utf-8")


def generate_figures(summary: Sequence[dict]) -> None:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    svg_lines(
        FIGURE_DIR/"figure-01-capacity-violation-vs-concurrency.svg", summary,
        CONCURRENCIES, "capacityViolationRate", "capacityViolationCI95Low", "capacityViolationCI95High",
        "容量违例率（95% Wilson区间）",
        lambda row: row["changeProbability"]==.5 and row["lossProbability"]==.15,
    )
    svg_lines(
        FIGURE_DIR/"figure-02-safe-utilization-vs-concurrency.svg", summary,
        CONCURRENCIES, "meanSafeUtilization", "safeUtilizationMeanCI95Low", "safeUtilizationMeanCI95High",
        "安全调整资源利用率（均值95% CI）",
        lambda row: row["changeProbability"]==.5 and row["lossProbability"]==.15,
    )
    svg_race(FIGURE_DIR/"figure-03-inflight-preservation-vs-change.svg", summary)
    svg_lines(
        FIGURE_DIR/"figure-04-pending-cost-vs-change.svg", summary,
        CHANGE_PROBABILITIES, "meanPendingHoldUnitMs", "pendingHoldUnitMsMeanCI95Low", "pendingHoldUnitMsMeanCI95High",
        "REVOKE_PENDING占用（resource-unit·ms）",
        lambda row: row["concurrency"]==8 and row["lossProbability"]==.15,
    )


def pct(value: float) -> str:
    return f"{100*value:.1f}%"


def ptext(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.4g}"


def write_analysis(summary: Sequence[dict], contrasts: Sequence[dict]) -> None:
    n, gamma, loss = FOCAL
    lookup={(row["method"],row["concurrency"],row["changeProbability"],row["lossProbability"]):row for row in summary}
    rows=[lookup[(method,n,gamma,loss)] for method in METHODS]
    table=[]
    for row in rows:
        race = pct(float(row["inFlightPreservationRate"])) if row["inFlightPreservationRate"] != "" else "n/a"
        table.append(f"| {SHORT[row['method']]} | {pct(float(row['capacityViolationRate']))} | {race} ({row['inFlightRaceN']}) | {float(row['meanSafeUtilization']):.3f} | {float(row['meanCommittedCount']):.3f} | {float(row['meanP95ConfirmedLatencyMs']):.2f} | {float(row['meanPendingHoldUnitMs']):.1f} |")
    analysis=f"""# Day 24 strict analysis report

## Locked questions

1. Under concurrent demand and bounded capacity reduction, which mechanisms avoid capacity violation?
2. Does `REVOKE_PENDING` preserve in-flight commits relative to an otherwise identical RDINP ablation?
3. What utilization, latency and pending-occupancy costs accompany safety?

## Evidence inventory

- Four paired mechanisms, four concurrency levels, four change probabilities, three packet-loss rates and {N_SEEDS} common seeds.
- {len(METHODS)*len(CONCURRENCIES)*len(CHANGE_PROBABILITIES)*len(LOSS_PROBABILITIES)*N_SEEDS:,} method-runs.
- Unit of analysis: one scenario seed; methods share arrivals, demands, resource change and message tapes within condition.
- Observed capacity 100; declared maximum reduction 25; deterministic lower bound 75; actual reduction 5–25 when change occurs.
- Constructed message baselines isolate missing reservation/version semantics and are not normative A2A implementations.

## Focal numeric summary

Condition: N={n}, γ={gamma}, packet loss={loss}; {N_SEEDS} paired seeds per method.

| Method | Capacity violation | In-flight preservation (races) | Safe utilization | Mean commits | Mean within-batch P95 latency ms | Pending-only cost |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(table)}

## Findings

Full RDINP and the no-pending ablation maintain zero capacity violations because both use atomic reservation against the signed lower bound. The constructed baselines can commit from stale concurrent offers, and their violation rate rises with concurrency.

The ablation's safety is obtained by rejecting delayed commits after releasing reservations. Full RDINP retains the reservation across revoke and preserves eligible in-flight commits while still keeping committed plus tentative allocation at or below 75. This isolates `REVOKE_PENDING` as a consistency/liveness mechanism rather than the source of no-oversell.

Raw utilization can reward unsafe overcommit, so the primary efficiency view is `safeUtilization`: utilization is set to zero for a scenario that ever enters capacity violation. Full RDINP's pending-only occupancy quantifies the explicit price of preserving in-flight commits.

## Decision

Retain both components: conservative lower-bound admission is responsible for no-oversell, while `REVOKE_PENDING` is responsible for preserving already exposed offers/commits during a resource-version transition. They must remain separate protocol invariants and separate ablations in the paper.

## Limitations

- One resource, one capacity-change event and a perfectly valid lower-bound contract are modelled.
- The constructed baselines are mechanism controls, not measurements of A2A implementations.
- Requests do not retry after resource rejection.
- Queueing, cryptographic cost and distributed storage latency are absent.
- Within-scenario P95 uses at most N confirmed requests and is descriptive; inferential comparisons use paired scenario-level values.
"""
    (ANALYSIS_DIR/"analysis-report.md").write_text(analysis,encoding="utf-8")

    lines=[]
    for row in contrasts:
        lines.append(f"| {row['comparison']} | {row['metric']} | {row['nPairs']} | {row['fullMean']:.4f} | {row['baselineMean']:.4f} | {row['pairedMeanDifference']:+.4f} [{row['effectCI95Low']:+.4f}, {row['effectCI95High']:+.4f}] | {row['test']} | {ptext(float(row['rawP']))} | {ptext(float(row['holmAdjustedP']))} |")
    appendix=f"""# Day 24 statistical appendix

## Protocol

- Binary capacity violation uses rates and 95% Wilson intervals; paired contrasts use exact McNemar tests.
- Utilization, latency, preservation fraction and occupancy are paired, bounded or zero-inflated; contrasts use exact paired sign tests.
- Effect sizes are paired mean/risk differences with 2,000-resample paired-bootstrap 95% intervals.
- Holm correction covers all {len(contrasts)} predeclared focal comparisons.
- Summaries include mean, sample SD, mean 95% CI, median and IQR in `condition-summary.csv`.
- No unpaired test is used because methods share each scenario tape.

## Focal paired contrasts

| Comparison | Metric | n | Full | Baseline | Difference [95% CI] | Test | raw p | Holm p |
|---|---|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(lines)}

## Metric boundaries

- `capacityViolation`: committed demand exceeds actual capacity at change or commit.
- `safeUtilization`: committed/final capacity if no violation occurred, otherwise zero.
- `inFlightPreservationRate`: accepted in-flight commits divided by eligible races within a scenario.
- `pendingHoldUnitMs`: demand-time area only while state is `REVOKE_PENDING`.
- `p95ConfirmedLatencyMs`: nearest-rank P95 among confirmed requests in one scenario; missing when none confirm.
"""
    (ANALYSIS_DIR/"stats-appendix.md").write_text(appendix,encoding="utf-8")

    catalog=f"""# Day 24 figure catalog

## figure-01-capacity-violation-vs-concurrency.svg

- **Purpose:** identify which mechanisms remain safe as concurrent negotiations increase.
- **Data:** `../../data/condition-summary.csv`; γ=0.5, loss=0.15; n={N_SEEDS} paired seeds per point; Wilson intervals.
- **Observation:** both RDINP variants remain at zero while constructed non-reservation baselines rise.
- **Implication:** atomic lower-bound reservation is necessary for no-oversell in this model.

## figure-02-safe-utilization-vs-concurrency.svg

- **Purpose:** compare useful utilization without rewarding unsafe overcommit.
- **Data:** same focal slice; means and 95% mean CIs.
- **Observation:** unsafe scenarios collapse to zero in the baselines; RDINP retains bounded utilization.
- **Implication:** report utilization jointly with safety, never alone.

## figure-03-inflight-preservation-vs-change.svg

- **Purpose:** isolate `REVOKE_PENDING` from the shared RDINP reservation core.
- **Data:** N=8, loss=0.15; race-level rates with Wilson intervals.
- **Observation:** full RDINP preserves eligible races; immediate-release ablation rejects them.
- **Implication:** keep pending protection independently of the no-oversell mechanism.

## figure-04-pending-cost-vs-change.svg

- **Purpose:** quantify the explicit resource-time price of pending protection.
- **Data:** N=8, loss=0.15; mean pending-only occupancy and 95% mean CIs.
- **Observation:** only full RDINP pays pending-state cost, increasing with change probability.
- **Implication:** use the minimum proven receive window and avoid holding until the global deadline.
"""
    (ANALYSIS_DIR/"figure-catalog.md").write_text(catalog,encoding="utf-8")


def main() -> int:
    DATA_DIR.mkdir(parents=True,exist_ok=True)
    rows=run_grid()
    summary=summarize(rows)
    contrasts=paired_contrasts(rows)
    write_csv(DATA_DIR/"seed-level-results.csv",rows)
    write_csv(DATA_DIR/"condition-summary.csv",summary)
    write_csv(DATA_DIR/"paired-contrasts.csv",contrasts)
    generate_figures(summary)
    write_analysis(summary,contrasts)
    example_tape=make_scenario_tape(51001,8)
    example={method:run_scenario(method=method,concurrency=8,change_probability=1.0,loss_probability=.15,seed=51001,tape=example_tape) for method in METHODS}
    (DATA_DIR/"paired-contention-example.json").write_text(json.dumps(example,ensure_ascii=False,indent=2),encoding="utf-8")
    full=[row for row in rows if row["method"]==METHOD_FULL]
    ablated=[row for row in rows if row["method"]==METHOD_NO_PENDING]
    full_races=sum(int(row["inFlightRaceN"]) for row in full)
    ablated_races=sum(int(row["inFlightRaceN"]) for row in ablated)
    manifest={
        "methodRuns":len(rows),"pairedSeedsPerCondition":N_SEEDS,
        "conditions":len(CONCURRENCIES)*len(CHANGE_PROBABILITIES)*len(LOSS_PROBABILITIES),
        "fullCapacityViolationCount":sum(int(row["capacityViolation"]) for row in full),
        "fullLowerBoundViolationCount":sum(int(row["lowerBoundViolated"]) for row in full),
        "fullInFlightRaces":full_races,
        "fullInFlightPreservationRate":sum(int(row["inFlightPreservedN"]) for row in full)/full_races,
        "noPendingInFlightRaces":ablated_races,
        "noPendingInFlightPreservationRate":sum(int(row["inFlightPreservedN"]) for row in ablated)/ablated_races,
        "figures":4,
    }
    (HERE/"study-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))
    return 0 if (
        manifest["fullCapacityViolationCount"]==0
        and manifest["fullLowerBoundViolationCount"]==0
        and manifest["fullInFlightPreservationRate"]==1.0
        and manifest["noPendingInFlightPreservationRate"]==0.0
    ) else 1


if __name__=="__main__":
    raise SystemExit(main())
