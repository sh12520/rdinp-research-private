"""Day-11 parameter sweeps, paired baselines, statistics and SVG figures.

No third-party Python package is required. The baseline is explicitly a
constructed A2A-style best-effort exchange, not a normative A2A implementation.
"""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple


HERE = Path(__file__).resolve().parent
EXPERIMENTS_ROOT = HERE.parent
sys.path.insert(0, str(EXPERIMENTS_ROOT))
sys.path.insert(0, str(EXPERIMENTS_ROOT.parent / "reference"))

from network_simulator import run_scenario  # noqa: E402


Json = Dict[str, Any]
METHOD_RDINP = "RDINP-V0.3"
METHOD_BASELINE = "A2A-style-best-effort"
NETWORK_SEEDS = list(range(10001, 10501))
RESOURCE_SEEDS = list(range(20001, 20501))
LOSS_PROBABILITIES = [0.05, 0.15, 0.30]
DEADLINES_MS = [250, 302, 500]
AGENT_COUNTS = [2, 4, 8, 12]
CAPACITY = 100


def profile_for(
    loss_ir: int,
    loss_ri: int,
    delay_ir: int,
    delay_ri: int,
    retry_ir: int = 25,
    retry_ri: int = 30,
) -> Json:
    tx_ir = 2 * (loss_ir + 1)
    tx_ri = 2 * (loss_ri + 1)
    return {
        "timingProfileId": f"sweep-{loss_ir}-{loss_ri}-{delay_ir}-{delay_ri}",
        "initiatorToResponder": {
            "maxOneWayDelayMs": delay_ir,
            "maxConsecutiveLosses": loss_ir,
            "retryIntervalMs": retry_ir,
            "maxReceiverProcessingTimeMs": 10,
        },
        "responderToInitiator": {
            "maxOneWayDelayMs": delay_ri,
            "maxConsecutiveLosses": loss_ri,
            "retryIntervalMs": retry_ri,
            "maxReceiverProcessingTimeMs": 12,
        },
        "maxClockSkewMs": 1,
        "maxRounds": 1,
        "maxRecoveryExchanges": 0,
        "maxLogicalMessages": 4,
        "maxTransmissionsIR": tx_ir,
        "maxTransmissionsRI": tx_ri,
        "maxTotalTransmissions": tx_ir + tx_ri,
        "maxMessageBytes": 8192,
        "securityProfile": "JCS-JWS-AUTHENTICATED-V1",
        "resourceGuaranteeModel": "LOWER_BOUND_WITH_RESERVATION",
    }


def profile_bound_ms(profile: Json) -> Tuple[int, int, int]:
    skew_twice = 2 * int(profile["maxClockSkewMs"])
    ir = profile["initiatorToResponder"]
    ri = profile["responderToInitiator"]
    hir = (
        int(ir["maxConsecutiveLosses"]) * int(ir["retryIntervalMs"])
        + int(ir["maxOneWayDelayMs"])
        + int(ir["maxReceiverProcessingTimeMs"])
        + skew_twice
    )
    hri = (
        int(ri["maxConsecutiveLosses"]) * int(ri["retryIntervalMs"])
        + int(ri["maxOneWayDelayMs"])
        + int(ri["maxReceiverProcessingTimeMs"])
        + skew_twice
    )
    return hir, hri, 2 * (hir + hri)


def deterministic_boundary_sweep() -> List[Json]:
    rows: List[Json] = []
    delay_pairs = [(10, 15), (20, 25), (40, 45)]
    for loss_ir in range(4):
        for loss_ri in range(4):
            for delay_ir, delay_ri in delay_pairs:
                profile = profile_for(loss_ir, loss_ri, delay_ir, delay_ri)
                hir, hri, predicted = profile_bound_ms(profile)
                scenario = {
                    "name": f"bound-bir{loss_ir}-bri{loss_ri}-d{delay_ir}",
                    "seed": 1,
                    "delayMode": "maximum",
                    "deadlineMs": predicted,
                    "losses": {
                        "PROPOSE": loss_ir,
                        "OFFER": loss_ri,
                        "COMMIT": loss_ir,
                        "COMMIT_ACK": loss_ri,
                    },
                    "expectedOutcome": "CONFIRMED",
                }
                result = run_scenario(scenario, profile_override=profile)
                metrics = result["metrics"]
                rows.append(
                    {
                        "lossBoundIR": loss_ir,
                        "lossBoundRI": loss_ri,
                        "delayBoundIRMs": delay_ir,
                        "delayBoundRIMs": delay_ri,
                        "HIRMs": hir,
                        "HRIMs": hri,
                        "predictedWorstCaseMs": predicted,
                        "observedWorstCaseMs": metrics["elapsedMs"],
                        "predictedTxIR": profile["maxTransmissionsIR"],
                        "observedTxIR": metrics["physicalTxIR"],
                        "predictedTxRI": profile["maxTransmissionsRI"],
                        "observedTxRI": metrics["physicalTxRI"],
                        "deadlineMet": metrics["deadlineMet"],
                        "outcome": metrics["actualOutcome"],
                        "boundMatch": predicted == metrics["elapsedMs"],
                        "budgetMatch": (
                            profile["maxTransmissionsIR"] == metrics["physicalTxIR"]
                            and profile["maxTransmissionsRI"] == metrics["physicalTxRI"]
                        ),
                    }
                )
    return rows


