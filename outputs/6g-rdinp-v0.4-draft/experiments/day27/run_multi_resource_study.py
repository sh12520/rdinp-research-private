"""Run paired Day27 multi-resource mechanism study and strict analysis bundle."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Sequence

from multi_resource_simulator import (
    METHOD_ATOMIC, METHOD_EAGER, METHOD_ORDERED, METHOD_UNORDERED, METHODS,
    RequestTape, ScenarioTape, make_scenario_tape, run_scenario,
)


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis-output"
FIGURES = ANALYSIS / "figures"
N_SEEDS = 300
SEEDS = tuple(range(61001, 61001 + N_SEEDS))
CONCURRENCIES = (2, 4, 8, 16)
DIMENSIONS = (2, 3)
LOSS_PROBABILITIES = (.05, .15, .30)
FOCAL = (8, 2, .15)
COLORS = {
    METHOD_EAGER: "#D55E00", METHOD_UNORDERED: "#CC79A7",
    METHOD_ORDERED: "#E69F00", METHOD_ATOMIC: "#0072B2",
}
SHORT = {
    METHOD_EAGER: "逐资源立即提交", METHOD_UNORDERED: "无序持有等待",
    METHOD_ORDERED: "有序持有等待", METHOD_ATOMIC: "RDINP原子向量",
}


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
    if not n:
        return math.nan, math.nan
    z = 1.959963984540054
    p = successes / n
    den = 1 + z*z/n
    center = (p + z*z/(2*n))/den
    half = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return max(0.0, center-half), min(1.0, center+half)


def mean_stats(values: Sequence[float]) -> dict:
    clean = [float(value) for value in values]
    n = len(clean)
    mean = statistics.fmean(clean)
    sd = statistics.stdev(clean) if n > 1 else 0.0
    half = 1.96*sd/math.sqrt(n)
    ordered = sorted(clean)
    return {"mean": mean, "sd": sd, "low": mean-half, "high": mean+half,
            "median": statistics.median(clean),
            "iqr": ordered[int(.75*(n-1))]-ordered[int(.25*(n-1))]}


def run_grid() -> list[dict]:
    rows = []
    tapes = {(n, d, seed): make_scenario_tape(seed, n, d) for n in CONCURRENCIES for d in DIMENSIONS for seed in SEEDS}
    for n in CONCURRENCIES:
        for d in DIMENSIONS:
            for loss in LOSS_PROBABILITIES:
                for seed in SEEDS:
                    tape = tapes[(n, d, seed)]
                    for method in METHODS:
                        row = run_scenario(method=method, concurrency=n, dimensions=d, loss_probability=loss, seed=seed, tape=tape)
                        row["committedVector"] = json.dumps(row["committedVector"], separators=(",", ":"))
                        row["tentativeVector"] = json.dumps(row["tentativeVector"], separators=(",", ":"))
                        row.pop("trace", None)
                        rows.append(row)
    return rows


BINARY = ("bundleAtomicityViolation", "deadlockDetected", "scalarCapacityViolation", "terminalAllOrNothing")
CONTINUOUS = ("completedBundles", "bundleCompletionRate", "partialCommitRequestCount", "partialHoldUnitRounds", "tentativeHoldUnitRounds", "meanResourceUtilization", "physicalTransmissions")


def summarize(rows: Sequence[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["method"], row["concurrency"], row["dimensions"], row["lossProbability"])].append(row)
    output = []
    for method in METHODS:
        for n in CONCURRENCIES:
            for d in DIMENSIONS:
                for loss in LOSS_PROBABILITIES:
                    group = groups[(method, n, d, loss)]
                    result = {"method": method, "concurrency": n, "dimensions": d, "lossProbability": loss, "nSeeds": len(group)}
                    for metric in BINARY:
                        count = sum(int(row[metric]) for row in group)
                        low, high = wilson(count, len(group))
                        stem = metric[0].upper()+metric[1:]
                        result[f"sum{stem}"] = count
                        result[f"rate{stem}"] = count/len(group)
                        result[f"ci95Low{stem}"] = low
                        result[f"ci95High{stem}"] = high
                    for metric in CONTINUOUS:
                        stats = mean_stats([float(row[metric]) for row in group])
                        stem = metric[0].upper()+metric[1:]
                        for key, value in stats.items():
                            result[f"{key}{stem}"] = value
                    output.append(result)
    return output


def exact_sign_p(positive: int, negative: int) -> float:
    n = positive + negative
    if not n:
        return 1.0
    smaller = min(positive, negative)
    return min(1.0, 2*sum(math.comb(n, i) for i in range(smaller+1))/(2**n))


def bootstrap_ci(values: Sequence[float], seed: int, draws: int = 2000) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(values)
    estimates = [sum(values[rng.randrange(n)] for _ in range(n))/n for _ in range(draws)]
    estimates.sort()
    return estimates[int(.025*draws)], estimates[int(.975*draws)-1]


def paired_contrasts(rows: Sequence[dict]) -> list[dict]:
    n, d, loss = FOCAL
    focal = [row for row in rows if row["concurrency"] == n and row["dimensions"] == d and row["lossProbability"] == loss]
    keyed = {(row["method"], row["seed"]): row for row in focal}
    specs = [
        (METHOD_EAGER, "bundleAtomicityViolation", True),
        (METHOD_UNORDERED, "deadlockDetected", True),
        (METHOD_ORDERED, "deadlockDetected", True),
        (METHOD_EAGER, "scalarCapacityViolation", True),
        (METHOD_UNORDERED, "scalarCapacityViolation", True),
        (METHOD_ORDERED, "scalarCapacityViolation", True),
        (METHOD_EAGER, "completedBundles", False),
        (METHOD_UNORDERED, "completedBundles", False),
        (METHOD_ORDERED, "completedBundles", False),
        (METHOD_UNORDERED, "partialHoldUnitRounds", False),
        (METHOD_ORDERED, "partialHoldUnitRounds", False),
        (METHOD_ORDERED, "physicalTransmissions", False),
    ]
    output = []
    for index, (baseline, metric, binary) in enumerate(specs):
        pairs = [(float(keyed[(METHOD_ATOMIC, seed)][metric]), float(keyed[(baseline, seed)][metric])) for seed in SEEDS]
        differences = [a-b for a, b in pairs]
        positive = sum(value > 0 for value in differences)
        negative = sum(value < 0 for value in differences)
        low, high = bootstrap_ci(differences, 81000+index)
        output.append({
            "comparison": f"{METHOD_ATOMIC} vs {baseline}", "metric": metric,
            "nPairs": len(pairs), "atomicMean": statistics.fmean(a for a, _ in pairs),
            "baselineMean": statistics.fmean(b for _, b in pairs),
            "pairedMeanDifference": statistics.fmean(differences),
            "effectCI95Low": low, "effectCI95High": high,
            "positiveDifferences": positive, "negativeDifferences": negative,
            "rawP": exact_sign_p(positive, negative),
            "test": "exact McNemar" if binary else "exact paired sign",
        })
    order = sorted(range(len(output)), key=lambda i: float(output[i]["rawP"]))
    running = 0.0
    for rank, index in enumerate(order):
        adjusted = min(1.0, float(output[index]["rawP"])*(len(output)-rank))
        running = max(running, adjusted)
        output[index]["holmAdjustedP"] = running
    return output


def svg_start(width: int, height: int) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="white"/>',
            '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">']


def plot_lines(path: Path, summary: Sequence[dict], metric: str, low: str, high: str, y_label: str) -> None:
    rows = [row for row in summary if row["dimensions"] == 2 and row["lossProbability"] == .15]
    width, height = 900, 520
    left, top, right, bottom = 85, 40, 30, 80
    pw, ph = width-left-right, height-top-bottom
    maximum = max(1.0, max(float(row[high]) for row in rows))
    e = svg_start(width, height)
    for tick in range(6):
        value = maximum*tick/5
        y = top+ph*(1-value/maximum)
        e += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',
              f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end">{value:.2f}</text>']
    sx = lambda value: left+pw*CONCURRENCIES.index(value)/(len(CONCURRENCIES)-1)
    for method in METHODS:
        lookup = {int(row["concurrency"]): row for row in rows if row["method"] == method}
        points = []
        for n in CONCURRENCIES:
            row = lookup[n]
            value, lo, hi = float(row[metric]), float(row[low]), float(row[high])
            x, y = sx(n), top+ph*(1-value/maximum)
            points.append(f"{x:.1f},{y:.1f}")
            y1, y2 = top+ph*(1-hi/maximum), top+ph*(1-lo/maximum)
            e += [f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="{COLORS[method]}"/>',
                  f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="white" stroke="{COLORS[method]}" stroke-width="2"/>']
        e.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{COLORS[method]}" stroke-width="2.2"/>')
    for n in CONCURRENCIES:
        e.append(f'<text x="{sx(n):.1f}" y="{height-bottom+24}" text-anchor="middle">{n}</text>')
    e += [f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',
          f'<text x="{left+pw/2}" y="{height-18}" text-anchor="middle">并发意图数</text>',
          f'<text x="20" y="{top+ph/2}" text-anchor="middle" transform="rotate(-90 20 {top+ph/2})">{y_label}</text>']
    for index, method in enumerate(METHODS):
        x = 90+index*195
        e += [f'<line x1="{x}" y1="20" x2="{x+25}" y2="20" stroke="{COLORS[method]}" stroke-width="2.2"/>',
              f'<text x="{x+31}" y="25">{SHORT[method]}</text>']
    e.append("</g></svg>")
    path.write_text("\n".join(e), encoding="utf-8")


def forced_example() -> dict:
    good = (.9, .9, .9)
    tape = ScenarioTape(2, (
        RequestTape("n-00", 0, (60, 60), (0, 1), good, good),
        RequestTape("n-01", 0, (60, 60), (1, 0), good, good),
    ))
    return {method: run_scenario(method=method, concurrency=2, dimensions=2, loss_probability=.1, seed=1, tape=tape) for method in METHODS}


def format_p(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.6g}"


def write_analysis(summary: Sequence[dict], contrasts: Sequence[dict], rows: Sequence[dict]) -> None:
    focal_rows = [row for row in summary if row["concurrency"] == 8 and row["dimensions"] == 2 and row["lossProbability"] == .15]
    lookup = {row["method"]: row for row in focal_rows}
    all_atomic = [row for row in rows if row["method"] == METHOD_ATOMIC]
    report = f"""# Day27 strict analysis report

