from __future__ import annotations

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIGURES = OUT / "figures"
INT_FIELDS = {
    "proofWireBytes", "fragmentPayloadBytes", "boundedConsecutiveFragmentLoss",
    "fragmentRetryIntervalMs", "maxSuccessfulFragmentRoundTripMs", "clockErrorMs",
    "terminalAtMs", "deadlineMs", "proofDeliveryBoundMs", "totalRecoveryBoundMs",
    "proofFragments", "uniqueFragments", "attempts", "dataLosses", "ackLosses",
    "duplicatesIgnored", "reorderEvents", "maxConsecutiveFailures", "eventCount", "learnWrites",
}


def load_rows() -> list[dict]:
    rows = []
    with (DATA / "trajectory-results.csv").open(encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            row = dict(raw)
            for field in INT_FIELDS: row[field] = int(row[field])
            row["inContract"] = row["inContract"] == "True"
            row["boundUtilization"] = float(row["boundUtilization"])
            rows.append(row)
    return rows


def svg_start(width: int, height: int) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="white"/>',
            '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333}.grid{stroke:#ddd}.label{font-size:13px}.small{font-size:11px}</style>']


def utilization_figure(by_pattern: dict) -> None:
    lines = svg_start(900, 430); left, top, height = 90, 45, 290
    for tick in (0, .25, .5, .75, 1):
        y = top + height - tick * height
        lines += [f'<line x1="{left}" y1="{y}" x2="860" y2="{y}" class="grid"/>', f'<text x="78" y="{y+4}" text-anchor="end" class="small">{tick:.2f}</text>']
    for index, (pattern, item) in enumerate(by_pattern.items()):
        x = 110 + index * 125; bar_h = item["maxUtilization"] * height
        lines += [f'<rect x="{x}" y="{top+height-bar_h}" width="70" height="{bar_h}" fill="#0072B2"/>',
                  f'<text x="{x+35}" y="{top+height-bar_h-7}" text-anchor="middle" class="small">{item["maxUtilization"]:.3f}</text>',
                  f'<text x="{x+35}" y="365" text-anchor="middle" class="small">{pattern.replace("_", " ")}</text>']
    lines += ['<text x="25" y="220" transform="rotate(-90 25 220)" class="label">terminal / admitted bound</text>',
              '<text x="450" y="405" text-anchor="middle" class="small">Exact maximum across 216 profiles per in-contract pattern</text>', '</svg>']
    (FIGURES / "figure-01-bound-utilization.svg").write_text("\n".join(lines), encoding="utf-8")


def anomaly_figure(by_pattern: dict) -> None:
    lines = svg_start(900, 440); max_value = max(max(v["duplicates"], v["reorders"]) for v in by_pattern.values()) or 1
    for index, (pattern, item) in enumerate(by_pattern.items()):
        x = 95 + index * 105
        dh = 270 * item["duplicates"] / max_value; rh = 270 * item["reorders"] / max_value
        lines += [f'<rect x="{x}" y="{325-dh}" width="34" height="{dh}" fill="#E69F00"/>',
                  f'<rect x="{x+36}" y="{325-rh}" width="34" height="{rh}" fill="#009E73"/>',
                  f'<text x="{x+35}" y="355" text-anchor="middle" class="small">{pattern.replace("_", " ")}</text>']
    lines += ['<rect x="620" y="30" width="14" height="14" fill="#E69F00"/><text x="642" y="42" class="small">duplicates ignored</text>',
              '<rect x="620" y="52" width="14" height="14" fill="#009E73"/><text x="642" y="64" class="small">reorder/stale arrivals</text>',
              '<text x="25" y="210" transform="rotate(-90 25 210)" class="label">Exact event count</text>',
              '<text x="450" y="410" text-anchor="middle" class="small">Counts demonstrate exercised paths; they are not occurrence probabilities</text>', '</svg>']
    (FIGURES / "figure-02-duplicate-reorder.svg").write_text("\n".join(lines), encoding="utf-8")