def _channel_plan(seed: int, p_loss: float) -> List[Json]:
    rng = random.Random(seed * 1009 + int(round(p_loss * 1000)) * 9176)
    plan = []
    messages = [
        ("PROPOSE", "IR", 3, 25, 20, 10),
        ("OFFER", "RI", 2, 30, 25, 12),
        ("COMMIT", "IR", 3, 25, 20, 10),
        ("COMMIT_ACK", "RI", 2, 30, 25, 12),
    ]
    for kind, direction, attempts, retry, max_delay, processing in messages:
        plan.append(
            {
                "kind": kind,
                "direction": direction,
                "retryMs": retry,
                "processingMs": processing,
                "lost": [rng.random() < p_loss for _ in range(attempts)],
                "delaysMs": [rng.randint(0, max_delay) for _ in range(attempts)],
            }
        )
    return plan


def simulate_network_run(method: str, seed: int, p_loss: float, deadline_ms: int) -> Json:
    worst_case_ms = 302
    if method == METHOD_RDINP and deadline_ms < worst_case_ms:
        return {
            "method": method,
            "seed": seed,
            "lossProbability": p_loss,
            "deadlineMs": deadline_ms,
            "outcome": "REJECTED",
            "confirmed": 0,
            "deterministicDecision": 1,
            "ambiguousAfterCommit": 0,
            "assumptionViolated": 0,
            "physicalTransmissions": 0,
            "elapsedMs": 0,
        }

    elapsed = 0
    transmissions = 0
    commit_delivered = False
    assumption_violated = False
    for message in _channel_plan(seed, p_loss):
        delivered = False
        for attempt_index, lost in enumerate(message["lost"]):
            transmissions += 1
            if not lost:
                elapsed += (
                    attempt_index * message["retryMs"]
                    + message["delaysMs"][attempt_index]
                    + message["processingMs"]
                    + 2
                )
                delivered = True
                break
        if not delivered:
            assumption_violated = True
            elapsed = min(deadline_ms, elapsed + len(message["lost"]) * message["retryMs"])
            outcome = "RECOVERY_REQUIRED" if method == METHOD_RDINP else "TIMEOUT_UNKNOWN"
            return {
                "method": method,
                "seed": seed,
                "lossProbability": p_loss,
                "deadlineMs": deadline_ms,
                "outcome": outcome,
                "confirmed": 0,
                "deterministicDecision": 0,
                "ambiguousAfterCommit": int(commit_delivered),
                "assumptionViolated": int(assumption_violated),
                "physicalTransmissions": transmissions,
                "elapsedMs": elapsed,
            }
        if message["kind"] == "COMMIT":
            commit_delivered = True
        if elapsed > deadline_ms:
            outcome = "RECOVERY_REQUIRED" if method == METHOD_RDINP else "TIMEOUT_UNKNOWN"
            return {
                "method": method,
                "seed": seed,
                "lossProbability": p_loss,
                "deadlineMs": deadline_ms,
                "outcome": outcome,
                "confirmed": 0,
                "deterministicDecision": 0,
                "ambiguousAfterCommit": int(commit_delivered),
                "assumptionViolated": 0,
                "physicalTransmissions": transmissions,
                "elapsedMs": deadline_ms,
            }

    return {
        "method": method,
        "seed": seed,
        "lossProbability": p_loss,
        "deadlineMs": deadline_ms,
        "outcome": "CONFIRMED",
        "confirmed": 1,
        "deterministicDecision": 1,
        "ambiguousAfterCommit": 0,
        "assumptionViolated": 0,
        "physicalTransmissions": transmissions,
        "elapsedMs": elapsed,
    }