## Analysis question

Does scalar per-resource safety imply all-or-nothing bundle feasibility and bounded progress, and what changes when the reservation authority applies one atomic vector transaction?

## Evidence inventory

- Unit of analysis: paired scenario seed.
- Grid: 4 concurrency levels × 2 resource dimensions × 3 loss levels × 300 seeds × 4 methods = {len(rows):,} method-runs.
- Focal comparison: concurrency 8, dimensions 2, loss 0.15, 300 paired seeds.
- Atomic-vector safety across its {len(all_atomic):,} runs: atomicity violations {sum(int(r['bundleAtomicityViolation']) for r in all_atomic)}, deadlocks {sum(int(r['deadlockDetected']) for r in all_atomic)}, scalar capacity violations {sum(int(r['scalarCapacityViolation']) for r in all_atomic)}.

## Focal descriptive results

| Method | Atomicity violation rate | Deadlock rate | Completed bundles mean ± SD | Partial-hold cost mean ± SD | Transmissions mean ± SD |
|---|---:|---:|---:|---:|---:|
"""
    for method in METHODS:
        row = lookup[method]
        report += f"| {method} | {float(row['rateBundleAtomicityViolation']):.3f} | {float(row['rateDeadlockDetected']):.3f} | {float(row['meanCompletedBundles']):.3f} ± {float(row['sdCompletedBundles']):.3f} | {float(row['meanPartialHoldUnitRounds']):.1f} ± {float(row['sdPartialHoldUnitRounds']):.1f} | {float(row['meanPhysicalTransmissions']):.2f} ± {float(row['sdPhysicalTransmissions']):.2f} |\n"
    report += """