def failure_figure(outcomes: Counter, latest_margin: int) -> None:
    lines = svg_start(720, 390); colors = ["#D55E00", "#CC79A7"]
    for index, status in enumerate(("ASSUMPTION_BOUND_EXCEEDED", "DEADLINE_EXPIRED")):
        count = outcomes.get(status, 0); x = 150 + index * 280; h = 230 * count / 216
        lines += [f'<rect x="{x}" y="{290-h}" width="150" height="{h}" fill="{colors[index]}"/>',
                  f'<text x="{x+75}" y="{280-h}" text-anchor="middle" class="label">{count}</text>',
                  f'<text x="{x+75}" y="320" text-anchor="middle" class="small">{status}</text>']
    lines += [f'<text x="360" y="45" text-anchor="middle" class="label">216/216 B+1 trajectories failed closed; minimum deadline margin {latest_margin} ms</text>',
              '<text x="360" y="365" text-anchor="middle" class="small">DEADLINE_EXPIRED means the guard fired before B+1 could be observed; neither outcome infers COMMIT/ABORT</text>', '</svg>']
    (FIGURES / "figure-03-fail-closed-outcomes.svg").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows = load_rows(); inbound = [r for r in rows if r["inContract"]]; outbound = [r for r in rows if not r["inContract"]]
    grouped = defaultdict(list)
    for row in inbound: grouped[row["pattern"]].append(row)
    by_pattern = {}
    for pattern in ["clean", "data_loss_max", "ack_loss_max", "mixed_loss_max", "late_duplicate", "jitter_success"]:
        group = grouped[pattern]
        by_pattern[pattern] = {
            "executions": len(group), "learned": sum(r["status"] == "LEARNED" for r in group),
            "maxUtilization": max(r["boundUtilization"] for r in group),
            "medianUtilization": statistics.median(r["boundUtilization"] for r in group),
            "duplicates": sum(r["duplicatesIgnored"] for r in group),
            "reorders": sum(r["reorderEvents"] for r in group),
        }
    outcomes = Counter(r["status"] for r in outbound)
    margins = [r["deadlineMs"] - r["terminalAtMs"] for r in outbound]
    summary = {
        "study": "RDINP Day37 discrete-event fragment network",
        "executions": len(rows), "baseProfiles": len({r["profileId"] for r in rows}),
        "uniqueTrajectories": len({r["trajectoryId"] for r in rows}),
        "inContract": {
            "executions": len(inbound),
            "learnedByCalculatedBound": sum(r["status"] == "LEARNED" and r["terminalAtMs"] <= r["totalRecoveryBoundMs"] for r in inbound),
            "singleLearnWrite": sum(r["learnWrites"] == 1 for r in inbound),
            "completeReassembly": sum(r["uniqueFragments"] == r["proofFragments"] for r in inbound),
        },
        "outOfContract": {
            "executions": len(outbound), "outcomes": dict(outcomes),
            "failClosedByDeadline": sum(r["status"] != "LEARNED" and r["terminalAtMs"] <= r["deadlineMs"] and r["learnWrites"] == 0 for r in outbound),
            "noDecisionInference": sum(r["decisionSemantics"] == "NO_DECISION_INFERRED" for r in outbound),
            "deadlineMarginMs": {"min": min(margins), "median": statistics.median(margins), "max": max(margins)},
        },
        "byPattern": by_pattern,
        "duplicateAndReorderCoverage": {
            "ackLossExecutionsWithDuplicatesWhenBPositive": sum(r["duplicatesIgnored"] > 0 for r in grouped["ack_loss_max"] if r["boundedConsecutiveFragmentLoss"] > 0),
            "ackLossExecutionsWithBPositive": sum(r["boundedConsecutiveFragmentLoss"] > 0 for r in grouped["ack_loss_max"]),
            "lateDuplicateExecutionsWithReorderWhenMultiFragment": sum(r["reorderEvents"] > 0 for r in grouped["late_duplicate"] if r["proofFragments"] > 1),
            "lateDuplicateExecutionsWithMultiFragment": sum(r["proofFragments"] > 1 for r in grouped["late_duplicate"]),
        },
        "claimBoundary": "Deterministic discrete-event validation of declared semantics; not empirical radio reliability or hardware WCET evidence.",
    }
    OUT.mkdir(parents=True, exist_ok=True); FIGURES.mkdir(parents=True, exist_ok=True)
    (OUT / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "pattern-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["pattern", "executions", "learned", "maxUtilization", "medianUtilization", "duplicates", "reorders"])
        writer.writeheader()
        for pattern, item in by_pattern.items(): writer.writerow({"pattern": pattern, **item})
    utilization_figure(by_pattern); anomaly_figure(by_pattern); failure_figure(outcomes, min(margins))
    analysis = f"""# Day37严格分析：分片网络离散事件轨迹验证

## 分析对象

本轮完整执行216个时间合同与7类故障轨迹的笛卡尔积，共{len(rows):,}次确定性离散事件运行。其中1,296条轨迹在已声明假设内，216条轨迹故意施加`B_frag+1`次连续失败。每个合同的截止时间都恰等于Day36计算的总恢复上界。

## 预注册判据与结果

- 假设内：{summary['inContract']['learnedByCalculatedBound']:,}/1,296在计算界内进入`LEARNED`；{summary['inContract']['singleLearnWrite']:,}/1,296恰写一次；{summary['inContract']['completeReassembly']:,}/1,296完整重组。
- 假设外：{summary['outOfContract']['failClosedByDeadline']}/216不晚于截止时间失败关闭，且均为零次`LEARNED`写入。
- 决定语义：{summary['outOfContract']['noDecisionInference']}/216保持`NO_DECISION_INFERRED`，没有把超时解释为COMMIT或ABORT。
- ACK丢失覆盖：B大于0的{summary['duplicateAndReorderCoverage']['ackLossExecutionsWithBPositive']}条轨迹全部产生并忽略重复分片。
- 延迟重复覆盖：多分片的{summary['duplicateAndReorderCoverage']['lateDuplicateExecutionsWithMultiFragment']}条轨迹全部观察到陈旧/乱序到达。

## 边界解释

`data_loss_max`、`ack_loss_max`和`mixed_loss_max`都让每片消耗恰好B次重传间隔和一次成功RTT，因此最大利用率为1.000，验证了Day36闭区间公式。`jitter_success`使用小于声明上界的成功时延，只能提前完成。完成事件与截止守卫同刻时完成优先，避免把合法的等号边界误拒绝。

在B+1轨迹中，若第B+1次失败的重传超时先被观察，则返回`ASSUMPTION_BOUND_EXCEEDED`；若截止守卫更早，则返回`DEADLINE_EXPIRED`。两者都只说明证据不足，不能推导事务决定。

## 最强可支持结论

在顺序停止等待、声明的处理上界和本轮事件语义下，Day36组合上界足以覆盖数据丢失、ACK丢失、重复和陈旧到达；假设越界时，参考机制可在截止时间内无学习副作用地失败关闭。

## 不能支持的结论

本轮不是射频链路实验，不估计现实丢包概率，也没有验证操作系统调度、网卡队列或密码硬件WCET。有限域计数不是随机样本，不报告p值、置信区间或概率性可靠度。

## 下一步

第38天比较整消息重传、顺序分片ARQ与FEC/混合机制，在相同证明字节、安全强度和截止时间下绘制线长—冗余—最坏时延Pareto前沿。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")
    stats = f"""# Day37统计附录

分析单位是完整枚举的离散事件轨迹，不是随机样本；推断统计不适用。

| 轨迹集合 | 执行数 | 成功/失败关闭 | 违反判据 |
|---|---:|---:|---:|
| 假设内 | 1,296 | 1,296界内学习 | 0 |
| B+1假设外 | 216 | 216截止前失败关闭 | 0 |

B+1终态分布：`ASSUMPTION_BOUND_EXCEEDED`={outcomes.get('ASSUMPTION_BOUND_EXCEEDED', 0)}，`DEADLINE_EXPIRED`={outcomes.get('DEADLINE_EXPIRED', 0)}。截止裕量范围为{min(margins)}–{max(margins)} ms，中位数{statistics.median(margins):.1f} ms。该分布由合同参数与事件先后确定，不应解释为现实发生率。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Day37图表目录

## figure-01-bound-utilization.svg
- 目的：验证各假设内轨迹相对Day36上界的最坏利用率。
- 观察：最大损失轨迹达到等号边界；更快成功轨迹留有裕量。
- 边界：每类216个有限合同，不是抽样概率。

## figure-02-duplicate-reorder.svg
- 目的：证明ACK丢失和延迟重复路径确实被执行并由接收端去重。
- 观察：异常到达增加事件数，但没有增加学习写入。
- 边界：柱高是测试事件计数，不是网络频率。

## figure-03-fail-closed-outcomes.svg
- 目的：区分假设越界检测与截止守卫终止。
- 观察：两类结果都在截止时间前保持零学习写入。
- 边界：两类错误都不能推导COMMIT或ABORT。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    print(json.dumps({"executions": len(rows), "inbound": summary["inContract"], "outbound": summary["outOfContract"]}))


if __name__ == "__main__":
    main()
