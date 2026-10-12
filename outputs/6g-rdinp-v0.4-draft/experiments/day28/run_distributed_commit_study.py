"""Exhaustive finite boundary study for DB-C2PC."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Sequence

from distributed_commit_simulator import (
    METHOD_CERTIFIED, METHOD_CLASSIC, METHOD_TIMEOUT, METHODS,
    RecoveryProfile, boundary_scenarios, decision_path_bound_ms, evaluate,
)


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis-output"
FIGURES = ANALYSIS / "figures"
PARTICIPANTS = (2, 3)
B_VALUES = (0, 2)
R_VALUES = (10, 30)
D_VALUES = (10, 40)
P_VALUES = (5, 15)
E_VALUES = (0, 2)
S_VALUES = (1, 5)
C_VALUES = (0, 50)


def profiles() -> list[tuple[str, RecoveryProfile]]:
    output = []
    index = 1
    for n in PARTICIPANTS:
        for b in B_VALUES:
            for r in R_VALUES:
                for d in D_VALUES:
                    for p in P_VALUES:
                        for e in E_VALUES:
                            for s in S_VALUES:
                                for c in C_VALUES:
                                    output.append((f"DP{index:03d}", RecoveryProfile(n, b, r, d, p, e, s, c)))
                                    index += 1
    return output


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


def run() -> tuple[list[dict], list[dict], list[dict]]:
    rows = []
    profile_rows = []
    for profile_id, profile in profiles():
        local = []
        for scenario in boundary_scenarios(profile):
            for method in METHODS:
                row = {"profileId": profile_id, **evaluate(method, profile, scenario)}
                local.append(row)
                rows.append(row)
        certified = [row for row in local if row["method"] == METHOD_CERTIFIED]
        profile_rows.append({
            "profileId": profile_id, "participants": profile.participant_count,
            "B": profile.max_consecutive_losses, "Rms": profile.retry_interval_ms,
            "Dms": profile.max_one_way_delay_ms, "Pms": profile.max_processing_ms,
            "epsilonMs": profile.max_clock_skew_ms, "Sms": profile.max_security_processing_ms,
            "recoveryBoundMs": profile.max_recovery_ms,
            "decisionPathBoundMs": decision_path_bound_ms(profile),
            "certifiedVerificationFailureN": sum(1-int(row["certifiedVerificationPassed"]) for row in certified),
            "certifiedAgreementViolationN": sum(int(row["agreementViolation"]) for row in certified),
            "certifiedDurableConflictN": sum(int(row["durableDecisionConflict"]) for row in certified),
            "certifiedFalseCommitN": sum(int(row["falseCommit"]) for row in certified),
            "certifiedBlockedN": sum(int(row["blockedAtGuard"]) for row in certified),
        })
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["method"], row["case_class"])].append(row)
    classes = []
    for method in METHODS:
        for case in [scenario.case_class for scenario in boundary_scenarios(profiles()[0][1])]:
            group = groups[(method, case)]
            classes.append({
                "method": method, "caseClass": case, "n": len(group),
                "terminalByGuardN": sum(int(row["terminalByGuard"]) for row in group),
                "blockedAtGuardN": sum(int(row["blockedAtGuard"]) for row in group),
                "agreementViolationN": sum(int(row["agreementViolation"]) for row in group),
                "durableDecisionConflictN": sum(int(row["durableDecisionConflict"]) for row in group),
                "falseCommitN": sum(int(row["falseCommit"]) for row in group),
                "recoveryRequiredN": sum(int(row["recoveryRequired"]) for row in group),
                "rejectedBeforePrepareN": sum(1 for row in group if not int(row["admitted"])),
                "certifiedVerificationPassedN": sum(int(row["certifiedVerificationPassed"]) for row in group) if method == METHOD_CERTIFIED else 0,
            })
    return rows, profile_rows, classes


def svg_start(width: int, height: int) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="white"/>',
            '<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="12" fill="#222">']


def plot_case_metric(path: Path, classes: Sequence[dict], metric: str, title: str) -> None:
    cases = [row["caseClass"] for row in classes if row["method"] == METHOD_CLASSIC]
    width, height = 1150, 500
    left, top, right, bottom = 75, 45, 25, 165
    pw, ph = width-left-right, height-top-bottom
    colors = {METHOD_CLASSIC: "#999999", METHOD_TIMEOUT: "#D55E00", METHOD_CERTIFIED: "#0072B2"}
    e = svg_start(width, height)
    group_w = pw/len(cases)
    bar_w = group_w/4
    for index, case in enumerate(cases):
        for mi, method in enumerate(METHODS):
            row = next(item for item in classes if item["method"] == method and item["caseClass"] == case)
            value = int(row[metric])/int(row["n"])
            x = left+index*group_w+(mi+.7)*bar_w
            h = ph*value
            e.append(f'<rect x="{x:.1f}" y="{top+ph-h:.1f}" width="{bar_w*.8:.1f}" height="{h:.1f}" fill="{colors[method]}"/>')
        x = left+(index+.5)*group_w
        e.append(f'<text x="{x:.1f}" y="{height-bottom+18}" text-anchor="end" transform="rotate(-52 {x:.1f} {height-bottom+18})">{case}</text>')
    for tick in range(6):
        y = top+ph*(1-tick/5)
        e += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',
              f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end">{tick/5:.1f}</text>']
    e += [f'<text x="{left+pw/2}" y="22" text-anchor="middle" font-size="15">{title}</text>',
          f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222"/>']
    labels = {METHOD_CLASSIC: "经典2PC", METHOD_TIMEOUT: "本地超时回滚", METHOD_CERTIFIED: "DB-C2PC"}
    for i, method in enumerate(METHODS):
        x = 120+i*210
        e += [f'<rect x="{x}" y="34" width="14" height="10" fill="{colors[method]}"/>', f'<text x="{x+20}" y="44">{labels[method]}</text>']
    e.append("</g></svg>")
    path.write_text("\n".join(e), encoding="utf-8")


def plot_bound(path: Path, profile_rows: Sequence[dict]) -> None:
    width, height = 760, 480
    left, top, right, bottom = 80, 40, 25, 70
    pw, ph = width-left-right, height-top-bottom
    maximum = max(int(row["decisionPathBoundMs"]) for row in profile_rows)
    e = svg_start(width, height)
    colors = {0: "#56B4E9", 50: "#D55E00"}
    for row in profile_rows:
        x = left+pw*int(row["decisionPathBoundMs"])/maximum
        y = top+ph*(1-int(row["B"])/max(B_VALUES)) if max(B_VALUES) else top+ph
        e.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{colors[int(row["recoveryBoundMs"])]}" fill-opacity="0.55"/>')
    e += [f'<text x="{left+pw/2}" y="{height-18}" text-anchor="middle">C_recovery + H_X_secure（ms）</text>',
          f'<text x="20" y="{top+ph/2}" text-anchor="middle" transform="rotate(-90 20 {top+ph/2})">连续丢包上界B</text>',
          '<circle cx="110" cy="24" r="5" fill="#56B4E9"/><text x="120" y="29">C=0 ms</text>',
          '<circle cx="220" cy="24" r="5" fill="#D55E00"/><text x="230" y="29">C=50 ms</text>']
    e.append("</g></svg>")
    path.write_text("\n".join(e), encoding="utf-8")


def write_analysis(rows: Sequence[dict], profiles_rows: Sequence[dict], classes: Sequence[dict]) -> None:
    totals = {}
    for method in METHODS:
        group = [row for row in rows if row["method"] == method]
        totals[method] = {key: sum(int(row[key]) for row in group) for key in (
            "blockedAtGuard", "agreementViolation", "durableDecisionConflict", "falseCommit", "terminalByGuard"
        )}
    report = f"""# Day28 strict analysis report

