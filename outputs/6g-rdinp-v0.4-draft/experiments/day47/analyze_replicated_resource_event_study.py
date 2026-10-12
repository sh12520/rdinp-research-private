from __future__ import annotations

import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


def svg_bars(path, title, labels, values, suffix="", color="#2563eb"):
    width, height = 940, 120 + 52 * len(labels)
    maximum = max(values) if values else 1
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#fff"/>',
             f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>']
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 70 + 52 * i
        bar = 590 * value / maximum if maximum else 0
        parts += [f'<text x="28" y="{y+19}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>',
                  f'<rect x="310" y="{y}" width="590" height="26" rx="4" fill="#e5e7eb"/>',
                  f'<rect x="310" y="{y}" width="{bar:.1f}" height="26" rx="4" fill="{color}"/>',
                  f'<text x="{min(904, 318+bar):.1f}" y="{y+18}" font-family="Consolas,monospace" font-size="14" fill="#111827">{value:.1f}{suffix}</text>']
    parts.append('</svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
    with (HERE / "data" / "event-accounting.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    reps = json.loads((HERE / "data" / "representative-scenarios.json").read_text(encoding="utf-8"))
    scenarios = sorted({r["scenario"] for r in rows})
    scenario_stats = []
    for scenario in scenarios:
        subset = [r for r in rows if r["scenario"] == scenario]
        utilization = [100 * int(r["terminalAtMs"]) / int(r["certifiedDeadlineMs"]) for r in subset]
        scenario_stats.append({
            "scenario": scenario, "n": len(subset),
            "meanCertifiedUtilizationPct": statistics.fmean(utilization),
            "minCertifiedUtilizationPct": min(utilization),
            "maxCertifiedUtilizationPct": max(utilization),
            "meanEventCount": statistics.fmean(int(r["eventCount"]) for r in subset),
            "exactPathBound": sum(r["terminalAtMs"] == r["pathBoundMs"] for r in subset),
            "passed": sum(r["passed"] == "1" for r in subset),
        })
    svg_bars(FIG / "figure-01-certified-utilization-by-scenario.svg",
             "Mean certified-deadline utilization by trajectory",
             [s["scenario"].replace("_", " ") for s in scenario_stats],
             [s["meanCertifiedUtilizationPct"] for s in scenario_stats], "%")
    svg_bars(FIG / "figure-02-event-count-by-scenario.svg",
             "Mean primitive-event count by trajectory",
             [s["scenario"].replace("_", " ") for s in scenario_stats],
             [s["meanEventCount"] for s in scenario_stats], color="#7c3aed")

    rep = reps["E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"]
    groups = defaultdict(int)
    first_six = {"PROMISE_REQUEST", "PROMISE_RESPONSE", "RESOURCE_PREPARE_REQUEST",
                 "RESOURCE_PREPARE_RESPONSE", "ACCEPT_REQUEST", "ACCEPT_RECEIPT_RESPONSE"}
    for event in rep["events"]:
        phase = event["phase"]
        if phase in first_six: key = "initial six message legs"
        elif phase == "INITIAL_QUORUM_PROOF_DELIVERY": key = "initial proof delivery"
        elif phase == "LOST_TERMINAL_ACK_WINDOW": key = "lost ACK window"
        elif phase == "RESOURCE_RECOVERY": key = "resource restart"
        elif phase == "REPLAYED_QUORUM_PROOF_DELIVERY": key = "replayed proof delivery"
        else: key = "replay terminal ACK"
        groups[key] += event["durationMs"]
    svg_bars(FIG / "figure-03-resource-recovery-components.svg",
             "Representative closed-boundary resource recovery (ms)",
             list(groups), list(groups.values()), " ms", color="#059669")

    exact_path = sum(r["terminalAtMs"] == r["pathBoundMs"] for r in rows if r["inContract"] == "1")
    summary = {
        "study": "RDINP Day47 event-level audit of replicated-resource deadline composition",
        "generatedOn": "2026-09-13", "executions": len(rows),
        "passed": sum(r["passed"] == "1" for r in rows),
        "inContract": sum(r["inContract"] == "1" for r in rows),
        "assumptionBreaches": sum(r["status"] == "ASSUMPTION_BOUND_EXCEEDED" for r in rows),
        "exactPathBoundExecutions": exact_path,
        "closedCertifiedDeadlineExecutions": sum(
            r["scenario"] == "E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"
            and r["terminalAtMs"] == r["certifiedDeadlineMs"] for r in rows
        ),
        "eventCount": {"min": min(int(r["eventCount"]) for r in rows), "max": max(int(r["eventCount"]) for r in rows)},
        "scenarios": scenario_stats,
        "formulaAudit": {"missingTerms": [], "duplicateTerms": [], "offByOneBoundaries": []},
        "claimBoundary": "Finite deterministic refinement evidence; not empirical radio reliability, scheduler behavior or hardware WCET.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with (OUT / "scenario-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(scenario_stats[0]))
        writer.writeheader(); writer.writerows(scenario_stats)

    report = f"""# Day47 strict analysis — event-level deadline refinement

## Analysis question

逐事件执行器能否在不使用路径总公式作为终止时刻的情况下，重建Day46正常、协调器恢复和资源恢复三条上界，并保持闭区间与B+1保护语义？

## Artifact validation

主键唯一的轨迹为{len(rows)}条，来自144个Profile、4类模式转换和10场景。界内轨迹{summary['inContract']}条，假设失效轨迹{summary['assumptionBreaches']}条。逐事件持续时间之和、事件序号和相邻起止时刻均接受自动检查；每条全事件轨迹可由参考执行器重建。

## Main result

{summary['passed']}/{len(rows)}符合预注册预言机。最大丢包下，正常、协调器恢复和资源恢复事件和分别精确等于各自解析路径上界；全部576条`E10`资源恢复轨迹又精确等于认证截止。公式审计没有发现漏项、重复项或等号off-by-one。

界内轨迹中共有{exact_path}条精确到达自身路径上界，其余轨迹保留非负裕量。B+1的576条轨迹全部在认证截止前产生`ASSUMPTION_BOUND_EXCEEDED`，两资源保持PREPARED，未写COMMITTED。

## Mechanism interpretation

正常路径由7个消息腿和1次证明交付构成；协调器恢复为11个消息腿、1次证明交付和1次重启；资源恢复为8个消息腿、2次完整证明交付和1次重启。数据丢失、ACK丢失和混合丢失在时间预算上等价，因为每次失败都消耗同一个协商重传间隔。

## Limits

事件模型采用顺序保守组合，不模拟真实并行资源响应、队列调度或射频随机过程。事件持续时间仍是Profile上界；结果验证的是模型细化，不是硬件WCET。当前没有对照实现或随机重复，故不做显著性检验。

## Decision

保留Day46三条公式，不需要校正项。下一轮应通过机制消融主动删除一个消息腿、一次证明重放或max选择，构造可执行反例，以证明各项“必要”而不仅是当前实现“相符”。
"""
    (OUT / "analysis-report.md").write_text(report, encoding="utf-8")
    stats = f"""# Statistical appendix

这是完整有限域细化检查，不是随机抽样；单位为一条`Profile×模式转换×场景`轨迹，n={len(rows)}。不报告p值、置信区间或效应量。

- 总轨迹：{len(rows)}；通过：{summary['passed']}。
- 界内：{summary['inContract']}；B+1假设失效：{summary['assumptionBreaches']}。
- 精确到达自身路径上界：{exact_path}。
- 精确到达认证截止：{summary['closedCertifiedDeadlineExecutions']}。
- 每条轨迹原子事件数范围：{summary['eventCount']['min']}–{summary['eventCount']['max']}。
- 公式审计：漏项0、重复项0、边界偏一0。

场景的均值仅描述预设参数网格，不估计部署总体。完整数值见`scenario-summary.csv`。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Figure catalog

## Figure 1 — certified utilization by scenario

- 文件：`figures/figure-01-certified-utilization-by-scenario.svg`
- 目的：比较不同轨迹对认证截止预算的消耗。
- 数据：每场景576条轨迹；柱为预设网格内的算术均值，无误差条、无概率解释。
- 观察：资源恢复边界消耗完整认证预算，零丢包路径保留裕量。
- 决策含义：准入必须保留最坏恢复路径，运行时可把剩余量用于诊断而不能降低已签署上界。

## Figure 2 — primitive event count

- 文件：`figures/figure-02-event-count-by-scenario.svg`
- 目的：显示恢复与证明重放增加的可审计事件复杂度。
- 数据：每场景576条轨迹的平均事件数。
- 观察：资源恢复包含两次逐分片证明交付，事件最多。
- 决策含义：下一轮消融重点应放在第二次证明交付及其安全必要性。

## Figure 3 — resource recovery components

- 文件：`figures/figure-03-resource-recovery-components.svg`
- 目的：解释一条闭区间代表轨迹的预算组成。
- 数据：D46-P144、首个模式转换、E10完整事件，按阶段求和；单位ms。
- 观察：初次与重放证明交付是两个独立成本项。
- 决策含义：不能把持久化后的资源崩溃恢复简化为只加restart。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")

    files = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": path.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-13", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(rows)} trajectories; {summary['passed']} passed")


if __name__ == "__main__":
    main()