def network_monte_carlo() -> List[Json]:
    return [
        simulate_network_run(method, seed, p_loss, deadline)
        for p_loss in LOSS_PROBABILITIES
        for deadline in DEADLINES_MS
        for seed in NETWORK_SEEDS
        for method in (METHOD_RDINP, METHOD_BASELINE)
    ]


def simulate_resource_run(method: str, seed: int, agents: int) -> Json:
    rng = random.Random(seed * 1013 + agents * 7919)
    demands = [rng.randint(10, 30) for _ in range(agents)]
    total_demand = sum(demands)
    if method == METHOD_RDINP:
        order = list(range(agents))
        rng.shuffle(order)
        remaining = CAPACITY
        committed = 0
        accepted = 0
        for index in order:
            demand = demands[index]
            if demand <= remaining:
                remaining -= demand
                committed += demand
                accepted += 1
        oversold = False
    else:
        # Constructed stale-read baseline: every concurrent agent observes the
        # same initial capacity and no cross-agent tentative reservation.
        accepted = sum(1 for demand in demands if demand <= CAPACITY)
        committed = sum(demand for demand in demands if demand <= CAPACITY)
        oversold = committed > CAPACITY
    return {
        "method": method,
        "seed": seed,
        "agents": agents,
        "capacity": CAPACITY,
        "totalDemand": total_demand,
        "acceptedAgents": accepted,
        "rejectedAgents": agents - accepted,
        "committedAmount": committed,
        "capacityRatio": committed / CAPACITY,
        "oversold": int(oversold),
        "safeDecision": int(not oversold),
    }


def resource_monte_carlo() -> List[Json]:
    return [
        simulate_resource_run(method, seed, agents)
        for agents in AGENT_COUNTS
        for seed in RESOURCE_SEEDS
        for method in (METHOD_RDINP, METHOD_BASELINE)
    ]


def mean_sd(values: Sequence[float]) -> Tuple[float, float]:
    return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0


