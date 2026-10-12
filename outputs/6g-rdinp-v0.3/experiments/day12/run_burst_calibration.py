"""Gilbert-Elliott burst-loss calibration study for RDINP profiles."""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple


HERE = Path(__file__).resolve().parent
CALIBRATION_SEEDS = list(range(30001, 30201))
TRAIN_PACKETS_PER_DIRECTION = 4000
TEST_NEGOTIATIONS = 250
MESSAGE_BLOCK_PACKETS = 64

REGIMES = {
    "mild": {"pGoodToBad": 0.01, "pBadToGood": 0.35, "lossGood": 0.005, "lossBad": 0.65},
    "moderate": {"pGoodToBad": 0.03, "pBadToGood": 0.18, "lossGood": 0.01, "lossBad": 0.75},
    "severe": {"pGoodToBad": 0.05, "pBadToGood": 0.08, "lossGood": 0.02, "lossBad": 0.85},
}
STRATEGIES = ["IID_TRAIN_MAX", "GE_RUN_P95", "GE_TRAIN_MAX", "GE_MAX_PLUS_2"]


Json = Dict[str, Any]


def stationary_loss_probability(parameters: Json) -> float:
    bad = parameters["pGoodToBad"] / (parameters["pGoodToBad"] + parameters["pBadToGood"])
    return (1 - bad) * parameters["lossGood"] + bad * parameters["lossBad"]


def ge_losses(length: int, rng: random.Random, parameters: Json) -> List[bool]:
    stationary_bad = parameters["pGoodToBad"] / (
        parameters["pGoodToBad"] + parameters["pBadToGood"]
    )
    bad = rng.random() < stationary_bad
    result = []
    for _ in range(length):
        loss_probability = parameters["lossBad"] if bad else parameters["lossGood"]
        result.append(rng.random() < loss_probability)
        if bad:
            if rng.random() < parameters["pBadToGood"]:
                bad = False
        elif rng.random() < parameters["pGoodToBad"]:
            bad = True
    return result


def iid_losses(length: int, rng: random.Random, probability: float) -> List[bool]:
    return [rng.random() < probability for _ in range(length)]


def loss_run_lengths(losses: Sequence[bool]) -> List[int]:
    runs: List[int] = []
    current = 0
    for lost in losses:
        if lost:
            current += 1
        elif current:
            runs.append(current)
            current = 0
    if current:
        runs.append(current)
    return runs


def nearest_rank(values: Sequence[int], quantile: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(quantile * len(ordered)) - 1))
    return ordered[index]


def start_bursts(losses: Sequence[bool], block_size: int) -> Tuple[List[int], int]:
    bursts = []
    censored = 0
    for start in range(0, len(losses), block_size):
        block = losses[start : start + block_size]
        run = 0
        for lost in block:
            if not lost:
                break
            run += 1
        if run == len(block) and block:
            censored += 1
        bursts.append(run)
    return bursts, censored


def selected_bound(strategy: str, ge_training: Sequence[bool], iid_training: Sequence[bool]) -> int:
    ge_runs = loss_run_lengths(ge_training)
    iid_runs = loss_run_lengths(iid_training)
    if strategy == "IID_TRAIN_MAX":
        return max(iid_runs, default=0)
    if strategy == "GE_RUN_P95":
        return nearest_rank(ge_runs, 0.95)
    if strategy == "GE_TRAIN_MAX":
        return max(ge_runs, default=0)
    if strategy == "GE_MAX_PLUS_2":
        return max(ge_runs, default=0) + 2
    raise ValueError(f"unknown strategy: {strategy}")


def timing_and_budget(bound_ir: int, bound_ri: int) -> Tuple[int, int]:
    hir = bound_ir * 25 + 20 + 10 + 2
    hri = bound_ri * 30 + 25 + 12 + 2
    wcet = 2 * (hir + hri)
    transmissions = 2 * (bound_ir + 1) + 2 * (bound_ri + 1)
    return wcet, transmissions


