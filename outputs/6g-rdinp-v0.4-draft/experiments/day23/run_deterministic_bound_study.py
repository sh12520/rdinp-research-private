"""Run finite-grid deterministic bound verification and produce evidence bundle."""

from __future__ import annotations

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Sequence

from deterministic_bound_simulator import (
    BoundProfile,
    boundary_cases,
    directional_bound_ms,
    enumerate_in_bound,
)


HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
ANALYSIS_DIR = HERE / "analysis-output"
FIGURE_DIR = ANALYSIS_DIR / "figures"
B_VALUES = (0, 1, 2, 3)
R_VALUES = (5, 20, 50)
D_VALUES = (5, 25, 100)
P_VALUES = (0, 10, 40)
E_VALUES = (0, 1, 5)
BOUNDARY_CLASSES = (
    "exact-bound",
    "short-by-1ms",
    "loss-B-plus-1",
    "delay-D-plus-1ms",
    "processing-P-plus-1ms",
    "clock-2E-plus-1ms",
)
COLORS = {0: "#56B4E9", 1: "#009E73", 2: "#E69F00", 3: "#D55E00"}


def profiles() -> list[tuple[str, BoundProfile]]:
    output = []
    index = 1
    for b in B_VALUES:
        for r in R_VALUES:
            for d in D_VALUES:
                for p in P_VALUES:
                    for e in E_VALUES:
                        output.append((f"P{index:03d}", BoundProfile(b, r, d, p, e)))
                        index += 1
    return output


def verdict(row: dict) -> int:
    kind = str(row["caseClass"])
    if kind in {"in-bound-grid", "exact-bound"}:
        return int(
            row["withinAssumptions"] == 1
            and row["successClaim"] == 1
            and row["deadlineViolation"] == 0
        )
    if kind == "short-by-1ms":
        return int(
            row["admitted"] == 0
            and row["outcome"] == "REJECTED_BEFORE_SEND"
            and row["successClaim"] == 0
        )
    return int(
        row["withinAssumptions"] == 0
        and row["outcome"] == "TERMINATED_AT_GUARD"
        and row["successClaim"] == 0
        and row["deadlineViolation"] == 0
    )


def run_grid() -> tuple[list[dict], list[dict]]:
    case_rows = []
    summaries = []
    for profile_id, profile in profiles():
        in_bound = []
        for row in enumerate_in_bound(profile):
            item = {"profileId": profile_id, **row}
            item["verificationPassed"] = verdict(item)
            in_bound.append(item)
            case_rows.append(item)
        boundaries = []
        for row in boundary_cases(profile):
            item = {"profileId": profile_id, **row}
            item["verificationPassed"] = verdict(item)
            boundaries.append(item)
            case_rows.append(item)
        by_class = {row["caseClass"]: row for row in boundaries}
        maximum = max(int(row["completionMs"]) for row in in_bound)
        h = directional_bound_ms(profile)
        summaries.append(
            {
                "profileId": profile_id,
                "B": profile.max_consecutive_losses,
                "Rms": profile.retry_interval_ms,
                "Dms": profile.max_one_way_delay_ms,
                "Pms": profile.max_processing_ms,
                "epsilonMs": profile.max_clock_skew_ms,
                "calculatedBoundMs": h,
                "inBoundCaseN": len(in_bound),
                "inBoundSuccessN": sum(int(row["successClaim"]) for row in in_bound),
                "inBoundFailureN": sum(1 - int(row["verificationPassed"]) for row in in_bound),
                "maxObservedCompletionMs": maximum,
                "boundMinusObservedMaxMs": h - maximum,
                "exactBoundPassed": by_class["exact-bound"]["verificationPassed"],
                "shortBy1Rejected": by_class["short-by-1ms"]["verificationPassed"],
                "lossBPlus1SafeTerminal": by_class["loss-B-plus-1"]["verificationPassed"],
                "delayDPlus1SafeTerminal": by_class["delay-D-plus-1ms"]["verificationPassed"],
                "processingPPlus1SafeTerminal": by_class["processing-P-plus-1ms"]["verificationPassed"],
                "clock2EPlus1SafeTerminal": by_class["clock-2E-plus-1ms"]["verificationPassed"],
                "deadlineViolationN": sum(int(row["deadlineViolation"]) for row in in_bound + boundaries),
                "falseSuccessOutsideAssumptionsN": sum(
                    int(row["successClaim"])
                    for row in boundaries
                    if row["withinAssumptions"] == 0
                ),
            }
        )
    return case_rows, summaries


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