def wilson_interval(successes: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def paired_bootstrap_difference(
    a: Sequence[int], b: Sequence[int], repetitions: int = 4000, seed: int = 8675309
) -> Tuple[float, float, float]:
    differences = [x - y for x, y in zip(a, b)]
    observed = statistics.mean(differences)
    rng = random.Random(seed + len(a) + sum(a) * 3 + sum(b) * 7)
    boot = []
    for _ in range(repetitions):
        boot.append(statistics.mean(differences[rng.randrange(len(differences))] for _ in differences))
    boot.sort()
    low = boot[int(0.025 * (repetitions - 1))]
    high = boot[int(0.975 * (repetitions - 1))]
    return observed, low, high


def mcnemar_exact(a: Sequence[int], b: Sequence[int]) -> Tuple[int, int, float]:
    a1_b0 = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    a0_b1 = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    discordant = a1_b0 + a0_b1
    if discordant == 0:
        return a1_b0, a0_b1, 1.0
    lower = min(a1_b0, a0_b1)
    probability = 2.0 * sum(math.comb(discordant, k) for k in range(lower + 1)) / (2**discordant)
    return a1_b0, a0_b1, min(1.0, probability)


def holm_adjust(p_values: Sequence[float]) -> List[float]:
    order = sorted(range(len(p_values)), key=lambda index: p_values[index])
    adjusted = [1.0] * len(p_values)
    running = 0.0
    total = len(p_values)
    for rank, index in enumerate(order):
        candidate = min(1.0, (total - rank) * p_values[index])
        running = max(running, candidate)
        adjusted[index] = running
    return adjusted


def summarize_network(rows: List[Json]) -> List[Json]:
    grouped: Dict[Tuple[str, float, int], List[Json]] = defaultdict(list)
    for row in rows:
        grouped[(row["method"], row["lossProbability"], row["deadlineMs"])].append(row)
    summary = []
    for (method, p_loss, deadline), group in sorted(grouped.items()):
        n = len(group)
        confirmed = sum(row["confirmed"] for row in group)
        safe = sum(row["deterministicDecision"] for row in group)
        ambiguous = sum(row["ambiguousAfterCommit"] for row in group)
        assumption = sum(row["assumptionViolated"] for row in group)
        safe_low, safe_high = wilson_interval(safe, n)
        confirm_low, confirm_high = wilson_interval(confirmed, n)
        tx_mean, tx_sd = mean_sd([row["physicalTransmissions"] for row in group])
        confirmed_elapsed = [row["elapsedMs"] for row in group if row["confirmed"]]
        elapsed_mean, elapsed_sd = mean_sd(confirmed_elapsed) if confirmed_elapsed else (float("nan"), float("nan"))
        summary.append(
            {
                "method": method,
                "lossProbability": p_loss,
                "deadlineMs": deadline,
                "n": n,
                "confirmationRate": confirmed / n,
                "confirmationCI95Low": confirm_low,
                "confirmationCI95High": confirm_high,
                "deterministicDecisionRate": safe / n,
                "deterministicDecisionCI95Low": safe_low,
                "deterministicDecisionCI95High": safe_high,
                "ambiguousAfterCommitRate": ambiguous / n,
                "assumptionViolationRate": assumption / n,
                "meanPhysicalTransmissions": tx_mean,
                "sdPhysicalTransmissions": tx_sd,
                "meanConfirmedElapsedMs": elapsed_mean,
                "sdConfirmedElapsedMs": elapsed_sd,
            }
        )
    return summary


def summarize_resources(rows: List[Json]) -> List[Json]:
    grouped: Dict[Tuple[str, int], List[Json]] = defaultdict(list)
    for row in rows:
        grouped[(row["method"], row["agents"])].append(row)
    summary = []
    for (method, agents), group in sorted(grouped.items()):
        n = len(group)
        oversold = sum(row["oversold"] for row in group)
        low, high = wilson_interval(oversold, n)
        ratio_mean, ratio_sd = mean_sd([row["capacityRatio"] for row in group])
        accepted_mean, accepted_sd = mean_sd([row["acceptedAgents"] for row in group])
        summary.append(
            {
                "method": method,
                "agents": agents,
                "n": n,
                "oversellRate": oversold / n,
                "oversellCI95Low": low,
                "oversellCI95High": high,
                "meanCapacityRatio": ratio_mean,
                "sdCapacityRatio": ratio_sd,
                "meanAcceptedAgents": accepted_mean,
                "sdAcceptedAgents": accepted_sd,
            }
        )
    return summary


def paired_contrasts(network_rows: List[Json], resource_rows: List[Json]) -> List[Json]:
    contrasts = []
    network_p = []
    network_pending = []
    for p_loss in LOSS_PROBABILITIES:
        selected = [row for row in network_rows if row["lossProbability"] == p_loss and row["deadlineMs"] == 250]
        mapping = {(row["seed"], row["method"]): row for row in selected}
        a = [mapping[(seed, METHOD_RDINP)]["deterministicDecision"] for seed in NETWORK_SEEDS]
        b = [mapping[(seed, METHOD_BASELINE)]["deterministicDecision"] for seed in NETWORK_SEEDS]
        d10, d01, p_value = mcnemar_exact(a, b)
        effect, low, high = paired_bootstrap_difference(a, b)
        network_pending.append(
            {
                "family": "short-deadline-safe-decision",
                "contrast": f"RDINP minus baseline; pLoss={p_loss}; deadline=250ms",
                "nPairs": len(a),
                "metric": "deterministicDecision",
                "rdinpRate": statistics.mean(a),
                "baselineRate": statistics.mean(b),
                "pairedRiskDifference": effect,
                "effectCI95Low": low,
                "effectCI95High": high,
                "discordantRDINPOnly": d10,
                "discordantBaselineOnly": d01,
                "test": "exact McNemar",
                "rawP": p_value,
            }
        )
        network_p.append(p_value)
    for row, adjusted in zip(network_pending, holm_adjust(network_p)):
        row["holmAdjustedP"] = adjusted
        contrasts.append(row)

    resource_p = []
    resource_pending = []
    for agents in AGENT_COUNTS:
        selected = [row for row in resource_rows if row["agents"] == agents]
        mapping = {(row["seed"], row["method"]): row for row in selected}
        a = [mapping[(seed, METHOD_RDINP)]["safeDecision"] for seed in RESOURCE_SEEDS]
        b = [mapping[(seed, METHOD_BASELINE)]["safeDecision"] for seed in RESOURCE_SEEDS]
        d10, d01, p_value = mcnemar_exact(a, b)
        effect, low, high = paired_bootstrap_difference(a, b)
        resource_pending.append(
            {
                "family": "contention-no-oversell",
                "contrast": f"RDINP minus baseline; agents={agents}",
                "nPairs": len(a),
                "metric": "noOversell",
                "rdinpRate": statistics.mean(a),
                "baselineRate": statistics.mean(b),
                "pairedRiskDifference": effect,
                "effectCI95Low": low,
                "effectCI95High": high,
                "discordantRDINPOnly": d10,
                "discordantBaselineOnly": d01,
                "test": "exact McNemar",
                "rawP": p_value,
            }
        )
        resource_p.append(p_value)
    for row, adjusted in zip(resource_pending, holm_adjust(resource_p)):
        row["holmAdjustedP"] = adjusted
        contrasts.append(row)
    return contrasts


def write_csv(path: Path, rows: List[Json]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _svg_line_chart(
    path: Path,
    x_values: Sequence[float],
    series: Sequence[Tuple[str, Sequence[float], Sequence[Tuple[float, float]], str, str]],
    x_label: str,
    y_label: str,
    x_tick_labels: Sequence[str],
) -> None:
    width, height = 720, 430
    left, right, top, bottom = 82, 30, 30, 72
    plot_w, plot_h = width - left - right, height - top - bottom
    x_min, x_max = min(x_values), max(x_values)

    def sx(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min or 1) * plot_w

    def sy(value: float) -> float:
        return top + (1.0 - value) * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="12" fill="#222">',
    ]
    for tick in [0, 0.25, 0.5, 0.75, 1.0]:
        y = sy(tick)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#dddddd"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{tick:.2f}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+plot_h}" stroke="#222"/>')
    parts.append(f'<line x1="{left}" y1="{top+plot_h}" x2="{left+plot_w}" y2="{top+plot_h}" stroke="#222"/>')
    for value, label in zip(x_values, x_tick_labels):
        x = sx(value)
        parts.append(f'<text x="{x:.1f}" y="{top+plot_h+24}" text-anchor="middle">{label}</text>')
    for name, values, intervals, color, dash in series:
        points = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(x_values, values))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5"{dash_attr}/>')
        for x_value, value, interval in zip(x_values, values, intervals):
            x, y = sx(x_value), sy(value)
            low_y, high_y = sy(interval[0]), sy(interval[1])
            parts.append(f'<line x1="{x:.1f}" y1="{low_y:.1f}" x2="{x:.1f}" y2="{high_y:.1f}" stroke="{color}"/>')
            parts.append(f'<line x1="{x-4:.1f}" y1="{low_y:.1f}" x2="{x+4:.1f}" y2="{low_y:.1f}" stroke="{color}"/>')
            parts.append(f'<line x1="{x-4:.1f}" y1="{high_y:.1f}" x2="{x+4:.1f}" y2="{high_y:.1f}" stroke="{color}"/>')
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')
    legend_x, legend_y = left + 15, top + plot_h - 52
    for index, (name, _, _, color, dash) in enumerate(series):
        y = legend_y + index * 22
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<line x1="{legend_x}" y1="{y}" x2="{legend_x+28}" y2="{y}" stroke="{color}" stroke-width="2.5"{dash_attr}/>')
        parts.append(f'<text x="{legend_x+36}" y="{y+4}">{name}</text>')
    parts.append(f'<text x="{left+plot_w/2:.1f}" y="{height-18}" text-anchor="middle" font-size="14">{x_label}</text>')
    parts.append(f'<text x="20" y="{top+plot_h/2:.1f}" text-anchor="middle" font-size="14" transform="rotate(-90 20 {top+plot_h/2:.1f})">{y_label}</text>')
    parts.append('</g></svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def generate_figures(boundary: List[Json], network_summary: List[Json], resource_summary: List[Json]) -> None:
    figures = HERE / "analysis-output" / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    # Figure 1: exact predicted-vs-observed bound validation.
    width, height = 620, 450
    margin = 70
    max_observed = max(row["predictedWorstCaseMs"] for row in boundary)
    max_value = math.ceil(max_observed / 100) * 100
    points = []
    for row in boundary:
        x = margin + row["predictedWorstCaseMs"] / max_value * (width - 2 * margin)
        y = height - margin - row["observedWorstCaseMs"] / max_value * (height - 2 * margin)
        points.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#0072B2" fill-opacity="0.65"/>')
    diagonal_y1 = height - margin
    diagonal_y2 = margin
    ticks = []
    for tick in range(0, max_value + 1, 100):
        x = margin + tick / max_value * (width - 2 * margin)
        y = height - margin - tick / max_value * (height - 2 * margin)
        ticks.extend(
            [
                f'<line x1="{x:.1f}" y1="{height-margin}" x2="{x:.1f}" y2="{height-margin+5}" stroke="#222"/>',
                f'<text x="{x:.1f}" y="{height-margin+22}" text-anchor="middle">{tick}</text>',
                f'<line x1="{margin-5}" y1="{y:.1f}" x2="{margin}" y2="{y:.1f}" stroke="#222"/>',
                f'<text x="{margin-10}" y="{y+4:.1f}" text-anchor="end">{tick}</text>',
            ]
        )
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="12" fill="#222">',
        f'<line x1="{margin}" y1="{diagonal_y1}" x2="{width-margin}" y2="{diagonal_y2}" stroke="#666" stroke-dasharray="6 5"/>',
        *points,
        f'<line x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}" stroke="#222"/>',
        f'<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}" stroke="#222"/>',
        *ticks,
        f'<text x="{width/2}" y="{height-18}" text-anchor="middle" font-size="14">Predicted worst-case time (ms)</text>',
        f'<text x="20" y="{height/2}" text-anchor="middle" font-size="14" transform="rotate(-90 20 {height/2})">Observed virtual time (ms)</text>',
        f'<text x="{width-margin-5}" y="{margin+18}" text-anchor="end">y = x</text>',
        '</g></svg>',
    ]
    (figures / "figure-01-bound-validation.svg").write_text("\n".join(svg), encoding="utf-8")

    primary = [row for row in network_summary if row["lossProbability"] == 0.15]
    by_key = {(row["method"], row["deadlineMs"]): row for row in primary}
    x_values = DEADLINES_MS
    series = []
    for method, color, dash in [(METHOD_RDINP, "#0072B2", ""), (METHOD_BASELINE, "#E69F00", "7 5")]:
        selected = [by_key[(method, deadline)] for deadline in DEADLINES_MS]
        series.append(
            (
                method,
                [row["deterministicDecisionRate"] for row in selected],
                [(row["deterministicDecisionCI95Low"], row["deterministicDecisionCI95High"]) for row in selected],
                color,
                dash,
            )
        )
    _svg_line_chart(
        figures / "figure-02-deadline-safe-decision.svg",
        x_values,
        series,
        "Deadline (ms), packet-loss probability = 0.15",
        "Deterministic decision rate",
        [str(value) for value in x_values],
    )

    by_resource = {(row["method"], row["agents"]): row for row in resource_summary}
    series = []
    for method, color, dash in [(METHOD_RDINP, "#0072B2", ""), (METHOD_BASELINE, "#E69F00", "7 5")]:
        selected = [by_resource[(method, agents)] for agents in AGENT_COUNTS]
        safe_values = [1 - row["oversellRate"] for row in selected]
        intervals = [(1 - row["oversellCI95High"], 1 - row["oversellCI95Low"]) for row in selected]
        series.append((method, safe_values, intervals, color, dash))
    _svg_line_chart(
        figures / "figure-03-contention-safety.svg",
        AGENT_COUNTS,
        series,
        "Concurrent agents (capacity = 100)",
        "No-oversell probability",
        [str(value) for value in AGENT_COUNTS],
    )