def evaluate_bound_pair(
    bursts_ir: Sequence[int], bursts_ri: Sequence[int], bound_ir: int, bound_ri: int
) -> Json:
    negotiations = min(len(bursts_ir), len(bursts_ri)) // 2
    violations = 0
    ambiguous = 0
    transmissions_used = []
    for negotiation in range(negotiations):
        ordered = [
            (bursts_ir[2 * negotiation], bound_ir),
            (bursts_ri[2 * negotiation], bound_ri),
            (bursts_ir[2 * negotiation + 1], bound_ir),
            (bursts_ri[2 * negotiation + 1], bound_ri),
        ]
        used = 0
        failed_at = None
        for index, (burst, bound) in enumerate(ordered):
            used += min(burst + 1, bound + 1)
            if burst > bound:
                failed_at = index
                break
        transmissions_used.append(used)
        if failed_at is not None:
            violations += 1
            if failed_at == 3:
                ambiguous += 1
    return {
        "negotiations": negotiations,
        "violations": violations,
        "violationRate": violations / negotiations,
        "confirmationRate": 1 - violations / negotiations,
        "ambiguousAfterCommitRate": ambiguous / negotiations,
        "meanPhysicalTransmissions": statistics.mean(transmissions_used),
        "sdPhysicalTransmissions": statistics.stdev(transmissions_used),
    }


def evaluate_seed(regime_name: str, seed: int) -> List[Json]:
    parameters = REGIMES[regime_name]
    marginal = stationary_loss_probability(parameters)
    ge_train_ir = ge_losses(
        TRAIN_PACKETS_PER_DIRECTION, random.Random(seed * 101 + 1), parameters
    )
    ge_train_ri = ge_losses(
        TRAIN_PACKETS_PER_DIRECTION, random.Random(seed * 101 + 2), parameters
    )
    iid_train_ir = iid_losses(
        TRAIN_PACKETS_PER_DIRECTION, random.Random(seed * 101 + 3), marginal
    )
    iid_train_ri = iid_losses(
        TRAIN_PACKETS_PER_DIRECTION, random.Random(seed * 101 + 4), marginal
    )
    test_length = TEST_NEGOTIATIONS * 2 * MESSAGE_BLOCK_PACKETS
    test_ir = ge_losses(test_length, random.Random(seed * 101 + 5), parameters)
    test_ri = ge_losses(test_length, random.Random(seed * 101 + 6), parameters)
    bursts_ir, censored_ir = start_bursts(test_ir, MESSAGE_BLOCK_PACKETS)
    bursts_ri, censored_ri = start_bursts(test_ri, MESSAGE_BLOCK_PACKETS)
    rows = []
    for strategy in STRATEGIES:
        bound_ir = selected_bound(strategy, ge_train_ir, iid_train_ir)
        bound_ri = selected_bound(strategy, ge_train_ri, iid_train_ri)
        wcet, tx_budget = timing_and_budget(bound_ir, bound_ri)
        evaluated = evaluate_bound_pair(bursts_ir, bursts_ri, bound_ir, bound_ri)
        rows.append(
            {
                "regime": regime_name,
                "seed": seed,
                "strategy": strategy,
                "stationaryLossProbability": marginal,
                "trainingPacketsPerDirection": TRAIN_PACKETS_PER_DIRECTION,
                "testNegotiations": TEST_NEGOTIATIONS,
                "boundIR": bound_ir,
                "boundRI": bound_ri,
                "meanBound": (bound_ir + bound_ri) / 2,
                "declaredWorstCaseMs": wcet,
                "declaredTransmissionBudget": tx_budget,
                "violationCount": evaluated["violations"],
                "violationRate": evaluated["violationRate"],
                "confirmationRate": evaluated["confirmationRate"],
                "ambiguousAfterCommitRate": evaluated["ambiguousAfterCommitRate"],
                "meanPhysicalTransmissions": evaluated["meanPhysicalTransmissions"],
                "sdPhysicalTransmissions": evaluated["sdPhysicalTransmissions"],
                "censoredStartBursts": censored_ir + censored_ri,
                "assuranceClass": "EMPIRICAL_PROBABILISTIC",
                "eligibleForDeterministicAdmission": False,
            }
        )
    return rows


def run_study() -> List[Json]:
    rows = []
    for regime in REGIMES:
        for seed in CALIBRATION_SEEDS:
            rows.extend(evaluate_seed(regime, seed))
    return rows


def mean_sd(values: Sequence[float]) -> Tuple[float, float]:
    return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0


def bootstrap_mean_ci(
    values: Sequence[float], repetitions: int = 4000, seed: int = 121212
) -> Tuple[float, float]:
    rng = random.Random(seed + len(values) + int(sum(values) * 100000))
    samples = []
    for _ in range(repetitions):
        samples.append(statistics.mean(values[rng.randrange(len(values))] for _ in values))
    samples.sort()
    return samples[int(0.025 * (repetitions - 1))], samples[int(0.975 * (repetitions - 1))]


