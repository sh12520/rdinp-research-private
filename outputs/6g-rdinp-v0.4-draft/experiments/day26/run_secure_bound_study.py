"""Run the Day-26 finite-grid study for H_X^secure and M_X."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Sequence

from secure_bound_simulator import (
    SecureBoundProfile,
    boundary_cases,
    component_scan,
    secure_bound_ms,
    transport_bound_ms,
)


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis-output"
FIGURES = ANALYSIS / "figures"
B_VALUES = (0, 1, 2, 3)
R_VALUES = (5, 20, 50)
D_VALUES = (5, 25, 100)
P_VALUES = (0, 10, 40)
E_VALUES = (0, 1, 5)
S_VALUES = (0, 2, 10)
M_VALUES = (1024, 4096, 16384)
BOUNDARY_ORDER = (
    "secure-exact-bound", "secure-short-by-1ms", "legacy-H-guard",
    "security-S-plus-1ms", "size-M-exact", "size-M-plus-1B",
    "loss-B-plus-1", "delay-D-plus-1ms", "processing-P-plus-1ms",
    "clock-2E-plus-1ms",
)


def profiles() -> list[tuple[str, SecureBoundProfile]]:
    result = []
    index = 1
    for b in B_VALUES:
        for r in R_VALUES:
            for d in D_VALUES:
                for p in P_VALUES:
                    for e in E_VALUES:
                        for s in S_VALUES:
                            for m in M_VALUES:
                                result.append((f"SP{index:04d}", SecureBoundProfile(b, r, d, p, e, s, m)))
                                index += 1
    return result


def expected(row: dict) -> int:
    kind = str(row["caseClass"])
    if kind in {"in-bound-component-scan", "secure-exact-bound", "size-M-exact"}:
        return int(row["withinAssumptions"] == 1 and row["successClaim"] == 1 and row["deadlineViolation"] == 0)
    if kind == "secure-short-by-1ms":
        return int(row["admitted"] == 0 and row["reasonCode"] == "INSUFFICIENT_TIME_BUDGET")
    if kind == "legacy-H-guard":
        if int(row["max_security_processing_ms"]) == 0:
            return int(row["successClaim"] == 1)
        return int(
            row["admitted"] == 1 and row["withinAssumptions"] == 1
            and row["reasonCode"] == "TIME_BUDGET_EXCEEDED" and row["successClaim"] == 0
        )
    if kind == "size-M-plus-1B":
        return int(
            row["outcome"] == "REJECTED_BEFORE_CANONICALIZATION"
            and row["reasonCode"] == "MESSAGE_SIZE_LIMIT_EXCEEDED"
            and row["successClaim"] == 0
        )
    return int(
        row["withinAssumptions"] == 0 and row["outcome"] == "TERMINATED_AT_GUARD"
        and row["reasonCode"] == "ASSUMPTION_BOUND_EXCEEDED"
        and row["successClaim"] == 0 and row["deadlineViolation"] == 0
    )


def run() -> tuple[list[dict], list[dict]]:
    cases: list[dict] = []
    summaries: list[dict] = []
    for profile_id, profile in profiles():
        inner = []
        for row in component_scan(profile):
            item = {"profileId": profile_id, **row}
            item["verificationPassed"] = expected(item)
            inner.append(item)
            cases.append(item)
        boundaries = []
        for row in boundary_cases(profile):
            item = {"profileId": profile_id, **row}
            item["verificationPassed"] = expected(item)
            boundaries.append(item)
            cases.append(item)
        by_class = {row["caseClass"]: row for row in boundaries}
        summaries.append({
            "profileId": profile_id,
            "B": profile.max_consecutive_losses,
            "Rms": profile.retry_interval_ms,
            "Dms": profile.max_one_way_delay_ms,
            "Pms": profile.max_processing_ms,
            "epsilonMs": profile.max_clock_skew_ms,
            "Sms": profile.max_security_processing_ms,
            "Mbytes": profile.max_canonical_message_bytes,
            "transportBoundMs": transport_bound_ms(profile),
            "secureBoundMs": secure_bound_ms(profile),
            "securityBudgetIncrementMs": secure_bound_ms(profile) - transport_bound_ms(profile),
            "inBoundCaseN": len(inner),
            "maxObservedCompletionMs": max(int(row["completionMs"]) for row in inner),
            "secureBoundMinusObservedMaxMs": secure_bound_ms(profile) - max(int(row["completionMs"]) for row in inner),
            "legacyFalseAdmission": int(
                profile.max_security_processing_ms > 0
                and by_class["legacy-H-guard"]["admitted"] == 1
                and by_class["legacy-H-guard"]["successClaim"] == 0
            ),
            "verificationFailedN": sum(1 - int(row["verificationPassed"]) for row in inner + boundaries),
            "deadlineViolationN": sum(int(row["deadlineViolation"]) for row in inner + boundaries),
            "falseSuccessOutsideAssumptionsN": sum(
                int(row["successClaim"]) for row in boundaries if row["withinAssumptions"] == 0
            ),
        })
    return cases, summaries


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


def class_summary(cases: Sequence[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in cases:
        groups[str(row["caseClass"])].append(row)
    rows = []
    for kind in ("in-bound-component-scan",) + BOUNDARY_ORDER:
        group = groups[kind]
        outcomes = Counter(str(row["outcome"]) for row in group)
        rows.append({
            "caseClass": kind,
            "n": len(group),
            "verificationPassedN": sum(int(row["verificationPassed"]) for row in group),
            "verificationFailedN": sum(1 - int(row["verificationPassed"]) for row in group),
            "successClaimN": sum(int(row["successClaim"]) for row in group),
            "deadlineViolationN": sum(int(row["deadlineViolation"]) for row in group),
            "deliveredN": outcomes["DELIVERED_AND_PROCESSED"],
            "rejectedBeforeSignN": outcomes["REJECTED_BEFORE_SIGN"],
            "rejectedBeforeCanonicalizationN": outcomes["REJECTED_BEFORE_CANONICALIZATION"],
            "terminatedAtGuardN": outcomes["TERMINATED_AT_GUARD"],
        })
    return rows


def svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">',
    ]


def plot_bound_agreement(path: Path, summaries: Sequence[dict]) -> None:
    width, height = 760, 590
    left, top, right, bottom = 80, 35, 30, 70
    pw, ph = width-left-right, height-top-bottom
    maximum = max(int(row["secureBoundMs"]) for row in summaries)
    e = svg_start(width, height)
    for tick in range(6):
        value = maximum * tick / 5
        x = left + pw * value / maximum
        y = top + ph * (1-value/maximum)
        e += [f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height-bottom}" stroke="#eee"/>',
              f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#eee"/>',
              f'<text x="{x:.1f}" y="{height-bottom+22}" text-anchor="middle">{value:.0f}</text>',
              f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end">{value:.0f}</text>']
    e.append(f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{top}" stroke="#222" stroke-dasharray="7 5"/>')
    colors = {0: "#56B4E9", 2: "#E69F00", 10: "#D55E00"}
    for row in summaries:
        x = left + pw * int(row["secureBoundMs"]) / maximum
        y = top + ph * (1-int(row["maxObservedCompletionMs"])/maximum)
        e.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5" fill="{colors[int(row["Sms"])]}" fill-opacity="0.45"/>')
    e += [f'<text x="{left+pw/2}" y="{height-16}" text-anchor="middle">理论 H_X^secure（ms）</text>',
          f'<text x="20" y="{top+ph/2}" text-anchor="middle" transform="rotate(-90 20 {top+ph/2})">扫描最大完成时间（ms）</text>']
    for index, s in enumerate(S_VALUES):
        x = 100 + index*135
        e += [f'<circle cx="{x}" cy="18" r="5" fill="{colors[s]}"/><text x="{x+10}" y="23">S={s} ms</text>']
    e.append("</g></svg>")
    path.write_text("\n".join(e), encoding="utf-8")


def plot_legacy_gap(path: Path, summaries: Sequence[dict]) -> None:
    grouped = {s: sum(int(row["legacyFalseAdmission"]) for row in summaries if int(row["Sms"]) == s) for s in S_VALUES}
    width, height = 650, 430
    left, top, right, bottom = 75, 35, 25, 70
    pw, ph = width-left-right, height-top-bottom
    maximum = max(grouped.values()) or 1
    e = svg_start(width, height)
    for index, s in enumerate(S_VALUES):
        x = left + pw*(index+.5)/len(S_VALUES)
        bar_h = ph*grouped[s]/maximum
        e += [f'<rect x="{x-45:.1f}" y="{top+ph-bar_h:.1f}" width="90" height="{bar_h:.1f}" fill="#D55E00"/>',
              f'<text x="{x:.1f}" y="{top+ph-bar_h-8:.1f}" text-anchor="middle">{grouped[s]}</text>',
              f'<text x="{x:.1f}" y="{height-bottom+25}" text-anchor="middle">S={s} ms</text>']
    e += [f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222"/>',
          f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',
          f'<text x="20" y="{top+ph/2}" text-anchor="middle" transform="rotate(-90 20 {top+ph/2})">旧 H_X 造成的错误准入 Profile 数</text>']
    e.append("</g></svg>")
    path.write_text("\n".join(e), encoding="utf-8")


def plot_boundary_results(path: Path, classes: Sequence[dict]) -> None:
    rows = [row for row in classes if row["caseClass"] != "in-bound-component-scan"]
    width, height = 1050, 470
    left, top, right, bottom = 75, 35, 25, 125
    pw, ph = width-left-right, height-top-bottom
    maximum = max(int(row["n"]) for row in rows)
    e = svg_start(width, height)
    for index, row in enumerate(rows):
        x = left + pw*(index+.5)/len(rows)
        passed = int(row["verificationPassedN"])
        failed = int(row["verificationFailedN"])
        hp, hf = ph*passed/maximum, ph*failed/maximum
        e.append(f'<rect x="{x-25:.1f}" y="{top+ph-hp:.1f}" width="50" height="{hp:.1f}" fill="#009E73"/>')
        if failed:
            e.append(f'<rect x="{x-25:.1f}" y="{top+ph-hp-hf:.1f}" width="50" height="{hf:.1f}" fill="#D55E00"/>')
        label = str(row["caseClass"])
        e += [f'<text x="{x:.1f}" y="{top+ph-hp-6:.1f}" text-anchor="middle">{passed}</text>',
              f'<text x="{x:.1f}" y="{height-bottom+22}" text-anchor="end" transform="rotate(-35 {x:.1f} {height-bottom+22})">{label}</text>']
    e += [f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>',
          '<rect x="85" y="15" width="14" height="11" fill="#009E73"/><text x="105" y="25">符合预期</text>',
          '<rect x="200" y="15" width="14" height="11" fill="#D55E00"/><text x="220" y="25">不符合预期</text>']
    e.append("</g></svg>")
    path.write_text("\n".join(e), encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    cases, summaries = run()
    classes = class_summary(cases)
    case_path = DATA / "secure-bound-cases.csv"
    profile_path = ANALYSIS / "profile-summary.csv"
    class_path = ANALYSIS / "class-summary.csv"
    write_csv(case_path, cases)
    write_csv(profile_path, summaries)
    write_csv(class_path, classes)
    plot_bound_agreement(FIGURES / "secure-bound-agreement.svg", summaries)
    plot_legacy_gap(FIGURES / "legacy-bound-false-admissions.svg", summaries)
    plot_boundary_results(FIGURES / "boundary-verdicts.svg", classes)
    summary = {
        "design": "finite combinatorial boundary scan; no random sampling",
        "profileCount": len(summaries),
        "caseCount": len(cases),
        "componentScanCaseCount": sum(1 for row in cases if row["caseClass"] == "in-bound-component-scan"),
        "boundaryCaseCount": sum(1 for row in cases if row["caseClass"] != "in-bound-component-scan"),
        "verificationFailureCount": sum(1-int(row["verificationPassed"]) for row in cases),
        "deadlineViolationCount": sum(int(row["deadlineViolation"]) for row in cases),
        "falseSuccessOutsideAssumptionsCount": sum(
            int(row["successClaim"]) for row in cases if row["withinAssumptions"] == 0
        ),
        "legacyFalseAdmissionCount": sum(int(row["legacyFalseAdmission"]) for row in summaries),
        "legacyFalseAdmissionProfilesExpected": 1944,
        "secureBoundAgreementFailureCount": sum(
            int(row["secureBoundMinusObservedMaxMs"] != 0) for row in summaries
        ),
        "factorLevels": {"B": B_VALUES, "Rms": R_VALUES, "Dms": D_VALUES, "Pms": P_VALUES, "epsilonMs": E_VALUES, "Sms": S_VALUES, "Mbytes": M_VALUES},
        "claimBoundary": "Finite model verification only; measured P99 is not treated as deterministic WCET evidence.",
    }
    summary_path = ANALYSIS / "study-summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_files = sorted(
        path for path in HERE.rglob("*")
        if path.is_file() and path.name != "study-manifest.json" and "__pycache__" not in path.parts
    )
    manifest = {
        "study": "RDINP Day26 security-inclusive deterministic bound",
        "generatedOn": "2026-09-09",
        "files": [{"path": str(path.relative_to(HERE)).replace("\\", "/"), "sha256": sha256(path)} for path in manifest_files],
    }
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