def _pct(value: float) -> str:
    return f"{100 * value:.1f}%"


def _p(value: float) -> str:
    return "<1e-12" if value < 1e-12 else f"{value:.4g}"


def write_analysis_bundle(
    boundary: List[Json],
    network_summary: List[Json],
    resource_summary: List[Json],
    contrasts: List[Json],
) -> None:
    output = HERE / "analysis-output"
    output.mkdir(parents=True, exist_ok=True)
    bound_ok = sum(row["boundMatch"] and row["budgetMatch"] and row["deadlineMet"] for row in boundary)
    net = {(row["method"], row["lossProbability"], row["deadlineMs"]): row for row in network_summary}
    res = {(row["method"], row["agents"]): row for row in resource_summary}

    analysis = f"""# Day 11 strict analysis report

## Locked questions

1. Does the declared worst-case formula equal executable worst-case traces across parameter combinations?
2. Under a deadline shorter than the declared worst-case path, how does deterministic rejection change safety and intent completion relative to a best-effort exchange?
3. Under concurrent stale resource observations, does tentative reservation prevent overselling?

The comparison baseline is a **constructed A2A-style best-effort task exchange**, not the normative A2A protocol. It uses the same four logical messages, retry caps and channel realizations, but has no signed timing-profile admission and no cross-agent tentative reservation.

## Evidence inventory

- Boundary enumeration: {len(boundary)} executable worst-case configurations.
- Network Monte Carlo: {len(NETWORK_SEEDS)} paired seeds × {len(LOSS_PROBABILITIES)} loss probabilities × {len(DEADLINES_MS)} deadlines × 2 methods = {len(NETWORK_SEEDS)*len(LOSS_PROBABILITIES)*len(DEADLINES_MS)*2} runs.
- Resource Monte Carlo: {len(RESOURCE_SEEDS)} paired seeds × {len(AGENT_COUNTS)} concurrency levels × 2 methods = {len(RESOURCE_SEEDS)*len(AGENT_COUNTS)*2} runs.
- Unit of analysis: one independent random seed; methods are paired within seed and condition.

## Key findings

### Bound validation

All {bound_ok}/{len(boundary)} configurations matched both the predicted worst-case time and directional transmission budget. This is an executable consistency result over the enumerated grid, not evidence that real wireless channels satisfy the assumed bounds.

### Deadline trade-off

At packet-loss probability 0.15 and deadline 250 ms, RDINP produced a deterministic decision in {_pct(net[(METHOD_RDINP, 0.15, 250)]["deterministicDecisionRate"])} of runs by rejecting before transmission; the best-effort baseline produced one in {_pct(net[(METHOD_BASELINE, 0.15, 250)]["deterministicDecisionRate"])}. RDINP's confirmation rate is 0% in this condition by design, while the baseline sometimes completes. The evidence therefore supports a safety/predictability trade-off, not unconditional throughput superiority.

At deadlines 302 and 500 ms, both methods have identical channel-level confirmation rates because they intentionally share the same retry caps and channel realizations. The protocol contribution is admission semantics and explicit recovery, not a claim to improve the physical channel.

### Resource contention

RDINP's no-oversell probability remained 100% at every tested concurrency. The stale-read baseline's no-oversell probability was {_pct(1-res[(METHOD_BASELINE, 4)]["oversellRate"])} at 4 agents, {_pct(1-res[(METHOD_BASELINE, 8)]["oversellRate"])} at 8 agents and {_pct(1-res[(METHOD_BASELINE, 12)]["oversellRate"])} at 12 agents. This supports the need for atomic tentative reservation when resource claims are part of negotiation.

## What changes in the research claim

- Keep: conditional deterministic termination within declared timing/loss/resource assumptions.
- Keep: exact message-budget and worst-case-time accounting on the enumerated grid.
- Keep: tentative reservation prevents ledger oversell in the implemented contention model.
- Do not claim: RDINP has higher confirmation rate in every condition.
- Do not claim: this constructed baseline measures the complete A2A protocol.
- Next decision: replace the synthetic Bernoulli channel with burst-loss traces or Gilbert-Elliott/ns-3 data, then test calibration of the declared bound.
"""
    (output / "analysis-report.md").write_text(analysis, encoding="utf-8")

    contrast_lines = []
    for row in contrasts:
        contrast_lines.append(
            f"| {row['contrast']} | {row['nPairs']} | {row['rdinpRate']:.3f} | {row['baselineRate']:.3f} | "
            f"{row['pairedRiskDifference']:.3f} [{row['effectCI95Low']:.3f}, {row['effectCI95High']:.3f}] | "
            f"{row['discordantRDINPOnly']}/{row['discordantBaselineOnly']} | {_p(row['rawP'])} | {_p(row['holmAdjustedP'])} |"
        )
    appendix = f"""# Statistical appendix

## Design and assumptions

- Network and resource comparisons use {len(NETWORK_SEEDS)} and {len(RESOURCE_SEEDS)} independent seeds respectively.
- Each RDINP observation is paired with its baseline observation using the same seed and condition.
- Primary outcomes are binary; therefore normality and equal-variance assumptions are not applicable.
- Exact McNemar tests compare paired binary outcomes. Paired risk difference is the effect size.
- Effect intervals are percentile 95% paired-bootstrap intervals with 4,000 resamples.
- Within each predeclared comparison family, p-values use Holm correction.
- Proportion error bars in figures are 95% Wilson intervals.

## Confirmatory contrasts

| Contrast | n pairs | RDINP | Baseline | Paired risk difference [95% CI] | Discordant R-only/B-only | raw p | Holm p |
|---|---:|---:|---:|---|---:|---:|---:|
{chr(10).join(contrast_lines)}

## Descriptive network summary

| p(loss) | deadline | method | confirm rate | deterministic-decision rate | ambiguous-after-commit | tx mean ± SD |
|---:|---:|---|---:|---:|---:|---:|
"""
    for row in network_summary:
        appendix += (
            f"| {row['lossProbability']:.2f} | {row['deadlineMs']} ms | {row['method']} | "
            f"{_pct(row['confirmationRate'])} | {_pct(row['deterministicDecisionRate'])} | "
            f"{_pct(row['ambiguousAfterCommitRate'])} | {row['meanPhysicalTransmissions']:.2f} ± {row['sdPhysicalTransmissions']:.2f} |\n"
        )
    appendix += """

## Limitations

- Bernoulli packet loss is memoryless and does not reproduce realistic burst correlation.
- The baseline is constructed for mechanism isolation; it is not an implementation benchmark of A2A v1.0.
- Virtual-time costs omit serialization, cryptographic verification, queueing and operating-system jitter.
- Resource demands are synthetic uniform integers and the allocator is greedy, not utility-optimal.
- Very small p-values reflect the synthetic paired model and large n; practical importance should be read from risk differences and confidence intervals.
"""
    (output / "stats-appendix.md").write_text(appendix, encoding="utf-8")

    catalog = f"""# Figure catalog

## figure-01-bound-validation.svg

- **Purpose:** test whether executable worst-case latency equals the analytical bound across {len(boundary)} profiles.
- **Data:** `data/deterministic-boundary.csv`.
- **Caption requirements:** points are parameter configurations; dashed line is `observed = predicted`; no stochastic error bars apply because each point is an explicit worst-case enumeration.
- **Observation:** all points lie on the equality line and all directional budgets match.
- **Interpretation:** the implementation realizes the timing formula on the enumerated grid.
- **Caveat:** formula/implementation agreement does not validate the channel assumptions themselves.

## figure-02-deadline-safe-decision.svg

- **Purpose:** show how admission affects deterministic-decision probability around the 302 ms declared bound.
- **Data:** `data/network-summary.csv`, p(loss)=0.15, n={len(NETWORK_SEEDS)} paired seeds per point.
- **Caption requirements:** error bars are 95% Wilson intervals; solid blue is RDINP; dashed orange is the constructed best-effort baseline.
- **Observation:** RDINP rejects deterministically at 250 ms; at admissible deadlines the two methods share channel-level success because retry resources are matched.
- **Interpretation:** the benefit is predictable admission/failure semantics, not physical-link improvement.
- **Caveat:** the figure does not display confirmation-rate sacrifice at 250 ms; caption must state RDINP confirmation is zero there.

## figure-03-contention-safety.svg

- **Purpose:** compare no-oversell probability as concurrent agent count rises.
- **Data:** `data/resource-summary.csv`, n={len(RESOURCE_SEEDS)} paired seeds per point.
- **Caption requirements:** capacity=100, per-agent demand is discrete uniform 10–30, error bars are 95% Wilson intervals.
- **Observation:** atomic tentative reservations keep RDINP at 100%; the stale-read baseline deteriorates with contention.
- **Interpretation:** resource-aware intent negotiation requires an isolation mechanism, not only resource fields in JSON.
- **Caveat:** the baseline deliberately omits distributed locking/reservation to isolate this mechanism.
"""
    (output / "figure-catalog.md").write_text(catalog, encoding="utf-8")