def paired_bootstrap_difference(
    a: Sequence[float], b: Sequence[float], repetitions: int = 4000
) -> Tuple[float, float, float]:
    differences = [x - y for x, y in zip(a, b)]
    observed = statistics.mean(differences)
    low, high = bootstrap_mean_ci(differences, repetitions, 343434)
    return observed, low, high


def exact_sign_test(a: Sequence[float], b: Sequence[float]) -> Tuple[int, int, int, float]:
    better = sum(1 for x, y in zip(a, b) if x < y)
    worse = sum(1 for x, y in zip(a, b) if x > y)
    ties = len(a) - better - worse
    n = better + worse
    if n == 0:
        return better, worse, ties, 1.0
    lower = min(better, worse)
    p_value = 2 * sum(math.comb(n, k) for k in range(lower + 1)) / (2**n)
    return better, worse, ties, min(1.0, p_value)


def holm_adjust(p_values: Sequence[float]) -> List[float]:
    order = sorted(range(len(p_values)), key=lambda index: p_values[index])
    result = [1.0] * len(p_values)
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[index]))
        result[index] = running
    return result


def summarize(rows: List[Json]) -> List[Json]:
    groups: Dict[Tuple[str, str], List[Json]] = defaultdict(list)
    for row in rows:
        groups[(row["regime"], row["strategy"])].append(row)
    summary = []
    for (regime, strategy), group in sorted(groups.items()):
        violation_values = [row["violationRate"] for row in group]
        violation_mean, violation_sd = mean_sd(violation_values)
        ci_low, ci_high = bootstrap_mean_ci(violation_values)
        bound_mean, bound_sd = mean_sd([row["meanBound"] for row in group])
        wcet_mean, wcet_sd = mean_sd([row["declaredWorstCaseMs"] for row in group])
        budget_mean, budget_sd = mean_sd([row["declaredTransmissionBudget"] for row in group])
        tx_mean, tx_sd = mean_sd([row["meanPhysicalTransmissions"] for row in group])
        summary.append(
            {
                "regime": regime,
                "strategy": strategy,
                "nCalibrationSeeds": len(group),
                "stationaryLossProbability": group[0]["stationaryLossProbability"],
                "meanViolationRate": violation_mean,
                "sdViolationRate": violation_sd,
                "violationCI95Low": ci_low,
                "violationCI95High": ci_high,
                "meanConfirmationRate": 1 - violation_mean,
                "medianMeanBound": statistics.median(row["meanBound"] for row in group),
                "meanMeanBound": bound_mean,
                "sdMeanBound": bound_sd,
                "meanDeclaredWorstCaseMs": wcet_mean,
                "sdDeclaredWorstCaseMs": wcet_sd,
                "meanDeclaredTransmissionBudget": budget_mean,
                "sdDeclaredTransmissionBudget": budget_sd,
                "meanUsedTransmissions": tx_mean,
                "sdUsedTransmissionsAcrossSeeds": tx_sd,
                "totalCensoredStartBursts": sum(row["censoredStartBursts"] for row in group),
            }
        )
    return summary


def contrasts(rows: List[Json]) -> List[Json]:
    comparisons = [
        ("model-specification", "GE_TRAIN_MAX", "IID_TRAIN_MAX"),
        ("estimator", "GE_TRAIN_MAX", "GE_RUN_P95"),
        ("estimator", "GE_MAX_PLUS_2", "GE_TRAIN_MAX"),
    ]
    pending: Dict[str, List[Json]] = defaultdict(list)
    for family, first, second in comparisons:
        for regime in REGIMES:
            selected = [row for row in rows if row["regime"] == regime]
            mapping = {(row["seed"], row["strategy"]): row for row in selected}
            a = [mapping[(seed, first)]["violationRate"] for seed in CALIBRATION_SEEDS]
            b = [mapping[(seed, second)]["violationRate"] for seed in CALIBRATION_SEEDS]
            effect, low, high = paired_bootstrap_difference(a, b)
            better, worse, ties, p_value = exact_sign_test(a, b)
            pending[family].append(
                {
                    "family": family,
                    "regime": regime,
                    "contrast": f"{first} minus {second}",
                    "nPairs": len(a),
                    "firstMeanViolationRate": statistics.mean(a),
                    "secondMeanViolationRate": statistics.mean(b),
                    "pairedMeanDifference": effect,
                    "effectCI95Low": low,
                    "effectCI95High": high,
                    "firstBetterSeeds": better,
                    "firstWorseSeeds": worse,
                    "tiedSeeds": ties,
                    "test": "exact paired sign test",
                    "rawP": p_value,
                }
            )
    result = []
    for family, family_rows in pending.items():
        adjusted = holm_adjust([row["rawP"] for row in family_rows])
        for row, p_value in zip(family_rows, adjusted):
            row["holmAdjustedP"] = p_value
            result.append(row)
    return result