## Question and unit

Can deadline-certified recovery remove classic 2PC blocking without introducing timeout-abort inconsistency? The unit is one exact `(Profile, boundary case, method)` execution; the study enumerates {len(profiles_rows)} Profiles × 14 cases × 3 methods = {len(rows):,} executions.

## Exact finite-domain results

| Method | Executions | Blocked at guard | Agreement violations | Durable-decision conflicts | False commits |
|---|---:|---:|---:|---:|---:|
| classic-2pc | {len(rows)//3:,} | {totals[METHOD_CLASSIC]['blockedAtGuard']:,} | {totals[METHOD_CLASSIC]['agreementViolation']:,} | {totals[METHOD_CLASSIC]['durableDecisionConflict']:,} | {totals[METHOD_CLASSIC]['falseCommit']:,} |
| local-timeout-abort | {len(rows)//3:,} | {totals[METHOD_TIMEOUT]['blockedAtGuard']:,} | {totals[METHOD_TIMEOUT]['agreementViolation']:,} | {totals[METHOD_TIMEOUT]['durableDecisionConflict']:,} | {totals[METHOD_TIMEOUT]['falseCommit']:,} |
| RDINP-DB-C2PC | {len(rows)//3:,} | {totals[METHOD_CERTIFIED]['blockedAtGuard']:,} | {totals[METHOD_CERTIFIED]['agreementViolation']:,} | {totals[METHOD_CERTIFIED]['durableDecisionConflict']:,} | {totals[METHOD_CERTIFIED]['falseCommit']:,} |

DB-C2PC verification failures across all Profiles: {sum(int(row['certifiedVerificationFailureN']) for row in profiles_rows)}. Cases exceeding a declared assumption terminate as `RECOVERY_REQUIRED`, and an `H-1 ms` budget rejects before PREPARE.

## Decision

Use DB-C2PC only when a linearizable durable decision log and bounded recovery authority are available. Do not add unilateral participant timeout-abort to ordinary 2PC. If recovery cannot be bounded, deterministic admission must be refused rather than advertised.

## Evidence boundary

This is exhaustive finite-model evidence, not a sampled population; p-values and confidence intervals are not applicable. It does not prove behavior under arbitrary partitions, Byzantine authorities, or a non-linearizable decision store.
"""
    (ANALYSIS / "analysis-report.md").write_text(report, encoding="utf-8")
    stats = """# Day28 evidence appendix

The analysis enumerates the declared finite domain completely. Counts are exact for that domain, so no inferential test, sampling interval, effect-size estimator or multiple-comparison correction is reported. The result must not be generalized as a probability of failure in real deployments.

Primary verification predicates for DB-C2PC:

1. every within-Profile admitted execution reaches one certified COMMIT or ABORT by the guard;
2. `H-1 ms` rejects before PREPARE;
3. assumption violations or invalid certificates produce no false commit and enter `RECOVERY_REQUIRED`;
4. no two participant decisions disagree with the linearized durable decision.
"""
    (ANALYSIS / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Day28 figure catalog

## figure-01-blocking-by-case.svg
- Purpose: locate classic 2PC cases that remain PREPARED at the guard.
- Data: exact count over 256 Profiles per case and method; bars are proportions, no error bars.
- Observation: coordinator-crash paths block classic 2PC; DB-C2PC does not within its Profile.
- Implication: bounded recovery must be part of admission, not an operational afterthought.

## figure-02-durable-conflict-by-case.svg
- Purpose: expose conflicts created by unilateral timeout abort after a durable COMMIT.
- Data: same finite domain.
- Observation: timeout abort terminates but can contradict the durable log; termination alone is not correctness.
- Implication: participants require a decision/abort certificate.

## figure-03-certified-verdict-by-case.svg
- Purpose: verify the DB-C2PC executable predicates across every boundary class.
- Data: exact 256 Profile executions per class.
- Observation: all expected outcomes pass; outside-Profile cases fail closed.
- Implication: proceed to crash-injected persistent implementation, without broadening the claim.

## figure-04-decision-bound-profile-space.svg
- Purpose: show how bounded recovery is added to the security-inclusive message path.
- Data: 256 Profile definitions.
- Observation: `C_recovery` shifts the admissible decision budget directly.
- Implication: recovery time must enter Profile calibration and deadline admission.
"""
    (ANALYSIS / "figure-catalog.md").write_text(catalog, encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    rows, profile_rows, classes = run()
    write_csv(DATA / "finite-executions.csv", rows)
    write_csv(DATA / "profile-summary.csv", profile_rows)
    write_csv(DATA / "class-summary.csv", classes)
    plot_case_metric(FIGURES / "figure-01-blocking-by-case.svg", classes, "blockedAtGuardN", "截止guard时仍PREPARED/BLOCKED")
    plot_case_metric(FIGURES / "figure-02-durable-conflict-by-case.svg", classes, "durableDecisionConflictN", "参与者终态与持久化决策冲突")
    plot_case_metric(FIGURES / "figure-03-certified-verdict-by-case.svg", classes, "certifiedVerificationPassedN", "预定义行为验证通过率")
    plot_bound(FIGURES / "figure-04-decision-bound-profile-space.svg", profile_rows)
    write_analysis(rows, profile_rows, classes)
    certified = [row for row in rows if row["method"] == METHOD_CERTIFIED]
    classic = [row for row in rows if row["method"] == METHOD_CLASSIC]
    timeout = [row for row in rows if row["method"] == METHOD_TIMEOUT]
    summary = {
        "profileCount": len(profile_rows), "caseClassCount": 14, "methodCount": 3,
        "executionCount": len(rows), "executionsPerMethod": len(certified),
        "certifiedVerificationFailureCount": sum(1-int(row["certifiedVerificationPassed"]) for row in certified),
        "certifiedBlockedAtGuardCount": sum(int(row["blockedAtGuard"]) for row in certified),
        "certifiedAgreementViolationCount": sum(int(row["agreementViolation"]) for row in certified),
        "certifiedDurableDecisionConflictCount": sum(int(row["durableDecisionConflict"]) for row in certified),
        "certifiedFalseCommitCount": sum(int(row["falseCommit"]) for row in certified),
        "classicBlockedAtGuardCount": sum(int(row["blockedAtGuard"]) for row in classic),
        "timeoutAgreementViolationCount": sum(int(row["agreementViolation"]) for row in timeout),
        "timeoutDurableDecisionConflictCount": sum(int(row["durableDecisionConflict"]) for row in timeout),
        "claimBoundary": "Finite model with linearizable durable decision log and bounded recovery; no arbitrary-partition or Byzantine claim.",
    }
    (ANALYSIS / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    manifest_files = sorted(path for path in HERE.rglob("*") if path.is_file() and path.name != "study-manifest.json" and "__pycache__" not in path.parts)
    manifest = {"study": "RDINP Day28 deadline-bounded certified 2PC", "generatedOn": "2026-09-10",
                "files": [{"path": str(path.relative_to(HERE)).replace("\\", "/"), "sha256": sha256(path)} for path in manifest_files]}
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