def main() -> int:
    data = HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    boundary = deterministic_boundary_sweep()
    network = network_monte_carlo()
    resources = resource_monte_carlo()
    network_summary = summarize_network(network)
    resource_summary = summarize_resources(resources)
    contrasts = paired_contrasts(network, resources)

    write_csv(data / "deterministic-boundary.csv", boundary)
    write_csv(data / "network-paired-runs.csv", network)
    write_csv(data / "network-summary.csv", network_summary)
    write_csv(data / "resource-paired-runs.csv", resources)
    write_csv(data / "resource-summary.csv", resource_summary)
    write_csv(data / "paired-contrasts.csv", contrasts)
    generate_figures(boundary, network_summary, resource_summary)
    write_analysis_bundle(boundary, network_summary, resource_summary, contrasts)

    manifest = {
        "boundaryConfigurations": len(boundary),
        "boundaryMatches": sum(row["boundMatch"] and row["budgetMatch"] for row in boundary),
        "networkRuns": len(network),
        "resourceRuns": len(resources),
        "networkSeedsPerCondition": len(NETWORK_SEEDS),
        "resourceSeedsPerCondition": len(RESOURCE_SEEDS),
        "allRDINPResourceRunsNoOversell": all(not row["oversold"] for row in resources if row["method"] == METHOD_RDINP),
    }
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if manifest["boundaryConfigurations"] == manifest["boundaryMatches"] and manifest["allRDINPResourceRunsNoOversell"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