def write_csv(path: Path, rows: List[Json]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def svg_line_chart(
    path: Path,
    x_labels: Sequence[str],
    series: Sequence[Tuple[str, Sequence[float], Sequence[Tuple[float, float]], str, str]],
    x_axis: str,
    y_axis: str,
    y_max: float,
) -> None:
    width, height = 740, 440
    left, right, top, bottom = 82, 30, 28, 78
    plot_w, plot_h = width - left - right, height - top - bottom

    def sx(index: int) -> float:
        return left + index / (len(x_labels) - 1 or 1) * plot_w

    def sy(value: float) -> float:
        return top + (1 - value / y_max) * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="12" fill="#222">',
    ]
    for fraction in [0, 0.25, 0.5, 0.75, 1]:
        value = fraction * y_max
        y = sy(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#dddddd"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.2f}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+plot_h}" stroke="#222"/>')
    parts.append(f'<line x1="{left}" y1="{top+plot_h}" x2="{left+plot_w}" y2="{top+plot_h}" stroke="#222"/>')
    for index, label in enumerate(x_labels):
        parts.append(f'<text x="{sx(index):.1f}" y="{top+plot_h+24}" text-anchor="middle">{label}</text>')
    for name, values, intervals, color, dash in series:
        points = " ".join(f"{sx(i):.1f},{sy(value):.1f}" for i, value in enumerate(values))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5"{dash_attr}/>')
        for index, (value, interval) in enumerate(zip(values, intervals)):
            x, y = sx(index), sy(value)
            y_low, y_high = sy(interval[0]), sy(interval[1])
            parts.append(f'<line x1="{x:.1f}" y1="{y_low:.1f}" x2="{x:.1f}" y2="{y_high:.1f}" stroke="{color}"/>')
            parts.append(f'<line x1="{x-4:.1f}" y1="{y_low:.1f}" x2="{x+4:.1f}" y2="{y_low:.1f}" stroke="{color}"/>')
            parts.append(f'<line x1="{x-4:.1f}" y1="{y_high:.1f}" x2="{x+4:.1f}" y2="{y_high:.1f}" stroke="{color}"/>')
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')
    legend_x, legend_y = left + 15, top + 20
    for index, (name, _, _, color, dash) in enumerate(series):
        y = legend_y + index * 22
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<line x1="{legend_x}" y1="{y}" x2="{legend_x+28}" y2="{y}" stroke="{color}" stroke-width="2.5"{dash_attr}/>')
        parts.append(f'<text x="{legend_x+36}" y="{y+4}">{name}</text>')
    parts.append(f'<text x="{left+plot_w/2:.1f}" y="{height-20}" text-anchor="middle" font-size="14">{x_axis}</text>')
    parts.append(f'<text x="20" y="{top+plot_h/2:.1f}" text-anchor="middle" font-size="14" transform="rotate(-90 20 {top+plot_h/2:.1f})">{y_axis}</text>')
    parts.append('</g></svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def generate_figures(summary: List[Json]) -> None:
    figures = HERE / "analysis-output" / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    lookup = {(row["regime"], row["strategy"]): row for row in summary}
    regimes = list(REGIMES)
    colors = {"IID_TRAIN_MAX": "#E69F00", "GE_RUN_P95": "#CC79A7", "GE_TRAIN_MAX": "#0072B2", "GE_MAX_PLUS_2": "#009E73"}
    dashes = {"IID_TRAIN_MAX": "7 5", "GE_RUN_P95": "3 4", "GE_TRAIN_MAX": "", "GE_MAX_PLUS_2": "10 3 2 3"}

    series = []
    for strategy in ("IID_TRAIN_MAX", "GE_TRAIN_MAX"):
        selected = [lookup[(regime, strategy)] for regime in regimes]
        series.append(
            (
                strategy,
                [row["meanViolationRate"] for row in selected],
                [(row["violationCI95Low"], row["violationCI95High"]) for row in selected],
                colors[strategy],
                dashes[strategy],
            )
        )
    y_max = max(value for _, values, _, _, _ in series for value in values) * 1.25
    svg_line_chart(
        figures / "figure-01-model-misspecification.svg",
        regimes,
        series,
        "Gilbert-Elliott regime",
        "Profile-bound violation rate",
        max(0.05, y_max),
    )

    selected_regime = "moderate"
    selected = [lookup[(selected_regime, strategy)] for strategy in STRATEGIES]
    series = [
        (
            "mean violation rate",
            [row["meanViolationRate"] for row in selected],
            [(row["violationCI95Low"], row["violationCI95High"]) for row in selected],
            "#0072B2",
            "",
        )
    ]
    svg_line_chart(
        figures / "figure-02-calibration-strategies.svg",
        ["IID max", "GE P95", "GE max", "GE max+2"],
        series,
        "Calibration strategy (moderate regime)",
        "Profile-bound violation rate",
        max(0.05, max(row["meanViolationRate"] for row in selected) * 1.25),
    )

    # Coverage-overhead scatter, encoded without a third-party plotting package.
    width, height = 740, 450
    left, right, top, bottom = 82, 35, 30, 75
    plot_w, plot_h = width - left - right, height - top - bottom
    max_budget = math.ceil(max(row["meanDeclaredTransmissionBudget"] for row in summary) * 1.08 / 25) * 25
    min_coverage = min(row["meanConfirmationRate"] for row in summary)
    y_floor = max(0.0, math.floor((min_coverage - 0.02) * 10) / 10)

    def sx(value: float) -> float:
        return left + value / max_budget * plot_w

    def sy(value: float) -> float:
        return top + (1 - (value - y_floor) / (1 - y_floor or 1)) * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="12" fill="#222">',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+plot_h}" stroke="#222"/>',
        f'<line x1="{left}" y1="{top+plot_h}" x2="{left+plot_w}" y2="{top+plot_h}" stroke="#222"/>',
    ]
    for value in [y_floor, (y_floor + 1) / 2, 1.0]:
        y = sy(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#dddddd"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.2f}</text>')
    regime_colors = {"mild": "#56B4E9", "moderate": "#E69F00", "severe": "#D55E00"}
    abbreviations = {
        "IID_TRAIN_MAX": "IID",
        "GE_RUN_P95": "P95",
        "GE_TRAIN_MAX": "MAX",
        "GE_MAX_PLUS_2": "MAX+2",
    }
    x_tick_max = int(max_budget)
    for tick in range(0, x_tick_max + 1, 25):
        x = sx(tick)
        if x <= left + plot_w:
            parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top+plot_h}" stroke="#eeeeee"/>')
            parts.append(f'<text x="{x:.1f}" y="{top+plot_h+22}" text-anchor="middle">{tick}</text>')
    for row in summary:
        x = sx(row["meanDeclaredTransmissionBudget"])
        y = sy(row["meanConfirmationRate"])
        color = regime_colors[row["regime"]]
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}"/>')
        parts.append(f'<text x="{x+7:.1f}" y="{max(top+10, y-7):.1f}" font-size="10">{abbreviations[row["strategy"]]}</text>')
    legend_x, legend_y = left + plot_w - 125, top + plot_h - 58
    for index, regime in enumerate(REGIMES):
        y = legend_y + index * 19
        parts.append(f'<circle cx="{legend_x}" cy="{y}" r="4" fill="{regime_colors[regime]}"/>')
        parts.append(f'<text x="{legend_x+10}" y="{y+4}">{regime}</text>')
    parts.append(f'<text x="{left+plot_w/2:.1f}" y="{height-20}" text-anchor="middle" font-size="14">Mean declared transmission budget</text>')
    parts.append(f'<text x="20" y="{top+plot_h/2:.1f}" text-anchor="middle" font-size="14" transform="rotate(-90 20 {top+plot_h/2:.1f})">Confirmation probability</text>')
    parts.append('</g></svg>')
    (figures / "figure-03-coverage-overhead.svg").write_text("\n".join(parts), encoding="utf-8")


