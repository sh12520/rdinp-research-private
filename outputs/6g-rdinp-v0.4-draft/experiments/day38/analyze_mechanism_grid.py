from __future__ import annotations

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"; OUT = HERE / "analysis-output"; FIGURES = OUT / "figures"
MODES = ["WHOLE_MESSAGE_ARQ", "SEQUENTIAL_FRAGMENT_ARQ", "BLOCK_FEC", "HYBRID_FEC_ARQ"]
COLORS = {"WHOLE_MESSAGE_ARQ": "#0072B2", "SEQUENTIAL_FRAGMENT_ARQ": "#E69F00", "BLOCK_FEC": "#009E73", "HYBRID_FEC_ARQ": "#CC79A7"}
INT_FIELDS = {"proofWireBytes", "fragmentPayloadBytes", "maxProofBlockErasures", "retryIntervalMs", "successfulBaseRoundTripMs", "clockErrorMs", "linkRateBytesPerMs", "deadlineMs", "dataFragments", "parityFragments", "worstTransmissions", "nominalWireBytes", "worstWireBytes", "worstLatencyMs", "nominalOverheadBytes"}


def load() -> tuple[list[dict], list[dict]]:
    rows = []
    with (DATA / "mechanism-grid.csv").open(encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            row = dict(raw)
            for field in INT_FIELDS: row[field] = int(row[field])
            for field in ("deadlineFeasible", "paretoOptimal", "selected"): row[field] = row[field] == "True"
            rows.append(row)
    with (DATA / "selection-results.csv").open(encoding="utf-8", newline="") as handle:
        selections = list(csv.DictReader(handle))
    return rows, selections


def svg_start(width: int, height: int) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>', '<style>text{font-family:Arial,sans-serif;fill:#222}.grid{stroke:#ddd}.label{font-size:13px}.small{font-size:11px}</style>']


def pareto_figure(counts: dict) -> None:
    lines = svg_start(820, 420); maximum = max(counts.values())
    for index, mode in enumerate(MODES):
        value = counts[mode]; x = 95 + index * 180; h = value / maximum * 270
        lines += [f'<rect x="{x}" y="{320-h}" width="105" height="{h}" fill="{COLORS[mode]}"/>', f'<text x="{x+52}" y="{310-h}" text-anchor="middle" class="label">{value}</text>', f'<text x="{x+52}" y="350" text-anchor="middle" class="small">{mode.replace("_", " ")}</text>']
    lines += ['<text x="410" y="395" text-anchor="middle" class="small">Pareto membership across 1,296 complete finite-domain profiles; ties retained</text>', '</svg>']
    (FIGURES / "figure-01-pareto-membership.svg").write_text("\n".join(lines), encoding="utf-8")


def selection_figure(matrix: dict) -> None:
    lines = svg_start(920, 460); max_count = max(v for d in matrix.values() for v in d.values()) or 1
    for row_index, deadline in enumerate((50, 100, 200)):
        lines.append(f'<text x="100" y="{115+row_index*105}" text-anchor="end" class="label">{deadline} ms</text>')
        for col_index, mode in enumerate(MODES + ["NONE"]):
            value = matrix[str(deadline)].get(mode, 0); x = 125 + col_index * 145; y = 70 + row_index * 105
            color = COLORS.get(mode, "#777777"); opacity = .12 + .88 * value / max_count
            lines += [f'<rect x="{x}" y="{y}" width="125" height="75" fill="{color}" fill-opacity="{opacity:.3f}" stroke="#666"/>', f'<text x="{x+62}" y="{y+42}" text-anchor="middle" class="label">{value}</text>']
    for col_index, mode in enumerate(MODES + ["NONE"]): lines.append(f'<text x="{187+col_index*145}" y="410" text-anchor="middle" class="small">{mode.replace("_", " ")}</text>')
    lines += ['<text x="460" y="445" text-anchor="middle" class="small">Selection counts; 432 profiles at each deadline, deterministic tie-break by nominal wire then latency</text>', '</svg>']
    (FIGURES / "figure-02-selection-by-deadline.svg").write_text("\n".join(lines), encoding="utf-8")


def representative_figure(items: list[dict]) -> None:
    lines = svg_start(820, 500); max_x = max(i["nominalWireBytes"] for i in items) * 1.1; max_y = max(i["worstLatencyMs"] for i in items) * 1.15
    left, top, width, height = 90, 40, 650, 360
    for item in items:
        x = left + item["nominalWireBytes"] / max_x * width; y = top + height - item["worstLatencyMs"] / max_y * height
        stroke = "#000" if item["paretoOptimal"] else "#999"; radius = 10 if item["paretoOptimal"] else 7
        lines += [f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{COLORS[item["mode"]]}" stroke="{stroke}" stroke-width="2"/>', f'<text x="{x+12}" y="{y-8}" class="small">{item["mode"]}: {item["nominalWireBytes"]} B, {item["worstLatencyMs"]} ms</text>']
    lines += [f'<line x1="{left}" y1="{top+height}" x2="{left+width}" y2="{top+height}" stroke="#333"/>', f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+height}" stroke="#333"/>', '<text x="410" y="455" text-anchor="middle" class="label">Nominal wire bytes (lower is better)</text>', '<text x="25" y="230" transform="rotate(-90 25 230)" class="label">Worst-case latency ms (lower is better)</text>', '<text x="410" y="485" text-anchor="middle" class="small">Representative contract: 3511 B proof, 512 B payload, E=2, 100 ms deadline; black outline denotes Pareto membership</text>', '</svg>']
    (FIGURES / "figure-03-representative-pareto.svg").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows, selections = load(); grouped = defaultdict(list)
    for row in rows: grouped[row["mode"]].append(row)
    pareto_counts = {mode: sum(r["paretoOptimal"] for r in grouped[mode]) for mode in MODES}
    selected_counts = Counter(s["selectedMode"] for s in selections)
    selection_matrix = {str(d): dict(Counter(s["selectedMode"] for s in selections if int(s["deadlineMs"]) == d)) for d in (50, 100, 200)}
    deadline_admission = {str(d): {"selected": sum(s["status"] == "SELECTED" for s in selections if int(s["deadlineMs"]) == d), "rejected": sum(s["status"] == "REJECTED" for s in selections if int(s["deadlineMs"]) == d)} for d in (50, 100, 200)}
    by_mode = {}
    for mode in MODES:
        group = grouped[mode]
        by_mode[mode] = {
            "evaluations": len(group), "paretoMemberships": pareto_counts[mode],
            "selected": selected_counts.get(mode, 0),
            "worstLatencyMs": {"min": min(r["worstLatencyMs"] for r in group), "median": statistics.median(r["worstLatencyMs"] for r in group), "max": max(r["worstLatencyMs"] for r in group)},
            "nominalOverheadBytes": {"min": min(r["nominalOverheadBytes"] for r in group), "median": statistics.median(r["nominalOverheadBytes"] for r in group), "max": max(r["nominalOverheadBytes"] for r in group)},
        }
    e_positive = [r for r in rows if r["maxProofBlockErasures"] > 0]
    fec_wire_guard = sum(r["worstWireBytes"] <= next(x for x in rows if x["profileId"] == r["profileId"] and x["mode"] == "WHOLE_MESSAGE_ARQ")["worstWireBytes"] for r in e_positive if r["mode"] == "BLOCK_FEC")
    rep_id = next(s["profileId"] for s in selections if s["proofWireBytes"] == "3511" and s["fragmentPayloadBytes"] == "512" and s["maxProofBlockErasures"] == "2" and s["retryIntervalMs"] == "32" and s["successfulBaseRoundTripMs"] == "5" and s["clockErrorMs"] == "1" and s["linkRateBytesPerMs"] == "128" and s["deadlineMs"] == "100")
    representative = [r for r in rows if r["profileId"] == rep_id]
    summary = {
        "study": "RDINP Day38 proof transport mechanism Pareto comparison",
        "profiles": len(selections), "mechanismEvaluations": len(rows),
        "selectedProfiles": sum(s["status"] == "SELECTED" for s in selections),
        "rejectedProfiles": sum(s["status"] == "REJECTED" for s in selections),
        "paretoMembershipCounts": pareto_counts, "selectionCounts": dict(selected_counts),
        "deadlineAdmission": deadline_admission, "selectionByDeadline": selection_matrix,
        "byMode": by_mode,
        "guards": {
            "eachProfileHasParetoMode": sum(any(r["paretoOptimal"] for r in rows if r["profileId"] == s["profileId"]) for s in selections),
            "selectedModeIsFeasibleAndPareto": sum(any(r["selected"] and r["deadlineFeasible"] and r["paretoOptimal"] for r in rows if r["profileId"] == s["profileId"]) for s in selections if s["status"] == "SELECTED"),
            "positiveErasureFecWorstWireNoGreaterThanWhole": fec_wire_guard,
            "positiveErasureProfiles": sum(int(s["maxProofBlockErasures"]) > 0 for s in selections),
        },
        "claimBoundary": "Complete deterministic finite-grid comparison under a normalized per-proof-block erasure contract; not a measured wireless-channel distribution.",
    }
    OUT.mkdir(parents=True, exist_ok=True); FIGURES.mkdir(parents=True, exist_ok=True)
    (OUT / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "mechanism-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle); writer.writerow(["mode", "evaluations", "paretoMemberships", "selected", "latencyMinMs", "latencyMedianMs", "latencyMaxMs", "overheadMinBytes", "overheadMedianBytes", "overheadMaxBytes"])
        for mode, item in by_mode.items(): writer.writerow([mode, item["evaluations"], item["paretoMemberships"], item["selected"], item["worstLatencyMs"]["min"], item["worstLatencyMs"]["median"], item["worstLatencyMs"]["max"], item["nominalOverheadBytes"]["min"], item["nominalOverheadBytes"]["median"], item["nominalOverheadBytes"]["max"]])
    pareto_figure(pareto_counts); selection_figure(selection_matrix); representative_figure(representative)
    analysis = f"""# Day38严格分析：证明传输机制的确定性Pareto比较

## 分析对象与比较单位

完整枚举{len(selections):,}个合同，每个合同同时评价4种机制，共{len(rows):,}个机制—合同单元。所有机制共享证明线长、载荷、链路速率、成功RTT、时钟误差、截止时间和“每证明块最多E个擦除”的故障合同。主要目标均为越小越好：无故障固定线长`nominalWireBytes`和故障合同下`worstLatencyMs`。

## 主要结果

- 具有至少一个Pareto机制的合同：{summary['guards']['eachProfileHasParetoMode']:,}/{len(selections):,}；
- 存在截止时间可行选择：{summary['selectedProfiles']:,}/{len(selections):,}；无机制可行：{summary['rejectedProfiles']:,}/{len(selections):,}；
- 所有已选择结果均同时满足截止时间和Pareto条件：{summary['guards']['selectedModeIsFeasibleAndPareto']:,}/{summary['selectedProfiles']:,}；
- 正擦除合同中，块FEC最坏线长不大于整消息ARQ：{summary['guards']['positiveErasureFecWorstWireNoGreaterThanWhole']:,}/{summary['guards']['positiveErasureProfiles']:,}。

Pareto成员计数为：整消息ARQ {pareto_counts['WHOLE_MESSAGE_ARQ']:,}，顺序分片ARQ {pareto_counts['SEQUENTIAL_FRAGMENT_ARQ']:,}，块FEC {pareto_counts['BLOCK_FEC']:,}，混合FEC+ARQ {pareto_counts['HYBRID_FEC_ARQ']:,}。成员可以并列，因此总和可大于合同数。

## 截止时间效应

50/100/200 ms下分别有{deadline_admission['50']['selected']}/{deadline_admission['100']['selected']}/{deadline_admission['200']['selected']}个合同可选择，拒绝数分别为{deadline_admission['50']['rejected']}/{deadline_admission['100']['rejected']}/{deadline_admission['200']['rejected']}。这说明机制选择不能脱离截止时间：同一故障合同在宽松截止时间下可以优先节省固定线长，在紧截止时间下则需要冗余换时延。

## 机制解释

整消息ARQ没有无故障冗余，但一次擦除会重发完整证明；顺序分片ARQ只重发一个载荷单元，却为每个数据分片支付一次成功RTT。块FEC预先发送E个校验片，以固定冗余消除最坏重传等待。混合机制只预发`ceil(E/2)`个校验片，对剩余擦除进行选择性重传，因此位于两端机制之间，但是否成为Pareto成员取决于RTT与编解码成本的相对大小。

## 统计边界

这是有限域完整枚举而非随机运行；不报告均值置信区间、p值或显著性。中位数只描述等权参数网格，不代表现实信道分布。编解码成本是合同输入，尚未由具体FEC库和终端硬件认证。

## 下一步

把Pareto选择结果接回第37天事件网络，针对每种机制实际执行擦除位置、ACK/NACK丢失和解码失败轨迹；特别验证FEC声明的`E`个擦除恢复能力和选择结果的截止时间等号边界。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")
    stats = "# Day38统计附录\n\n有限域全枚举，不使用抽样推断。主要比较单位为同一合同内的四机制配对结果。\n\n| 机制 | n | Pareto成员 | 被选择 | 最坏时延范围ms | 固定冗余范围bytes |\n|---|---:|---:|---:|---:|---:|\n"
    for mode, item in by_mode.items(): stats += f"| {mode} | {item['evaluations']} | {item['paretoMemberships']} | {item['selected']} | {item['worstLatencyMs']['min']}–{item['worstLatencyMs']['max']} | {item['nominalOverheadBytes']['min']}–{item['nominalOverheadBytes']['max']} |\n"
    stats += "\nPareto判据采用弱支配：另一机制在两个目标上均不差且至少一个严格更好时，本机制被支配。并列点全部保留。没有随机种子、重复测量或总体抽样，因此推断检验与效应量不适用。\n"
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Day38图表目录

## figure-01-pareto-membership.svg
- 目的：比较四机制在完整合同域中进入Pareto前沿的频率。
- 观察：计数反映机制在固定线长—最坏时延两目标下的非支配范围。
- 决策：只保留至少在部分合同中非支配的机制进入事件级验证。
- 边界：计数不是现实机制胜率；同一合同可有多个并列成员。

## figure-02-selection-by-deadline.svg
- 目的：显示截止时间如何改变确定性选择和拒绝数量。
- 观察：紧截止时间压缩可行域，并推动选择预置冗余机制。
- 决策：`deadlineMs`必须进入选择请求和签名绑定。
- 边界：每个截止时间432个等权合同，无误差条。

## figure-03-representative-pareto.svg
- 目的：在一个具体合同中直观看到固定线长与最坏时延的权衡。
- 观察：黑色描边点是非支配方案；右下方向以更多线长换更短时延。
- 决策：选择器应输出全部候选指标和Pareto标志，而非只返回单一模式。
- 边界：单个合同用于机制解释，不能代替全域计数。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    print(json.dumps({"profiles": len(selections), "selected": summary["selectedProfiles"], "rejected": summary["rejectedProfiles"], "pareto": pareto_counts, "selection": dict(selected_counts)}))


if __name__ == "__main__":
    main()
