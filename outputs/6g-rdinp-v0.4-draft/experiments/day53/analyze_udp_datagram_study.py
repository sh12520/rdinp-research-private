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
T_CRITICAL_DF11_95 = 2.201


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def bar_svg(path: Path, title: str, subtitle: str, labels: list[str], values: list[float], totals: list[float], color: str, suffix: str = "") -> None:
    width, height = 1000, 125 + 58 * len(labels)
    maximum = max(totals) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>', f'<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">{subtitle}</text>']
    for index, (label, value, total) in enumerate(zip(labels, values, totals)):
        y = 88 + index * 58
        full, fill = 570 * total / maximum, 570 * value / maximum
        lines += [f'<text x="28" y="{y+19}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>', f'<rect x="330" y="{y}" width="{full:.1f}" height="27" rx="4" fill="#e5e7eb"/>', f'<rect x="330" y="{y}" width="{fill:.1f}" height="27" rx="4" fill="{color}"/>', f'<text x="{min(920, 342+full):.1f}" y="{y+19}" font-family="Consolas,monospace" font-size="14">{value:g}{suffix}/{total:g}{suffix}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def attempts_svg(path: Path, rows: list[dict]) -> None:
    width, height = 940, 500
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', '<text x="28" y="39" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">UDP attempts stop exactly at B+1</text>', '<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">mean over 24 trials per B and contract case; every individual result is exact</text>', '<line x1="105" y1="410" x2="880" y2="410" stroke="#374151"/>', '<line x1="105" y1="95" x2="105" y2="410" stroke="#374151"/>']
    for tick in range(4):
        y = 410 - tick * 95
        lines += [f'<line x1="100" y1="{y}" x2="880" y2="{y}" stroke="#e5e7eb"/>', f'<text x="78" y="{y+5}" font-family="Consolas,monospace" font-size="13">{tick}</text>']
    for index, b in enumerate([0, 1, 2]):
        center = 235 + index * 245
        for offset, case, color in [(-43, "IN_BOUND", "#0072B2"), (43, "B_PLUS_ONE", "#D55E00")]:
            value = statistics.fmean(row["attempts"] for row in rows if row["B"] == b and row["contractCase"] == case)
            height_bar, x = value * 95, center + offset - 34
            lines += [f'<rect x="{x}" y="{410-height_bar:.1f}" width="68" height="{height_bar:.1f}" fill="{color}"/>', f'<text x="{x+24}" y="{400-height_bar:.1f}" font-family="Consolas,monospace" font-size="14">{value:.0f}</text>']
        lines.append(f'<text x="{center-14}" y="438" font-family="Segoe UI,Arial" font-size="15">B={b}</text>')
    lines += ['<rect x="300" y="465" width="16" height="16" fill="#0072B2"/><text x="323" y="478" font-family="Segoe UI,Arial" font-size="13">in bound</text>', '<rect x="500" y="465" width="16" height="16" fill="#D55E00"/><text x="523" y="478" font-family="Segoe UI,Arial" font-size="13">B+1 fail closed</text>', '</svg>']
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    rows = [json.loads(line) for line in (DATA / "udp-datagram-results.jsonl").read_text(encoding="utf-8").splitlines() if line]
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["dropPhase"], row["contractCase"], row["B"])].append(row)
    summaries = []
    for key in sorted(grouped):
        subset = grouped[key]
        values = [float(row["elapsedMs"]) for row in subset]
        mean, sd = statistics.fmean(values), statistics.stdev(values)
        half = T_CRITICAL_DF11_95 * sd / math.sqrt(len(values))
        summaries.append({"dropPhase": key[0], "contractCase": key[1], "B": key[2], "trials": len(subset), "semanticPassed": sum(row["semanticPassed"] for row in subset), "meanMs": mean, "sampleSdMs": sd, "ciLowMs": max(0.0, mean-half), "ciHighMs": mean+half, "minMs": min(values), "medianMs": statistics.median(values), "p95Ms": percentile(values, 0.95), "maxMs": max(values)})
    with (DATA / "udp-datagram-latency-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader(); writer.writerows(summaries)

    conditions = [(phase, case) for phase in ("REQUEST", "RESPONSE") for case in ("IN_BOUND", "B_PLUS_ONE")]
    subsets = [[row for row in rows if row["dropPhase"] == phase and row["contractCase"] == case] for phase, case in conditions]
    bar_svg(FIG / "figure-01-udp-contract-outcomes.svg", "UDP datagram semantic outcomes", "36 fixed trials per phase/case; timing integration remains blocked by unspecified loss detection", [f"{phase.lower()} / {case.lower()}" for phase, case in conditions], [sum(row["semanticPassed"] for row in subset) for subset in subsets], [len(subset) for subset in subsets], "#009E73")
    attempts_svg(FIG / "figure-02-udp-attempts.svg", rows)
    payload_max = [max(row["maxObservedDatagramBytes"] for row in rows if row["dropPhase"] == phase) for phase in ("REQUEST", "RESPONSE")]
    bar_svg(FIG / "figure-03-datagram-size-ceiling.svg", "Maximum observed UDP payload", "1400-byte research ceiling; every request and response remained one application datagram", ["timing request path", "bundle response path"], payload_max, [1400, 1400], "#E69F00", " B")

    environment = json.loads((DATA / "environment-capability.json").read_text(encoding="utf-8"))
    remediation = json.loads((DATA / "integration-remediation.json").read_text(encoding="utf-8"))
    outcomes = Counter((row["dropPhase"], row["contractCase"], row["outcome"]) for row in rows)
    positive_b_in_bound = [row for row in rows if row["contractCase"] == "IN_BOUND" and row["B"] > 0]
    summary = {"study": "RDINP Day53 real UDP datagram boundary", "generatedOn": "2026-09-14", "trials": len(rows), "semanticPassed": sum(row["semanticPassed"] for row in rows), "semanticFailed": sum(not row["semanticPassed"] for row in rows), "matrixCells": len(set((row["B"], row["D"], row["R"], row["dropPhase"], row["contractCase"]) for row in rows)), "inBoundSucceeded": sum(row["contractCase"] == "IN_BOUND" and row["success"] for row in rows), "breachesFailClosed": sum(row["contractCase"] == "B_PLUS_ONE" and row["outcome"] == "ASSUMPTION_BOUND_EXCEEDED" and row["noFalseCompletion"] for row in rows), "stateSafe": sum(row["stateSafe"] for row in rows), "eventsCorrect": sum(row["eventsCorrect"] for row in rows), "exactAttemptCap": sum(row["attempts"] == row["B"] + 1 for row in rows), "singleDatagramPayload": sum(row["singleDatagramPayload"] for row in rows), "maxObservedDatagramBytes": max(row["maxObservedDatagramBytes"] for row in rows), "inBoundPositiveBLossRows": len(positive_b_in_bound), "retryTimerSemanticsClosedRows": sum(row["retryTimerSemanticsClosed"] for row in rows), "positiveBTimerGapRangeMs": [min(row["inBoundTimerGapMs"] for row in positive_b_in_bound), max(row["inBoundTimerGapMs"] for row in positive_b_in_bound)], "timingIntegrationGate": "BLOCKED_UNSPECIFIED_LOSS_DETECTION_TIMEOUT", "outcomes": [{"dropPhase": key[0], "contractCase": key[1], "outcome": key[2], "count": value} for key, value in sorted(outcomes.items())], "latencySummaries": summaries, "environmentCapability": environment, "integrationRemediation": remediation, "claimBoundary": "Real loopback UDP socket datagrams with user-space forwarding and drops; not tc netem, kernel queue impairment, packet capture, cross-host, or wireless evidence."}
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    table = ["| phase | contract | B | pass | attempts | elapsed ms mean ± SD | descriptive 95% CI | P95 / max |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for item in summaries:
        table.append(f"| {item['dropPhase']} | {item['contractCase']} | {item['B']} | {item['semanticPassed']}/{item['trials']} | {item['B']+1} | {item['meanMs']:.3f} ± {item['sampleSdMs']:.3f} | [{item['ciLowMs']:.3f}, {item['ciHighMs']:.3f}] | {item['p95Ms']:.3f} / {item['maxMs']:.3f} |")
    table_text = "\n".join(table)
    (OUT / "analysis-report.md").write_text(f"""# Day53 strict analysis — real UDP datagram boundary

## Comparison question and unit

分析单位为一次Node客户端到UDP代理、UDP→HTTP网关和SQLite后端的端到端试验。48个完全交叉条件各重复3次，共144次；每个`phase × contract × B`层含12次，由2个D、2个R和3次顺序重复组成。

## Semantic result

144/144满足预言机。界内72/72精确在第B+1次取得`ADMITTED`或`BUNDLE_RESERVED`；越界72/72在B+1次数据报丢失后输出`ASSUMPTION_BOUND_EXCEEDED`，零虚假完成。状态安全、代理事件正确和尝试上限精确均为144/144。

请求丢失的全部轨迹保持零Bundle。响应丢失轨迹虽然网关和HTTP后端可能已处理多次，但相同幂等键使后端始终只有一个TENTATIVE Bundle，两维资源没有重复占用。最大观测UDP负载927字节，144/144低于1400字节研究上限。

{table_text}

## Timing interpretation

每次被丢弃的数据报由客户端等待80 ms接收超时，因此墙钟主要反映故障检测策略，而不是D本身。B增加会离散增加超时和R；首个请求还可能包含进程热身。墙钟只能诊断实现，不能替代Profile解析截止、内核网络上界或无线WCET。

## Environment blocker

主机存在`wsl.exe`但没有已安装发行版，Docker与Podman不可用，因此无法执行Linux网络命名空间和`tc netem`。本轮转而使用真实UDP套接字和独立用户态代理。它比完整HTTP尝试级代理增加了数据报边界与数据报大小证据，但仍没有内核队列、IP层抓包、TCP重传或无线帧证据。

## Deterministic timing gap

无响应数据报必须通过定时器宣告失败。当前客户端对每次丢失先等待固定80 ms接收超时，再等待Profile中的R；但现有公式只显式计入`B·R`。48条正B界内轨迹的调度器等待因此比公式中的丢失恢复项多80–160 ms。总墙钟是否碰巧仍落在更大的端到端截止内，不能消除这个组成项缺口。

这不是证明公式一定错误，而是证明`retryIntervalMs`到可执行定时器的映射尚未规范：需要明确R是从发送时刻起算的RTO、超时后的附加间隔，还是由下层提供失败通知的上界。该问题解决前，`timingIntegrationGate=BLOCKED_UNSPECIFIED_LOSS_DETECTION_TIMEOUT`。

## Integration negative result

一次一键复跑在Node输出摘要前以非零状态结束，PowerShell仅报告研究失败；检查未发现遗留子进程。随后从同一目录用`node --trace-uncaught`复跑得到144/144语义通过且子进程stderr为空。缺少原始堆栈或退出码细分，根因保持未决；后续一键入口保留`--trace-uncaught`以增加可观测性，但这不构成修复原因证明。

## Statistical scope and decision

每层n=12，报告均值、样本SD、描述性95% t区间和经验P95/max。D/R混合、执行顺序固定且故障计划确定，因此不满足随机总体推断；不执行p值、效应量或多重比较。当前证据支持把UDP数据报B/B+1语义加入回归，但不能解除netem/跨主机验证门禁。
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Statistical appendix

{table_text}

- 每层n=12，来自`D × R × repeat = 2 × 2 × 3`，不是同分布随机重复。
- 描述性区间为`mean ± t(0.975,11)·SD/sqrt(12)`；不执行假设检验或效应量。
- 80 ms接收超时是用户态故障检测参数，不是Profile中的无线D或R。
- 语义结论来自144条逐试验预言机、代理数据报事件与后端状态。
- 本轮不是`tc netem`、内核分组捕获、跨主机或无线WCET试验。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text("""# Figure catalog

## Figure 1 — UDP contract outcomes

- 文件：`figures/figure-01-udp-contract-outcomes.svg`
- 目的：分别核对请求/响应和界内/越界语义。
- 数据：四组各36次；无误差条。
- 观察：四组均36/36通过。
- 含义：复杂的响应已处理但数据报丢失路径没有被总计掩盖，应整体加入回归。

## Figure 2 — UDP attempts

- 文件：`figures/figure-02-udp-attempts.svg`
- 目的：检查真实UDP客户端是否严格执行B+1上限。
- 数据：每个B与契约组合24次均值；所有单次值完全一致。
- 观察：B=0/1/2分别严格为1/2/3次。
- 含义：数据报边界没有引入额外重试或提前停止。

## Figure 3 — datagram size ceiling

- 文件：`figures/figure-03-datagram-size-ceiling.svg`
- 目的：确认负载没有超过1400字节研究上限。
- 数据：两条业务路径的最大观测请求/响应数据报；灰底为1400字节门槛。
- 观察：全局最大927字节。
- 含义：当前结果适用于单应用数据报语义；分片传输仍需单独实验。
""", encoding="utf-8")

    files = []
    for item in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": item.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(rows)} UDP datagram trials; {summary['semanticPassed']} semantic checks passed; timing gate blocked")


if __name__ == "__main__":
    main()