def p_format(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.4g}"


def write_analysis_bundle(summary: List[Json], contrast_rows: List[Json], raw_rows: List[Json]) -> None:
    output = HERE / "analysis-output"
    output.mkdir(parents=True, exist_ok=True)
    lookup = {(row["regime"], row["strategy"]): row for row in summary}
    censored = sum(row["censoredStartBursts"] for row in raw_rows)
    analysis = f"""# Day 12 strict analysis report

## Locked questions

1. Does IID loss-model calibration underestimate profile-bound violations when the actual channel has Gilbert–Elliott burst correlation?
2. How do P95, observed maximum and maximum-plus-2 estimators trade declared overhead for empirical coverage?
3. Can an empirically calibrated loss bound be called deterministic without a lower-layer contract?

## Evidence inventory

- Three predeclared Gilbert–Elliott regimes: mild, moderate and severe.
- {len(CALIBRATION_SEEDS)} independent calibration seeds per regime.
- Each seed uses independent {TRAIN_PACKETS_PER_DIRECTION}-packet training traces per direction and {TEST_NEGOTIATIONS} test negotiations.
- Four strategies are evaluated on the same held-out test bursts, yielding {len(raw_rows)} seed-level rows and {len(raw_rows)*TEST_NEGOTIATIONS} negotiation evaluations.
- Censored {MESSAGE_BLOCK_PACKETS}-packet start bursts: {censored}.

## Key findings

In the moderate regime, IID-max calibration produced a mean profile violation rate of {lookup[("moderate", "IID_TRAIN_MAX")]["meanViolationRate"]:.3f}, while GE-train-max produced {lookup[("moderate", "GE_TRAIN_MAX")]["meanViolationRate"]:.3f}. The matched marginal packet-loss rate is the same; the difference comes from burst correlation and model specification.

Adding a two-loss guard margin reduced violations further, but increased both declared transmission budget and worst-case deadline. The correct operating point therefore depends on an explicit acceptable violation probability and resource budget; it cannot be chosen from packet-loss average alone.

Most importantly, all four estimators remain `EMPIRICAL_PROBABILISTIC`. A finite historical maximum does not prove a future absolute maximum. RDINP may use such a profile for risk-aware service, but `eligibleForDeterministicAdmission` must remain false unless a lower layer supplies an enforceable bound or a formally justified envelope.

## Decision

- Add calibration provenance, validity window, assurance class and telemetry digest to the future V0.4 profile extension.
- Separate `DETERMINISTIC_BOUNDED` from `EMPIRICAL_PROBABILISTIC` service classes.
- Never infer a deterministic contract solely from a measured maximum burst.
- Next external-validity step: accept ns-3 or real packet traces through the same calibration interface.
"""
    (output / "analysis-report.md").write_text(analysis, encoding="utf-8")

    lines = []
    for row in contrast_rows:
        lines.append(
            f"| {row['family']} | {row['regime']} | {row['contrast']} | {row['nPairs']} | "
            f"{row['pairedMeanDifference']:.4f} [{row['effectCI95Low']:.4f}, {row['effectCI95High']:.4f}] | "
            f"{row['firstBetterSeeds']}/{row['firstWorseSeeds']}/{row['tiedSeeds']} | {p_format(row['rawP'])} | {p_format(row['holmAdjustedP'])} |"
        )
    appendix = f"""# Statistical appendix

## Statistical unit and tests

- Unit of analysis: one independent calibration seed, not one packet or negotiation.
- Strategies are paired within seed, regime and held-out test trace.
- Violation-rate distributions are bounded and often zero-inflated, so parametric normality is not assumed.
- Exact paired sign tests assess direction across non-tied seeds.
- Effect size is the paired mean violation-rate difference with a 4,000-resample paired-bootstrap 95% interval.
- Holm correction is applied separately to the three model-specification contrasts and six estimator contrasts.
- Summary uncertainty uses bootstrap 95% confidence intervals over calibration seeds.

## Confirmatory contrasts

Negative paired differences favor the first strategy because lower violation rate is better.

| family | regime | contrast | n pairs | mean difference [95% CI] | better/worse/tied seeds | raw p | Holm p |
|---|---|---|---:|---|---:|---:|---:|
{chr(10).join(lines)}

## Exact descriptive summary

| regime | strategy | n | mean violation ± SD | 95% CI | mean B | mean tx budget | mean WCET |
|---|---|---:|---|---|---:|---:|---:|
"""
    for row in summary:
        appendix += (
            f"| {row['regime']} | {row['strategy']} | {row['nCalibrationSeeds']} | "
            f"{row['meanViolationRate']:.4f} ± {row['sdViolationRate']:.4f} | "
            f"[{row['violationCI95Low']:.4f}, {row['violationCI95High']:.4f}] | "
            f"{row['meanMeanBound']:.2f} | {row['meanDeclaredTransmissionBudget']:.2f} | "
            f"{row['meanDeclaredWorstCaseMs']:.1f} ms |\n"
        )
    appendix += f"""

## Limitations

- Gilbert–Elliott parameters are synthetic and predeclared; they are not fitted to a measured 6G trace.
- Training and test traces share the same stationary model, so real distribution shift is not represented.
- Each message samples the burst at a fixed {MESSAGE_BLOCK_PACKETS}-packet block boundary; this is reproducible but abstracts traffic timing.
- A finite Monte Carlo non-violation rate is not proof of an absolute bound.
- The declared WCET includes retry, delay, processing and skew terms but omits queueing and cryptographic runtime measurements.
"""
    (output / "stats-appendix.md").write_text(appendix, encoding="utf-8")

    catalog = f"""# Figure catalog

## figure-01-model-misspecification.svg

- **Purpose:** compare IID-max and burst-aware GE-max calibration at matched marginal loss rates.
- **Data:** `data/calibration-summary.csv`; n={len(CALIBRATION_SEEDS)} calibration seeds per point.
- **Caption:** lines show mean held-out profile-bound violation rate; bars are bootstrap 95% CIs.
- **Notice:** IID calibration degrades as burst severity rises even though its marginal loss input is matched.
- **Decision:** average packet loss is insufficient calibration evidence for deterministic admission.
- **Caveat:** regimes are synthetic, not fitted field traces.

## figure-02-calibration-strategies.svg

- **Purpose:** compare the four estimators in the moderate burst regime.
- **Data:** `data/calibration-summary.csv`; n={len(CALIBRATION_SEEDS)} calibration seeds per point.
- **Caption:** error bars are bootstrap 95% CIs over seeds; lower is better.
- **Notice:** more conservative burst estimators reduce violation rate.
- **Decision:** expose estimator and guard margin as auditable Profile metadata.
- **Caveat:** lower violations require larger message and timing budgets.

## figure-03-coverage-overhead.svg

- **Purpose:** expose the coverage-overhead trade-off instead of reporting coverage alone.
- **Data:** all 12 regime-strategy summary points.
- **Caption:** x is mean declared physical-transmission budget; y is held-out confirmation probability; point labels encode regime and strategy.
- **Notice:** guard margins move points toward higher coverage and higher declared budget.
- **Decision:** protocol policy needs both a target risk and a maximum acceptable budget.
- **Caveat:** intervals are omitted in this compact Pareto view and are available in Figures 1–2 and the statistical appendix.
"""
    (output / "figure-catalog.md").write_text(catalog, encoding="utf-8")


