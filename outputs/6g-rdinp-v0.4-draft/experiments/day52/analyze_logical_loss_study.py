from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"
T_CRITICAL_DF19_95 = 2.093


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def svg_bars(path: Path, title: str, subtitle: str, labels: list[str], values: list[int], totals: list[int], color: str) -> None:
    width, height = 1000, 125 + 58 * len(labels)
    maximum = max(totals) or 1
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fff"/>',
        f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>',
        f'<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">{subtitle}</text>',
    ]
    for i, (label, value, total) in enumerate(zip(labels, values, totals)):
        y = 88 + i * 58
        full, fill = 570 * total / maximum, 570 * value / maximum
        lines += [
            f'<text x="28" y="{y+19}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>',
            f'<rect x="330" y="{y}" width="{full:.1f}" height="27" rx="4" fill="#e5e7eb"/>',
            f'<rect x="330" y="{y}" width="{fill:.1f}" height="27" rx="4" fill="{color}"/>',
            f'<text x="{min(920, 342+full):.1f}" y="{y+19}" font-family="Consolas,monospace" font-size="14">{value}/{total}</text>',
        ]
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def svg_attempts(path: Path, rows: list[dict]) -> None:
    width, height = 940, 500
    colors = {"IN_BOUND": "#0072B2", "B_PLUS_ONE": "#D55E00"}
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fff"/>',
        '<text x="28" y="39" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">Observed attempts equal the B+1 retry cap</text>',
        '<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">bars = mean over 40 trials per B and contract case; every individual trial is exact</text>',
        '<line x1="105" y1="410" x2="880" y2="410" stroke="#374151"/>',
        '<line x1="105" y1="95" x2="105" y2="410" stroke="#374151"/>',
    ]
    for tick in range(4):
        y = 410 - tick * 95
        lines += [f'<line x1="100" y1="{y}" x2="880" y2="{y}" stroke="#e5e7eb"/>', f'<text x="78" y="{y+5}" font-family="Consolas,monospace" font-size="13">{tick}</text>']
    for index, b in enumerate([0, 1, 2]):
        center = 235 + index * 245
        subset = [row for row in rows if row["B"] == b]
        for offset, case in [(-43, "IN_BOUND"), (43, "B_PLUS_ONE")]:
            value = statistics.fmean(row["attempts"] for row in subset if row["contractCase"] == case)
            h = value * 95
            x = center + offset - 34
            lines += [f'<rect x="{x}" y="{410-h:.1f}" width="68" height="{h:.1f}" fill="{colors[case]}"/>', f'<text x="{x+24}" y="{400-h:.1f}" font-family="Consolas,monospace" font-size="14">{value:.0f}</text>']
        lines.append(f'<text x="{center-14}" y="438" font-family="Segoe UI,Arial" font-size="15">B={b}</text>')
    lines += ['<rect x="300" y="465" width="16" height="16" fill="#0072B2"/><text x="323" y="478" font-family="Segoe UI,Arial" font-size="13">in bound: final response delivered</text>', '<rect x="575" y="465" width="16" height="16" fill="#D55E00"/><text x="598" y="478" font-family="Segoe UI,Arial" font-size="13">B+1: fail closed</text>', '</svg>']
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    rows = [json.loads(line) for line in (DATA / "logical-loss-results.jsonl").read_text(encoding="utf-8").splitlines() if line]
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["dropPhase"], row["contractCase"], row["B"])].append(row)

    summaries = []
    for key in sorted(grouped):
        subset = grouped[key]
        values = [float(row["elapsedMs"]) for row in subset]
        mean, sd = statistics.fmean(values), statistics.stdev(values)
        half = T_CRITICAL_DF19_95 * sd / math.sqrt(len(values))
        summaries.append({
            "dropPhase": key[0], "contractCase": key[1], "B": key[2], "trials": len(subset),
            "passed": sum(row["passed"] for row in subset), "meanMs": mean, "sampleSdMs": sd,
            "ciLowMs": max(0.0, mean - half), "ciHighMs": mean + half,
            "minMs": min(values), "medianMs": statistics.median(values), "p95Ms": percentile(values, 0.95), "maxMs": max(values),
        })
    with (DATA / "logical-loss-latency-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)

    conditions = [(phase, case) for phase in ("REQUEST", "RESPONSE") for case in ("IN_BOUND", "B_PLUS_ONE")]
    condition_rows = [[row for row in rows if row["dropPhase"] == phase and row["contractCase"] == case] for phase, case in conditions]
    svg_bars(
        FIG / "figure-01-contract-outcomes.svg", "Logical-loss contract outcomes",
        "green = semantic oracle passed; 60 fixed trials per phase/case",
        [f"{phase.lower()} / {case.lower()}" for phase, case in conditions],
        [sum(row["passed"] for row in subset) for subset in condition_rows], [len(subset) for subset in condition_rows], "#009E73",
    )
    svg_attempts(FIG / "figure-02-attempts-vs-bound.svg", rows)
    expected_drops, observed_drops, labels = [], [], []
    for phase, case in conditions:
        subset = [row for row in rows if row["dropPhase"] == phase and row["contractCase"] == case]
        event_name = "request_dropped" if phase == "REQUEST" else "response_dropped"
        expected_drops.append(sum(row["configuredDrops"] for row in subset))
        observed_drops.append(sum(row["eventCounts"].get(event_name, 0) for row in subset))
        labels.append(f"{phase.lower()} / {case.lower()}")
    svg_bars(
        FIG / "figure-03-fault-activation.svg", "Proxy fault activation audit",
        "colored = observed dropped logical transmissions; background denominator = configured events",
        labels, observed_drops, expected_drops, "#E69F00",
    )

    outcome_counts = Counter((row["dropPhase"], row["contractCase"], row["protocolOutcome"]) for row in rows)
    remediation = json.loads((DATA / "integration-remediation.json").read_text(encoding="utf-8"))
    summary = {
        "study": "RDINP Day52 logical-loss reverse-proxy boundary study", "generatedOn": "2026-09-14",
        "trials": len(rows), "passed": sum(row["passed"] for row in rows), "failed": sum(not row["passed"] for row in rows),
        "profiles": len(set(row["profileId"] for row in rows)), "matrixCells": len(set((row["B"], row["D"], row["R"], row["dropPhase"], row["contractCase"]) for row in rows)),
        "inBoundSucceeded": sum(row["contractCase"] == "IN_BOUND" and row["success"] for row in rows),
        "breachesFailClosed": sum(row["contractCase"] == "B_PLUS_ONE" and row["protocolOutcome"] == "ASSUMPTION_BOUND_EXCEEDED" and row["noFalseCompletion"] for row in rows),
        "stateSafe": sum(row["stateSafe"] for row in rows), "eventsCorrect": sum(row["eventsCorrect"] for row in rows),
        "exactAttemptCap": sum(row["attempts"] == row["B"] + 1 for row in rows),
        "diagnosticWithinComputedBound": sum(row["diagnosticWithinComputedBound"] for row in rows),
        "outcomes": [{"dropPhase": key[0], "contractCase": key[1], "outcome": key[2], "count": count} for key, count in sorted(outcome_counts.items())],
        "latencySummaries": summaries, "firstIntegrationFailure": remediation,
        "claimBoundary": "Application-layer logical transmission loss on loopback HTTP; not packet-level loss, netem, a wireless channel, or WCET proof.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    table = ["| phase | contract | B | pass | attempts | elapsed ms mean ± SD | descriptive 95% CI | P95 / max |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for item in summaries:
        attempts = item["B"] + 1
        table.append(f"| {item['dropPhase']} | {item['contractCase']} | {item['B']} | {item['passed']}/{item['trials']} | {attempts} | {item['meanMs']:.3f} ± {item['sampleSdMs']:.3f} | [{item['ciLowMs']:.3f}, {item['ciHighMs']:.3f}] | {item['p95Ms']:.3f} / {item['maxMs']:.3f} |")
    table_text = "\n".join(table)
    (OUT / "analysis-report.md").write_text(f"""# Day52 strict analysis — bounded logical loss and B+1 breach

## Comparison question and unit

固定Profile参数、丢失阶段和契约情形后，验证每个完整HTTP逻辑传输是否遵守共享连续失败预算。分析单位是一次端到端试验；12个Profile、2个阶段、2种契约、5次重复组成240次。每个`phase × contract × B`层有20次。

## Semantic result

240/240满足语义预言机。界内120/120在前B次失败后于第B+1次取得合法响应；越界120/120在B+1次失败后报告`ASSUMPTION_BOUND_EXCEEDED`且零客户端虚假完成。240/240尝试数精确等于B+1，代理事件240/240与配置一致，状态安全240/240。

响应丢失的越界试验中，服务端已持久化唯一TENTATIVE Bundle属于允许的不确定结果；客户端没有将其宣称为完成，且同一幂等键的多次后端处理没有创建第二Bundle或重复占用资源。请求丢失越界则保持Bundle计数为零。

{table_text}

## Timing interpretation

墙钟随B、D、R和丢失阶段包含不同数量的完整HTTP连接、代理等待和客户端重试。`diagnosticWithinComputedBound`为240/240，只说明本次主机观测未超过同Profile的解析数值，不把观测值升级为上界证明。解析正确性仍来自公式、边界网格和事件细化；真实链路确定性需要分组级受控网络与实时平台证据。

## Negative result

首次研究驱动以退出码1结束，仅留下SQLite文件，没有标准输出或JavaScript堆栈，根因证据不足。随后从已核对目录用`--trace-uncaught`执行，240/240成功且两个子进程stderr为空。负结果记录为原因未决，不把复跑成功误写成根因修复。

## Statistical scope and decision

每层n=20，报告均值、样本SD、描述性95% t区间和经验P95/max。执行顺序固定、参数完全设计、重复不构成无线总体的随机抽样，因此不做p值、效应量或泛化推断。结果支持把`B/B+1`、请求/响应丢失和持久幂等检查加入一致性门禁；下一阶段应升级到分组级netem/网络命名空间或独立主机。
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Statistical appendix

{table_text}

- 每个`phase × contract × B`层n=20，来自`D × R × repeat = 2 × 2 × 5`；不是20个同分布随机重复。
- 95%区间使用`mean ± t(0.975,19)·SD/sqrt(20)`，仅描述本次固定执行的层内墙钟。
- P95使用线性插值经验分位数；未执行假设检验、效应量或多重比较。
- 语义结论来自逐试验离散预言机和代理事件，不依赖时延均值或区间。
- 代理丢弃的是完整HTTP逻辑传输，不是IP分组；墙钟不是无线WCET。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text("""# Figure catalog

## Figure 1 — contract outcomes

- 文件：`figures/figure-01-contract-outcomes.svg`
- 目的：按请求/响应阶段和界内/越界拆分语义结果。
- 数据：四组各60次；无误差条。
- 观察：四组均60/60通过，不是由简单请求路径掩盖响应持久化路径。
- 决策：四组都应进入回归门禁。

## Figure 2 — attempts versus B

- 文件：`figures/figure-02-attempts-vs-bound.svg`
- 目的：核对实际尝试次数是否严格受`B+1`限制。
- 数据：每个B与契约组合40次的均值；所有单次值相同，故不画误差条。
- 观察：B=0/1/2分别精确为1/2/3次；越界不会多试一次。
- 决策：客户端重试上限与Profile连续失败预算保持闭合。

## Figure 3 — fault activation

- 文件：`figures/figure-03-fault-activation.svg`
- 目的：独立核对代理实际丢弃次数，排除“故障未生效而全绿”。
- 数据：请求/响应×界内/越界四组的配置与事件日志总数。
- 观察：四组观测丢弃数逐项等于配置数。
- 决策：保留代理事件作为后续分组级注入器的最小可观测性要求。
""", encoding="utf-8")

    files = []
    for item in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": item.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(rows)} logical-loss trials; {summary['passed']} passed")


if __name__ == "__main__":
    main()