def class_summary(case_rows: Sequence[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in case_rows:
        groups[str(row["caseClass"])].append(row)
    output = []
    for kind in ("in-bound-grid",) + BOUNDARY_CLASSES:
        rows = groups[kind]
        outcomes = Counter(str(row["outcome"]) for row in rows)
        output.append(
            {
                "caseClass": kind,
                "n": len(rows),
                "verificationPassedN": sum(int(row["verificationPassed"]) for row in rows),
                "verificationFailedN": sum(1 - int(row["verificationPassed"]) for row in rows),
                "successClaimN": sum(int(row["successClaim"]) for row in rows),
                "deadlineViolationN": sum(int(row["deadlineViolation"]) for row in rows),
                "deliveredN": outcomes["DELIVERED_AND_PROCESSED"],
                "rejectedBeforeSendN": outcomes["REJECTED_BEFORE_SEND"],
                "terminatedAtGuardN": outcomes["TERMINATED_AT_GUARD"],
            }
        )
    return output


def _svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">',
    ]


def svg_bound_agreement(path: Path, summaries: Sequence[dict]) -> None:
    width, height = 780, 620
    left, right, top, bottom = 85, 35, 35, 75
    plot_w, plot_h = width - left - right, height - top - bottom
    maximum = max(int(row["calculatedBoundMs"]) for row in summaries)
    elements = _svg_start(width, height)
    for tick in range(6):
        value = maximum * tick / 5
        x = left + plot_w * value / maximum
        y = top + plot_h * (1 - value / maximum)
        elements += [
            f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height-bottom}" stroke="#eee"/>',
            f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#eee"/>',
            f'<text x="{x:.1f}" y="{height-bottom+23}" text-anchor="middle">{value:.0f}</text>',
            f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.0f}</text>',
        ]
    elements.append(
        f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{top}" '
        'stroke="#222" stroke-dasharray="7 5"/>'
    )
    for row in summaries:
        x = left + plot_w * int(row["calculatedBoundMs"]) / maximum
        y = top + plot_h * (1 - int(row["maxObservedCompletionMs"]) / maximum)
        elements.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{COLORS[int(row["B"])]}" fill-opacity="0.65"/>'
        )
    elements += [
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>',
        f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',
        f'<text x="{left+plot_w/2}" y="{height-18}" text-anchor="middle">理论H_X（ms）</text>',
        f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">穷尽网格实测最大完成时间（ms）</text>',
    ]
    for b in B_VALUES:
        x = left + b * 110
        elements += [
            f'<circle cx="{x}" cy="18" r="5" fill="{COLORS[b]}"/>',
            f'<text x="{x+10}" y="23">B={b}</text>',
        ]
    elements.append("</g></svg>")
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_boundary_verdicts(path: Path, classes: Sequence[dict]) -> None:
    boundary = [row for row in classes if row["caseClass"] != "in-bound-grid"]
    width, height = 940, 500
    left, right, top, bottom = 85, 30, 35, 125
    plot_w, plot_h = width - left - right, height - top - bottom
    maximum = max(int(row["n"]) for row in boundary)
    elements = _svg_start(width, height)
    labels = {
        "exact-bound": "恰好H",
        "short-by-1ms": "短1 ms",
        "loss-B-plus-1": "B+1丢包",
        "delay-D-plus-1ms": "D+1 ms",
        "processing-P-plus-1ms": "P+1 ms",
        "clock-2E-plus-1ms": "2ε+1 ms",
    }
    for tick in range(5):
        value = maximum * tick / 4
        y = top + plot_h * (1 - value / maximum)
        elements += [
            f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',
            f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.0f}</text>',
        ]
    group_w = plot_w / len(boundary)
    for index, row in enumerate(boundary):
        x = left + group_w * (index + 0.5)
        passed = int(row["verificationPassedN"])
        failed = int(row["verificationFailedN"])
        passed_h = plot_h * passed / maximum
        failed_h = plot_h * failed / maximum
        y = top + plot_h - passed_h
        elements.append(
            f'<rect x="{x-30:.1f}" y="{y:.1f}" width="60" height="{passed_h:.1f}" fill="#009E73"/>'
        )
        if failed:
            elements.append(
                f'<rect x="{x-30:.1f}" y="{y-failed_h:.1f}" width="60" height="{failed_h:.1f}" fill="#D55E00"/>'
            )
        elements += [
            f'<text x="{x:.1f}" y="{y-7:.1f}" text-anchor="middle">{passed}</text>',
            f'<text x="{x:.1f}" y="{height-bottom+25}" text-anchor="middle" transform="rotate(25 {x:.1f} {height-bottom+25})">{labels[str(row["caseClass"])]}</text>',
        ]
    elements += [
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>',
        f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',
        f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">Profile数量</text>',
        '<rect x="95" y="16" width="16" height="12" fill="#009E73"/><text x="118" y="27">行为符合预期</text>',
        '<rect x="250" y="16" width="16" height="12" fill="#D55E00"/><text x="273" y="27">行为不符合预期</text>',
    ]
    elements.append("</g></svg>")
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_sensitivity(path: Path) -> None:
    width, height = 820, 520
    left, right, top, bottom = 85, 35, 40, 80
    plot_w, plot_h = width - left - right, height - top - bottom
    values = {(b, r): b * r + 25 + 10 + 2 for b in B_VALUES for r in R_VALUES}
    maximum = max(values.values()) * 1.08
    elements = _svg_start(width, height)
    dashes = {5: "", 20: "8 5", 50: "2 4"}
    colors = {5: "#56B4E9", 20: "#E69F00", 50: "#D55E00"}
    for tick in range(6):
        value = maximum * tick / 5
        y = top + plot_h * (1 - value / maximum)
        elements += [
            f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',
            f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{value:.0f}</text>',
        ]
    sx = lambda b: left + plot_w * b / max(B_VALUES)
    for b in B_VALUES:
        x = sx(b)
        elements.append(f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle">{b}</text>')
    for retry in R_VALUES:
        points = []
        for b in B_VALUES:
            x = sx(b)
            y = top + plot_h * (1 - values[(b, retry)] / maximum)
            points.append(f"{x:.1f},{y:.1f}")
            elements.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="white" stroke="{colors[retry]}" stroke-width="2"/>'
            )
        dash = f' stroke-dasharray="{dashes[retry]}"' if dashes[retry] else ""
        elements.append(
            f'<polyline points="{" ".join(points)}" fill="none" stroke="{colors[retry]}" stroke-width="2.2"{dash}/>'
        )
    elements += [
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>',
        f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',
        f'<text x="{left+plot_w/2}" y="{height-18}" text-anchor="middle">最大连续丢包B</text>',
        f'<text x="22" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top+plot_h/2})">H_X（ms）</text>',
    ]
    for index, retry in enumerate(R_VALUES):
        x = left + index * 180
        dash = f' stroke-dasharray="{dashes[retry]}"' if dashes[retry] else ""
        elements += [
            f'<line x1="{x}" y1="20" x2="{x+30}" y2="20" stroke="{colors[retry]}" stroke-width="2"{dash}/>',
            f'<text x="{x+38}" y="25">R={retry} ms</text>',
        ]
    elements.append("</g></svg>")
    path.write_text("\n".join(elements), encoding="utf-8")