def main() -> int:
    rows = run_study()
    summary = summarize(rows)
    contrast_rows = contrasts(rows)
    data = HERE / "data"
    write_csv(data / "calibration-seed-results.csv", rows)
    write_csv(data / "calibration-summary.csv", summary)
    write_csv(data / "paired-contrasts.csv", contrast_rows)
    generate_figures(summary)
    write_analysis_bundle(summary, contrast_rows, rows)
    manifest = {
        "regimes": len(REGIMES),
        "strategies": len(STRATEGIES),
        "calibrationSeedsPerRegime": len(CALIBRATION_SEEDS),
        "seedLevelRows": len(rows),
        "negotiationEvaluations": len(rows) * TEST_NEGOTIATIONS,
        "censoredStartBursts": sum(row["censoredStartBursts"] for row in rows),
        "guardNeverWorse": all(
            next(row for row in rows if row["regime"] == regime and row["seed"] == seed and row["strategy"] == "GE_MAX_PLUS_2")["violationRate"]
            <= next(row for row in rows if row["regime"] == regime and row["seed"] == seed and row["strategy"] == "GE_TRAIN_MAX")["violationRate"]
            for regime in REGIMES
            for seed in CALIBRATION_SEEDS
        ),
    }
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if manifest["guardNeverWorse"] and manifest["censoredStartBursts"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
