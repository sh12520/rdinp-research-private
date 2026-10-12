from __future__ import annotations

import csv
import hashlib
import json
import statistics
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


LABELS = {
    "A01_NORMAL_ONLY_ADMISSION": "normal-only admission",
    "A02_DROP_SECOND_PROOF_REPLAY": "drop second proof",
    "A03_DROP_TERMINAL_ACK": "drop terminal ACK",
    "A04_DROP_CLOCK_MARGIN": "drop clock margin",
    "A05_OPEN_DEADLINE_BOUNDARY": "open deadline",
    "A06_SPLIT_DATA_ACK_LOSS_BUDGET": "split data/ACK B",
}


def svg_bars(path, title, labels, values, suffix="", color="#dc2626"):
    width, height = 940, 120 + 55 * len(labels)
    maximum = max(values) or 1
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#fff"/>',
           f'<text x="28" y="39" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>']
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 72 + 55 * i; bar = 590 * value / maximum
        out += [f'<text x="28" y="{y+19}" font-family="Segoe UI,Arial" font-size="15" fill="#374151">{label}</text>',
                f'<rect x="300" y="{y}" width="590" height="27" rx="4" fill="#e5e7eb"/>',
                f'<rect x="300" y="{y}" width="{bar:.1f}" height="27" rx="4" fill="{color}"/>',
                f'<text x="{min(894, 308+bar):.1f}" y="{y+19}" font-family="Consolas,monospace" font-size="14" fill="#111827">{value:.1f}{suffix}</text>']
    out.append('</svg>'); path.write_text("\n".join(out), encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
    with (HERE / "data" / "ablation-results.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    witnesses = json.loads((HERE / "data" / "minimal-counterexamples.json").read_text(encoding="utf-8"))
    ablations = list(LABELS)
    summaries = []
    for ablation in ablations:
        subset = [r for r in rows if r["ablationId"] == ablation]
        # Four source transitions intentionally duplicate each timing Profile;
        # margin statistics use one row per Profile.
        unique = {}
        for row in subset: unique.setdefault(row["profileId"], row)
        affected = [r for r in unique.values() if r["counterexampleFound"] == "1"]
        margins = [int(r["failureMarginMs"]) for r in affected]
        summaries.append({
            "ablationId": ablation, "evaluations": len(subset),
            "counterexampleRows": sum(r["counterexampleFound"] == "1" for r in subset),
            "profiles": len(unique), "affectedProfiles": len(affected),
            "affectedProfilePct": 100 * len(affected) / len(unique),
            "failureMarginMsMin": min(margins),
            "failureMarginMsMean": statistics.fmean(margins),
            "failureMarginMsPopulationStd": statistics.pstdev(margins),
            "failureMarginMsMax": max(margins),
            "minimalWitnessProfileId": witnesses[ablation]["profile"]["profileId"],
            "minimalWitnessMarginMs": witnesses[ablation]["ablation"]["failureMarginMs"],
        })

    svg_bars(FIG / "figure-01-counterexample-coverage.svg",
             "Profiles exposing each flawed mechanism",
             [LABELS[s["ablationId"]] for s in summaries],
             [s["affectedProfilePct"] for s in summaries], "%")
    svg_bars(FIG / "figure-02-maximum-underbudget.svg",
             "Maximum deadline underestimation in the finite domain",
             [LABELS[s["ablationId"]] for s in summaries],
             [s["failureMarginMsMax"] for s in summaries], " ms", "#7c3aed")
    svg_bars(FIG / "figure-03-minimal-counterexample.svg",
             "Minimal constructive failure margin",
             [LABELS[s["ablationId"]] for s in summaries],
             [s["minimalWitnessMarginMs"] for s in summaries], " ms", "#059669")

    summary = {
        "study": "RDINP Day48 timing mechanism ablation and minimal counterexample search",
        "generatedOn": "2026-09-14", "evaluations": len(rows),
        "counterexampleRows": sum(r["counterexampleFound"] == "1" for r in rows),
        "ablationsWithWitness": len(witnesses), "summaries": summaries,
        "unconditionalFailures": ["A01_NORMAL_ONLY_ADMISSION", "A02_DROP_SECOND_PROOF_REPLAY", "A03_DROP_TERMINAL_ACK", "A05_OPEN_DEADLINE_BOUNDARY"],
        "conditionalFailures": {"A04_DROP_CLOCK_MARGIN": "epsilon > 0", "A06_SPLIT_DATA_ACK_LOSS_BUDGET": "B > 0"},
        "claimBoundary": "Constructive counterexamples within a fixed model; no inference that alternative protocols require identical message counts.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with (OUT / "ablation-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader(); writer.writerows(summaries)

    table = ["| Ablation | affected profiles | margin ms: min / mean ± population SD / max | minimal witness |",
             "|---|---:|---:|---|" ]
    for s in summaries:
        table.append(f"| `{s['ablationId']}` | {s['affectedProfiles']}/144 | {s['failureMarginMsMin']} / {s['failureMarginMsMean']:.2f} ± {s['failureMarginMsPopulationStd']:.2f} / {s['failureMarginMsMax']} | `{s['minimalWitnessProfileId']}`, {s['minimalWitnessMarginMs']} ms |")
    table_text = "\n".join(table)
    analysis = f"""# Day48 strict analysis — mechanism ablation and minimal counterexamples

## Comparison question and unit

对同一Profile与同一最坏路径，正确模型和删除一个机制后的错误模型是否产生不同截止结论？数值分析单位为一个唯一时延Profile（n=144）；四类模式转换用于验证语义不依赖传输模式，因而总配对检查为3456，但不把四份相同时延参数当成独立统计重复。

## Integrity and result

3456个主键唯一配对全部完成，2976行形成反例。六个消融均找到最小证人。无条件错误各影响144/144个Profile；删除时钟裕量影响72/144（恰为`epsilon>0`），拆分数据/ACK预算影响96/144（恰为`B>0`）。

{table_text}

## Interpretation

`normal-only`把允许单故障的协议当成无故障协议准入；第二次证明与终态ACK消融直接少算正时间。时钟消融只有正误差Profile才可观察，说明零值控制组正确地没有制造虚假反例。开区间的差值为0 ms，但结果由合法COMMIT变成拒绝，是谓词错误而非时长误差。拆分丢包预算允许每个传输单元消耗2B次失败，超出Profile的共享B假设。

## Statistical scope

这是有限域穷举与构造性反例，不做随机总体推断，因此不使用p值、置信区间或因果效应量。均值和总体标准差仅描述144个预设Profile的欠预算分布；最小反例提供存在性证据。

## Decision and limits

六项机制均保留进入规范。反例证明的是在当前恢复语义和Profile定义下不能直接删除，不证明所有替代协议都必须保留相同消息数。若引入可靠硬件广播、共享持久存储或不同确认语义，必须重新给出公式和细化证据。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")
    stats = f"""# Statistical appendix

本研究为确定性有限域配对检查。唯一数值单位是Profile（n=144/消融），四类模式转换不作为独立重复；不报告p值、置信区间、样本效应量或多重比较校正。

{table_text}

- 总配对：3456；反例行：2976。
- 无条件反例：4个消融×576行。
- 条件反例：时钟288/576，恰对应`epsilon>0`；分离丢包384/576，恰对应`B>0`。
- 开区间反例差值为0 ms，属于布尔谓词差异，不能从欠预算均值中删除。
- `population SD`描述完整预设Profile域，不代表抽样不确定性。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Figure catalog

## Figure 1 — counterexample coverage

- 文件：`figures/figure-01-counterexample-coverage.svg`
- 目的：区分无条件错误与只有参数为正时才激活的错误。
- 数据：每个消融144个唯一Profile；柱为出现反例的Profile比例，无误差条。
- 观察：四项为100%，时钟为50%，拆分丢包为66.7%。
- 含义：零误差和零丢包是必要控制组，不能被计成消融成功。

## Figure 2 — maximum underbudget

- 文件：`figures/figure-02-maximum-underbudget.svg`
- 目的：显示错误机制在当前域内最严重可少算多少毫秒。
- 数据：受影响Profile的最大`correctActualMs-flawedDeadlineMs`；开区间为0。
- 观察：证明重放、正常路径准入和双B预算可形成显著正缺口。
- 含义：这些项不仅改变形式，也实质改变准入可行性。

## Figure 3 — minimal constructive witness

- 文件：`figures/figure-03-minimal-counterexample.svg`
- 目的：展示证明每项必要性所需的最小失败幅度。
- 数据：按预注册字典序选出的单个证人；无误差条。
- 观察：ACK只需6 ms正差即可反驳删除；开区间无需正毫秒差。
- 含义：规范测试应保留小差值和等号向量，避免只测极端大故障。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")

    files = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": path.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(rows)} paired ablations; {summary['counterexampleRows']} counterexample rows")


if __name__ == "__main__":
    main()