## Decision

Promote atomic vector reservation as the single-authority multi-resource rule. Scalar capacity checks remain necessary but are not sufficient: eager scalar commits can leave partial durable intent state, while unordered tentative acquisition can form wait-for cycles. Canonical ordering removes circular wait in this model but still exposes partial tentative state and hold cost.

## Statistical boundary

Binary rates use Wilson 95% intervals. Focal paired binary differences use exact McNemar tests; count/cost differences use exact paired sign tests. Effect estimates are paired mean differences with 2,000-resample paired bootstrap 95% intervals; 12 focal contrasts use Holm correction. The simulator is synthetic and the distributed multi-owner case is not tested.
"""
    (ANALYSIS / "analysis-report.md").write_text(report, encoding="utf-8")

    appendix = "# Day27 statistical appendix\n\n| Comparison | Metric | n | Atomic mean | Baseline mean | Difference [95% CI] | Test | Holm p |\n|---|---|---:|---:|---:|---:|---|---:|\n"
    for row in contrasts:
        appendix += f"| {row['comparison']} | {row['metric']} | {row['nPairs']} | {float(row['atomicMean']):.4f} | {float(row['baselineMean']):.4f} | {float(row['pairedMeanDifference']):+.4f} [{float(row['effectCI95Low']):+.4f}, {float(row['effectCI95High']):+.4f}] | {row['test']} | {format_p(float(row['holmAdjustedP']))} |\n"
    appendix += "\nThe bootstrap interval describes paired mean effects. Exact sign/McNemar tests use non-tied seed pairs. Holm correction covers the 12 predeclared focal contrasts.\n"
    (ANALYSIS / "stats-appendix.md").write_text(appendix, encoding="utf-8")

    catalog = """# Day27 figure catalog

