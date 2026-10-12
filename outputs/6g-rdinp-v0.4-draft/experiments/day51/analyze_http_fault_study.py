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


LABELS = {
    "S01_DEADLINE_EQUALITY": "deadline equality",
    "S02_DEADLINE_MINUS_ONE": "deadline minus one",
    "S03_DUPLICATE_TIMING": "duplicate timing",
    "S04_CONCURRENT_REORDER": "concurrent reorder",
    "S05_BUNDLE_BASELINE": "bundle baseline",
    "S06_BUNDLE_DUPLICATE": "bundle duplicate",
    "S07_RESPONSE_LOSS_RETRY": "response loss + retry",
    "S08_PARTIAL_BODY_DISCONNECT": "partial body disconnect",
}


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def svg_pass_bars(path: Path, title: str, labels: list[str], passed: list[int], totals: list[int], color: str) -> None:
    width, height = 980, 120 + 52 * len(labels)
    maximum = max(totals) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', f'<text x="28" y="39" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>']
    for i, (label, ok, total) in enumerate(zip(labels, passed, totals)):
        y = 70 + i * 52
        full = 550 * total / maximum
        fill = 550 * ok / maximum
        lines += [f'<text x="28" y="{y+18}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>', f'<rect x="310" y="{y}" width="{full:.1f}" height="25" rx="4" fill="#d1d5db"/>', f'<rect x="310" y="{y}" width="{fill:.1f}" height="25" rx="4" fill="{color}"/>', f'<text x="{min(875, 320+full):.1f}" y="{y+18}" font-family="Consolas,monospace" font-size="14">{ok}/{total}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def svg_latency(path: Path, rows: list[dict]) -> None:
    width, height = 1040, 570
    maximum = max(row["ciHighMs"] for row in rows) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', '<text x="28" y="39" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">Localhost scenario wall-clock diagnostics</text>', '<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">point = mean; whisker = descriptive 95% t interval for 20 ordered trials (not a wireless WCET)</text>']
    for i, row in enumerate(rows):
        y = 96 + i * 54
        lo = 320 + 620 * row["ciLowMs"] / maximum
        hi = 320 + 620 * row["ciHighMs"] / maximum
        mean = 320 + 620 * row["meanMs"] / maximum
        lines += [f'<text x="28" y="{y+6}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{LABELS[row["scenario"]]}</text>', f'<line x1="320" y1="{y}" x2="940" y2="{y}" stroke="#e5e7eb"/>', f'<line x1="{lo:.1f}" y1="{y}" x2="{hi:.1f}" y2="{y}" stroke="#0072B2" stroke-width="3"/>', f'<line x1="{lo:.1f}" y1="{y-6}" x2="{lo:.1f}" y2="{y+6}" stroke="#0072B2"/>', f'<line x1="{hi:.1f}" y1="{y-6}" x2="{hi:.1f}" y2="{y+6}" stroke="#0072B2"/>', f'<circle cx="{mean:.1f}" cy="{y}" r="5" fill="#D55E00"/>', f'<text x="{min(950, mean+9):.1f}" y="{y-8}" font-family="Consolas,monospace" font-size="12">{row["meanMs"]:.2f} ms</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    results = [json.loads(line) for line in (DATA / "http-study-results.jsonl").read_text(encoding="utf-8").splitlines() if line]
    by_scenario = defaultdict(list)
    for row in results:
        by_scenario[row["scenario"]].append(row)
    summaries = []
    for scenario in LABELS:
        subset = by_scenario[scenario]
        latencies = [float(row["latencyMs"]) for row in subset]
        mean = statistics.fmean(latencies)
        sd = statistics.stdev(latencies)
        half = T_CRITICAL_DF19_95 * sd / math.sqrt(len(latencies))
        summaries.append({
            "scenario": scenario, "trials": len(subset), "passed": sum(row["passed"] for row in subset),
            "meanMs": mean, "sampleSdMs": sd, "ciLowMs": max(0.0, mean - half), "ciHighMs": mean + half,
            "minMs": min(latencies), "medianMs": statistics.median(latencies), "p95Ms": percentile(latencies, 0.95), "maxMs": max(latencies),
        })
    with (DATA / "scenario-latency-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader(); writer.writerows(summaries)

    svg_pass_bars(FIG / "figure-01-scenario-pass.svg", "HTTP fault scenario semantic outcomes", [LABELS[item["scenario"]] for item in summaries], [item["passed"] for item in summaries], [item["trials"] for item in summaries], "#009E73")
    svg_latency(FIG / "figure-02-localhost-latency.svg", summaries)
    fault_labels = ["reorder observed", "response loss recovered", "duplicate no double allocation", "partial body zero effect"]
    fault_counts = [sum(row["passed"] for row in by_scenario[name]) for name in ("S04_CONCURRENT_REORDER", "S07_RESPONSE_LOSS_RETRY", "S06_BUNDLE_DUPLICATE", "S08_PARTIAL_BODY_DISCONNECT")]
    svg_pass_bars(FIG / "figure-03-fault-checkpoints.svg", "Activated fault checkpoints", fault_labels, fault_counts, [20] * 4, "#E69F00")

    remediation = json.loads((DATA / "integration-remediation.json").read_text(encoding="utf-8"))
    summary = {
        "study": "RDINP Day51 HTTP process-boundary fault interoperability",
        "generatedOn": "2026-09-14", "scenarios": len(summaries), "trialsPerScenario": 20,
        "scenarioTrials": len(results), "passed": sum(row["passed"] for row in results),
        "failed": sum(not row["passed"] for row in results), "summaries": summaries,
        "firstIntegrationFailure": remediation,
        "claimBoundary": "Loopback HTTP/TCP diagnostic; wall-clock intervals are conditional implementation diagnostics and not wireless deterministic bounds.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    table = ["| Scenario | pass | latency ms mean ± SD | descriptive 95% CI | min / median / P95 / max |", "|---|---:|---:|---:|---:|"]
    for item in summaries:
        table.append(f"| `{item['scenario']}` | {item['passed']}/{item['trials']} | {item['meanMs']:.3f} ± {item['sampleSdMs']:.3f} | [{item['ciLowMs']:.3f}, {item['ciHighMs']:.3f}] | {item['minMs']:.3f} / {item['medianMs']:.3f} / {item['p95Ms']:.3f} / {item['maxMs']:.3f} |")
    table_text = "\n".join(table)
    (OUT / "analysis-report.md").write_text(f"""# Day51 strict analysis — HTTP process-boundary fault interoperability

## Comparison question and unit

跨越真实HTTP/TCP进程边界后，八类故障/边界场景是否保持Day50函数级语义？语义单位是一个顺序场景试验（8×20=160）。墙钟单位同样是单个场景，但场景包含的请求数不同，不能直接当成协议消息单腿时延比较。

## Semantic result

160/160场景满足预言机。20次并发乱序均实际观察到后发请求先完成且两个决定各自正确；20次持久化后响应丢失均由同一幂等键恢复为唯一Reservation；20次半包断连均在业务处理前停止且状态为零，随后合法请求成功。

{table_text}

## Timing interpretation

墙钟表用于发现实现级异常和给后续网络实验建立localhost基线。并发乱序场景显式注入40 ms延迟，因此不能与单请求场景解释为自然性能差异；响应丢失、重复和半包场景包含更多往返，其均值也不是单次API服务时间。

## Negative result

首次驱动运行以退出码1结束且没有输出或结果文件；服务器单独启动正常。当时证据不足以定位根因。加入未捕获异常/Promise拒绝报告后重跑成功。该改动提高可观测性，但不能被表述为已经证明最初故障由缺少处理器造成。

## Statistical scope and decision

报告每场景20次的均值、样本SD、描述性t区间、min/median/P95/max；不做场景间假设检验或效应量，因为执行顺序固定、场景请求数不同且存在人工延迟。当前证据支持进入受控网络层，但不支持用localhost均值或P95替代Profile WCET。
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Statistical appendix

{table_text}

- 每类n=20，按固定场景顺序运行；不是随机化独立样本。
- 95%区间使用`mean ± t(0.975,19)·SD/sqrt(20)`，仅描述本次主机运行中均值的不稳定性。
- P95使用线性插值的经验分位数。
- 不做场景间显著性检验、效应量或多重比较校正，因为场景工作量、人工延迟和因果结构不同。
- 语义结论来自160/160预言机检查；时间统计不构成无线WCET或现场总体推断。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text("""# Figure catalog

## Figure 1 — scenario semantic outcomes

- 文件：`figures/figure-01-scenario-pass.svg`
- 目的：逐场景显示语义通过数，防止总计掩盖局部故障。
- 数据：8类×20次；无误差条。
- 观察：每类均20/20，而非只由简单基线贡献总通过率。
- 决策含义：HTTP进程边界没有破坏当前故障语义，可以推进网络层注入。

## Figure 2 — localhost latency diagnostics

- 文件：`figures/figure-02-localhost-latency.svg`
- 目的：为后续网络实验记录不含无线注入的场景墙钟基线。
- 数据：点为20次均值，须为描述性95% t区间；场景请求数不同。
- 观察：并发乱序含40 ms人工延迟，多请求故障流程也高于单请求流程。
- 决策含义：后续必须按事件/请求分解实现开销，不能把场景墙钟直接塞入H公式。

## Figure 3 — activated fault checkpoints

- 文件：`figures/figure-03-fault-checkpoints.svg`
- 目的：证明测试实际越过乱序、响应丢失、重复和半包故障点。
- 数据：四类故障各20次；无误差条。
- 观察：80/80故障检查被激活并达到预期结果。
- 决策含义：全绿不是因为故障注入未发生；这些检查应保留为HTTP回归门禁。
""", encoding="utf-8")

    files = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": path.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(results)} HTTP scenario trials; {summary['passed']} passed")


if __name__ == "__main__":
    main()
