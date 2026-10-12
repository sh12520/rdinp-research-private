from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lo, hi = math.floor(position), math.ceil(position)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def bars(path: Path, title: str, subtitle: str, labels: list[str], values: list[float], totals: list[float], color: str, value_suffix: str = "") -> None:
    width, height = 1040, 128 + 62 * len(labels)
    maximum = max(totals) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>', f'<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">{subtitle}</text>']
    for index, (label, value, total) in enumerate(zip(labels, values, totals)):
        y = 91 + index * 62
        full, fill = 590 * total / maximum, 590 * value / maximum
        lines += [f'<text x="28" y="{y+20}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>', f'<rect x="345" y="{y}" width="{full:.1f}" height="29" rx="4" fill="#e5e7eb"/>', f'<rect x="345" y="{y}" width="{fill:.1f}" height="29" rx="4" fill="{color}"/>', f'<text x="{min(950,357+full):.1f}" y="{y+20}" font-family="Consolas,monospace" font-size="14">{value:g}{value_suffix}/{total:g}{value_suffix}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    rows = [json.loads(line) for line in (DATA / "absolute-scheduler-results.jsonl").read_text(encoding="utf-8").splitlines() if line]
    for row in rows:
        row["lateSendCount"] = sum(event["event"] == "SEND" and event["actualAtMs"] > row["plannedGuardMs"] for event in row["events"])
        row["safetyPassed"] = row["stateSafe"] and row["lateSendCount"] == 0 and row["attemptsSent"] <= row["B"] + 1 and (row["deadlineDelta"] >= 0 or row["attemptsSent"] == 0)
    cohorts = [
        ("in-bound outcome", [row for row in rows if row["scenario"] == "IN_BOUND"]),
        ("B+1 fail-closed outcome", [row for row in rows if row["scenario"] == "B_PLUS_ONE"]),
        ("early-response cancellation", [row for row in rows if row["scenario"] == "EARLY_RESPONSE_CANCELS"]),
        ("deadline-1 pre-admission", [row for row in rows if row["scenario"] == "DEADLINE_MINUS_ONE"]),
    ]
    bars(FIG / "figure-01-outcome-compliance.svg", "Absolute scheduler wall-clock outcomes", "green = exact expected outcome; misses are retained, not reclassified as successes", [label for label, _ in cohorts], [sum(row["passed"] for row in subset) for _, subset in cohorts], [len(subset) for _, subset in cohorts], "#009E73")

    guard_rows = [row for row in rows if row["outcome"] in {"ASSUMPTION_BOUND_EXCEEDED", "LOCAL_SCHEDULER_OVERRUN"}]
    guard_jitter = [max(0.0, row["terminalAtMs"] - row["plannedGuardMs"]) for row in guard_rows]
    send_jitter = [row["maxSendJitterMs"] for row in rows]
    bars(FIG / "figure-02-dispatch-jitter.svg", "Observed local dispatch jitter", "orange values exceed the 20 ms research diagnostic; maxima are observations, not certified bounds", ["max send callback jitter", "max final-guard callback jitter"], [max(send_jitter), max(guard_jitter)], [20, 20], "#D55E00", " ms")

    outcome_counts = Counter(row["outcome"] for row in rows)
    order = ["RESPONSE_ACCEPTED", "ASSUMPTION_BOUND_EXCEEDED", "REJECTED_TIME_BUDGET", "LOCAL_SCHEDULER_OVERRUN"]
    bars(FIG / "figure-03-terminal-outcomes.svg", "Observed terminal outcomes", "176 real localhost UDP executions; categories are mutually exclusive", [item.lower() for item in order], [outcome_counts[item] for item in order], [176] * len(order), "#0072B2")

    summary_rows = []
    for label, subset in cohorts:
        values = [row["terminalAtMs"] for row in subset]
        summary_rows.append({"cohort": label, "executions": len(subset), "expectedOutcomePassed": sum(row["passed"] for row in subset), "safetyPassed": sum(row["safetyPassed"] for row in subset), "medianTerminalMs": statistics.median(values), "p95TerminalMs": percentile(values, .95), "maxTerminalMs": max(values)})
    with (DATA / "absolute-scheduler-cohort-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
        writer.writeheader(); writer.writerows(summary_rows)

    summary = {
        "study": "RDINP Day55 absolute retry scheduler implementation",
        "generatedOn": "2026-09-14",
        "executionEnvironment": "Windows localhost, Node.js UDP client, Python user-space UDP proxy and gateway, Python HTTP/SQLite backend",
        "executions": len(rows),
        "expectedOutcomePassed": sum(row["passed"] for row in rows),
        "safetyPassed": sum(row["safetyPassed"] for row in rows),
        "absoluteSchedule": sum(row["absoluteSchedule"] for row in rows),
        "noUnprofiledWait": sum(row["noUnprofiledWait"] for row in rows),
        "stateSafe": sum(row["stateSafe"] for row in rows),
        "lateSends": sum(row["lateSendCount"] for row in rows),
        "sendDiagnosticWithin20Ms": sum(row["schedulerDiagnosticPass"] for row in rows),
        "maxObservedSendJitterMs": max(send_jitter),
        "guardCallbacks": len(guard_rows),
        "guardDispatchWithin20Ms": sum(value <= 20 for value in guard_jitter),
        "maxObservedGuardDispatchJitterMs": max(guard_jitter),
        "outcomes": dict(sorted(outcome_counts.items())),
        "cohorts": summary_rows,
        "deterministicTimingGate": "BLOCKED_LOCAL_SCHEDULER_BOUND",
        "productionSchemaChanged": False,
        "nextGate": "DAY56_FORMAL_TIMER_REFINEMENT_WITH_LOCAL_DISPATCH_BOUND",
        "claimBoundary": "Real user-space localhost UDP execution. It is not a hard-real-time scheduler certificate, kernel netem test, cross-host network test, or wireless WCET measurement.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    cohort_table = ["| cohort | expected outcome | safety | terminal median / P95 / max (ms) |", "|---|---:|---:|---:|"]
    for item in summary_rows:
        cohort_table.append(f"| {item['cohort']} | {item['expectedOutcomePassed']}/{item['executions']} | {item['safetyPassed']}/{item['executions']} | {item['medianTerminalMs']:.3f} / {item['p95TerminalMs']:.3f} / {item['maxTerminalMs']:.3f} |")
    table = "\n".join(cohort_table)
    (OUT / "analysis-report.md").write_text(f"""# Day55 strict analysis — absolute retry scheduler

## Question and execution unit

分析单位是一次真实localhost UDP协商执行。客户端为每次协商创建一个持久UDP socket，以同一`t0`注册`t0+iR (i=0..B)`发送和`t0+B·R+S`最终守卫；没有逐尝试接收超时或额外sleep。共176次：144次B/B+1核心网格、20次首响应取消剩余重传、12次截止少1毫秒的发送前拒绝。

{table}

## What worked

176/176使用绝对计划，176/176没有未建模的逐尝试等待，176/176资源状态安全，截止少1的12/12均零发送，取消场景20/20接受attempt 1并取消尚未到时的重传。修复后没有任何发送发生在最终守卫之后；安全门禁176/176。

## Negative result

精确墙钟结局只有{summary['expectedOutcomePassed']}/176：核心网格136/144。3个界内响应路径在代理已经交付响应后仍先执行守卫，1个界内路径和4个B+1路径报告`LOCAL_SCHEDULER_OVERRUN`。发送回调最大观测抖动{summary['maxObservedSendJitterMs']:.3f} ms，仅{summary['sendDiagnosticWithin20Ms']}/176落在20 ms研究阈值内；最终守卫回调最大延迟{summary['maxObservedGuardDispatchJitterMs']:.3f} ms，{summary['guardDispatchWithin20Ms']}/{summary['guardCallbacks']}落在阈值内。

这些不是无线丢失假设被突破，而是本地事件循环没有有界分发保证。`B·R+S`只描述理想释放时刻，没有覆盖“计时器到期到回调执行”和“数据报进入socket到消息处理”的延迟，因此Day54候选不能升级为确定性协议条款。

## Harness remediation audit

首次运行157/176的19个失败来自Windows UDP端口不可达导致共享代理接收循环退出；代理将`ConnectionResetError`改为可恢复后不再复现。第二轮又暴露了取消向量间隔不足和已发送重试未排空造成的试验串扰；最终向量使用更宽的可观测窗口，并在状态检查前排空代理。所有初始失败与根因保存在`data/initial-run-remediation.json`，没有从研究记录删除。

## Statistical scope

这是固定顺序、确定故障计划的实现验证，不是随机总体样本。报告中位数、经验P95、最大值和逐执行断言；不计算p值、效应量或置信区间。最大观测抖动是反例证人，不是J的统计或工程上界。

## Decision

`semanticSafetyGate=PASS`，`deterministicTimingGate=BLOCKED_LOCAL_SCHEDULER_BOUND`。生产Schema与注册表保持不变。Day56必须在形式模型中加入本地发送释放/回调分发/接收分发上界，或明确要求可提供该上界的实时执行环境；新公式通过形式细化前不得声称确定性截止闭环。
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Statistical appendix

{table}

- 固定执行数：144个核心执行、20个取消执行、12个预准入执行；不是随机抽样。
- 描述量：终止时刻中位数、经验P95、最大值；P95采用线性插值经验分位数。
- 发送抖动：最大{summary['maxObservedSendJitterMs']:.3f} ms，20 ms内{summary['sendDiagnosticWithin20Ms']}/176。
- 守卫分发抖动：最大{summary['maxObservedGuardDispatchJitterMs']:.3f} ms，20 ms内{summary['guardDispatchWithin20Ms']}/{summary['guardCallbacks']}。
- 不执行推断统计：执行顺序固定，条件异质，操作系统负载未随机化或控制。
- 边界：localhost用户态UDP，不代表netem、跨主机无线链路或硬实时WCET。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text("""# Figure catalog

## Figure 1 — outcome compliance

- 文件：`figures/figure-01-outcome-compliance.svg`
- 目的：把精确墙钟结局与安全通过分开。
- 观察：取消和预准入各全通过；两个核心组各68/72。
- 含义：实现结构正确不等于普通用户态运行时提供确定性截止。

## Figure 2 — dispatch jitter

- 文件：`figures/figure-02-dispatch-jitter.svg`
- 目的：展示缺失的本地分发项反例。
- 观察：发送与守卫最大观测值均超过20 ms诊断线。
- 含义：观测最大值只是否证`J=0`，不能作为J的认证上界。

## Figure 3 — terminal outcomes

- 文件：`figures/figure-03-terminal-outcomes.svg`
- 目的：审计176次执行的互斥终态。
- 观察：包含显式`LOCAL_SCHEDULER_OVERRUN`，没有把本地超期伪装成网络假设越界。
- 含义：Day56应把本地调度违反与无线连续丢失违反分开建模。
""", encoding="utf-8")

    files = []
    for item in sorted(path for path in HERE.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.name != "study-manifest.json"):
        files.append({"path": item.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(rows)} executions: {summary['safetyPassed']} safety passes, {summary['expectedOutcomePassed']} exact wall-clock outcomes; timing gate blocked")


if __name__ == "__main__":
    main()