## figure-01-bundle-atomicity-vs-concurrency.svg

- Purpose: test whether scalar-safe methods can still leave partial durable bundles.
- Data: 2 dimensions, loss 0.15, 300 seeds per point; Wilson 95% intervals.
- Notice: eager per-resource commit is the only method allowed to retain a strict subset.
- Decision implication: per-resource commit cannot implement intent-level atomicity.

## figure-02-deadlock-vs-concurrency.svg

- Purpose: isolate circular wait from capacity oversell.
- Data: same slice and intervals as Figure 1.
- Notice: unordered hold-and-wait forms cycles; canonical order and atomic vector do not.
- Decision implication: canonical order is a useful fallback, but it is weaker than atomic bundle reservation.

## figure-03-completed-bundles-vs-concurrency.svg

- Purpose: show liveness/throughput after the safety metrics are checked.
- Data: mean completed bundles per scenario with normal-approximation 95% intervals.
- Notice: completion cannot be interpreted alone because eager partial commits are unsafe.
- Decision implication: compare throughput only among mechanisms that pass the safety gate.

## figure-04-partial-hold-cost-vs-concurrency.svg

- Purpose: quantify resource-unit×round cost caused by incomplete partial bundles.
- Data: scenario means with normal-approximation 95% intervals.
- Notice: atomic vector has no strict-subset tentative state; sequential holds do.
- Decision implication: all-or-none reservation removes both circular wait and partial-hold cost at the coordinator.
"""
    (ANALYSIS / "figure-catalog.md").write_text(catalog, encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    rows = run_grid()
    summary = summarize(rows)
    contrasts = paired_contrasts(rows)
    write_csv(DATA / "seed-level-results.csv", rows)
    write_csv(DATA / "condition-summary.csv", summary)
    write_csv(DATA / "paired-contrasts.csv", contrasts)
    (DATA / "forced-cycle-example.json").write_text(json.dumps(forced_example(), ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    plot_lines(FIGURES / "figure-01-bundle-atomicity-vs-concurrency.svg", summary, "rateBundleAtomicityViolation", "ci95LowBundleAtomicityViolation", "ci95HighBundleAtomicityViolation", "Bundle原子性违例率")
    plot_lines(FIGURES / "figure-02-deadlock-vs-concurrency.svg", summary, "rateDeadlockDetected", "ci95LowDeadlockDetected", "ci95HighDeadlockDetected", "检测到等待环的场景率")
    plot_lines(FIGURES / "figure-03-completed-bundles-vs-concurrency.svg", summary, "meanCompletedBundles", "lowCompletedBundles", "highCompletedBundles", "平均完整提交Bundle数")
    plot_lines(FIGURES / "figure-04-partial-hold-cost-vs-concurrency.svg", summary, "meanPartialHoldUnitRounds", "lowPartialHoldUnitRounds", "highPartialHoldUnitRounds", "部分预留占用（resource-unit·round）")
    write_analysis(summary, contrasts, rows)
    all_atomic = [row for row in rows if row["method"] == METHOD_ATOMIC]
    result = {
        "methodRuns": len(rows), "pairedSeedsPerCondition": N_SEEDS,
        "atomicRuns": len(all_atomic),
        "atomicityViolationCountAtomic": sum(int(r["bundleAtomicityViolation"]) for r in all_atomic),
        "deadlockCountAtomic": sum(int(r["deadlockDetected"]) for r in all_atomic),
        "scalarCapacityViolationCountAtomic": sum(int(r["scalarCapacityViolation"]) for r in all_atomic),
        "terminalAllOrNothingFailureCountAtomic": sum(1-int(r["terminalAllOrNothing"]) for r in all_atomic),
        "focal": {"concurrency": FOCAL[0], "dimensions": FOCAL[1], "lossProbability": FOCAL[2]},
        "claimBoundary": "Central logical reservation authority only; distributed multi-owner atomic commit is not established.",
    }
    (ANALYSIS / "study-summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    manifest_files = sorted(path for path in HERE.rglob("*") if path.is_file() and path.name != "study-manifest.json" and "__pycache__" not in path.parts)
    manifest = {"study": "RDINP Day27 multi-resource atomic bundle", "generatedOn": "2026-09-10",
                "files": [{"path": str(path.relative_to(HERE)).replace("\\", "/"), "sha256": sha256(path)} for path in manifest_files]}
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