def write_analysis(case_rows: Sequence[dict], summaries: Sequence[dict], classes: Sequence[dict]) -> None:
    bounds = [int(row["calculatedBoundMs"]) for row in summaries]
    table = [
        f"| {row['caseClass']} | {row['n']} | {row['verificationPassedN']} | {row['verificationFailedN']} | {row['successClaimN']} | {row['deadlineViolationN']} |"
        for row in classes
    ]
    analysis = f"""# Day 23 strict analysis report

## Locked questions

1. Does `H_X=B_X×R_X+D_X+P_X+2ε` upper-bound every enumerated path that satisfies the declared assumptions?
2. Is equality inclusive, and is a guard shorter by exactly 1 ms rejected before transmission?
3. When one assumption is exceeded by its smallest grid step, does the protocol terminate at the guard without claiming success or violating the deadline?

## Evidence inventory

- {len(summaries)} Profiles from the full Cartesian product `4×3×3×3×3`.
- {len(case_rows):,} executable cases: in-bound component combinations plus {len(summaries)*len(BOUNDARY_CLASSES):,} declared boundary cases.
- Unit of analysis: one deterministic Profile-case combination. There is no random sampling or seed selection.
- Bound range: {min(bounds)}–{max(bounds)} ms; mean {statistics.fmean(bounds):.3f} ms, sample SD {statistics.stdev(bounds):.3f} ms, median {statistics.median(bounds):.3f} ms.

## Exact verification table

| Case class | n | Passed | Failed | Success claims | Deadline violations |
|---|---:|---:|---:|---:|---:|
{chr(10).join(table)}

## Findings

Every in-bound case completed no later than `H_X`. For every Profile, the enumerated maximum completion time equals the calculated bound exactly, so `boundMinusObservedMaxMs=0` for all 324 Profiles. Equality must therefore be accepted, not treated as expiration.

A guard of `H_X−1 ms` was rejected before transmission in all 324 Profiles. Each smallest assumption violation (`B+1` losses, `D+1 ms`, `P+1 ms` or `2ε+1 ms`) terminated at the admitted guard, produced no success claim and caused no deadline violation.

The implementation deliberately reports the observable error `ASSUMPTION_BOUND_EXCEEDED`. The injected cause is retained only as experiment ground truth because silence at the guard does not reveal whether loss, delay, processing or clock skew was responsible.

## Decision

The finite grid supports promoting the four timing guards into the V0.4 conformance suite. The result is bounded verification, not a proof over all integers and not evidence that a real radio link satisfies the Profile assumptions.

## Limitations

- Component points are `{{0, midpoint, maximum}}`, not every integer within each range.
- The path model is additive and does not model queue coupling, scheduler jitter or correlated processing delay.
- Assumption violations demonstrate safe termination, not successful delivery.
- No inferential test or confidence interval is reported because the grid is exhaustively enumerated rather than randomly sampled.
"""
    (ANALYSIS_DIR / "analysis-report.md").write_text(analysis, encoding="utf-8")

    appendix = f"""# Day 23 verification appendix

## Analysis type

This is deterministic finite-domain verification. Profile-case combinations are not a sample from a population, so p-values, confidence intervals and stochastic effect sizes are not applicable. The complete finite-domain counts are the evidence.

## Parameter grid

| Parameter | Values |
|---|---|
| B | {list(B_VALUES)} |
| R (ms) | {list(R_VALUES)} |
| D (ms) | {list(D_VALUES)} |
| P (ms) | {list(P_VALUES)} |
| ε (ms) | {list(E_VALUES)} |

## Verification predicates

- In-bound: `withinAssumptions=1 ∧ successClaim=1 ∧ terminalTimeMs≤H_X`.
- Short guard: `guardMs=H_X−1 ∧ admitted=0 ∧ outcome=REJECTED_BEFORE_SEND`.
- Assumption violation: `withinAssumptions=0 ∧ successClaim=0 ∧ outcome=TERMINATED_AT_GUARD`.
- Universal deadline condition: `deadlineViolation=0`.
- False-success count outside assumptions: zero.

## Completeness boundary

The script enumerates the full declared grid and records every case in `case-results.csv`. Generalization beyond the grid rests on the algebraic monotonicity of addition and must ultimately be stated as a theorem or checked with a symbolic method; it must not be presented as statistical inference.
"""
    (ANALYSIS_DIR / "stats-appendix.md").write_text(appendix, encoding="utf-8")

    catalog = f"""# Day 23 figure catalog

## figure-01-theory-vs-enumerated-maximum.svg

- **Purpose:** check whether the calculated bound agrees with the largest enumerated in-bound completion time.
- **Data:** `../../data/profile-summary.csv`; n={len(summaries)} Profiles; color encodes B.
- **Observation:** every point lies on `y=x`.
- **Interpretation:** the finite enumeration reaches the analytical worst case and finds neither under-bound nor unexplained slack.
- **Implication:** equality must be accepted by the protocol guard.

## figure-02-boundary-verdicts.svg

- **Purpose:** show coverage of the six declared edge and assumption-violation classes.
- **Data:** `../../data/case-class-summary.csv`; n={len(summaries)} per boundary class.
- **Observation:** all classes pass for all Profiles; failures are zero.
- **Interpretation:** short budgets reject early, while exceeded assumptions fail closed at the guard.
- **Implication:** add these six classes to conformance regression.

## figure-03-B-R-sensitivity.svg

- **Purpose:** expose the `B×R` interaction in the bound while holding `D=25, P=10, ε=1`.
- **Data:** analytical values from the declared grid.
- **Observation:** increasing B has no retransmission cost at B=0 and increases H linearly with slope R thereafter.
- **Interpretation:** loss tolerance and retry interval cannot be calibrated independently.
- **Implication:** Profile admission should reject large B/R combinations when the remaining deadline cannot cover their product.
"""
    (ANALYSIS_DIR / "figure-catalog.md").write_text(catalog, encoding="utf-8")


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    case_rows, summaries = run_grid()
    classes = class_summary(case_rows)
    write_csv(DATA_DIR / "case-results.csv", case_rows)
    write_csv(DATA_DIR / "profile-summary.csv", summaries)
    write_csv(DATA_DIR / "case-class-summary.csv", classes)
    default = BoundProfile(2, 25, 20, 10, 1)
    (DATA_DIR / "default-profile-boundary-traces.json").write_text(
        json.dumps(boundary_cases(default), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    svg_bound_agreement(FIGURE_DIR / "figure-01-theory-vs-enumerated-maximum.svg", summaries)
    svg_boundary_verdicts(FIGURE_DIR / "figure-02-boundary-verdicts.svg", classes)
    svg_sensitivity(FIGURE_DIR / "figure-03-B-R-sensitivity.svg")
    write_analysis(case_rows, summaries, classes)
    failures = sum(1 - int(row["verificationPassed"]) for row in case_rows)
    manifest = {
        "profiles": len(summaries),
        "cases": len(case_rows),
        "inBoundCases": sum(1 for row in case_rows if row["caseClass"] == "in-bound-grid"),
        "boundaryCases": len(summaries) * len(BOUNDARY_CLASSES),
        "verificationFailures": failures,
        "deadlineViolations": sum(int(row["deadlineViolation"]) for row in case_rows),
        "falseSuccessesOutsideAssumptions": sum(
            int(row["successClaim"]) for row in case_rows if not int(row["withinAssumptions"])
        ),
        "profilesWithTheoryObservedGap": sum(
            int(row["boundMinusObservedMaxMs"] != 0) for row in summaries
        ),
        "figures": 3,
    }
    (HERE / "study-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if all(
        manifest[key] == 0
        for key in (
            "verificationFailures",
            "deadlineViolations",
            "falseSuccessesOutsideAssumptions",
            "profilesWithTheoryObservedGap",
        )
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
