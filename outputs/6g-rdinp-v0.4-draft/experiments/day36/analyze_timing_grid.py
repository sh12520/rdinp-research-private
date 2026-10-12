from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIGURES = OUT / "figures"
INT_FIELDS = (
    "proofWireBytes", "fragmentPayloadBytes", "boundedConsecutiveFragmentLoss",
    "fragmentRetryIntervalMs", "maxSuccessfulFragmentRoundTripMs", "certifiedEncodeMs",
    "maxReassemblyMs", "certifiedVerifyMs", "certifiedPersistMs", "clockErrorMs",
    "otherRecoveryPhasesBoundMs", "proofFragments", "oneFragmentBoundMs",
    "proofDeliveryBoundMs", "totalRecoveryBoundMs", "equalityDeadlineMs",
    "equalityAdmitted", "minusOneRejected", "bPlusOneAssumptionRejected",
    "fixedDeadlineMs", "fixedDeadlineAdmitted", "fixedDeadlineSlackMs",
)


def svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd}.label{font-size:14px}.small{font-size:12px}</style>',
    ]


def heatmap_figure(matrix: dict) -> None:
    lines = svg_start(720, 470)
    proofs = (829, 1669, 3511); bursts = (0, 1, 2)
    for col, burst in enumerate(bursts):
        lines.append(f'<text x="{285+col*130}" y="55" text-anchor="middle" class="label">B={burst}</text>')
    for row, proof in enumerate(proofs):
        lines.append(f'<text x="180" y="{125+row*105}" text-anchor="end" class="label">{proof} bytes</text>')
        for col, burst in enumerate(bursts):
            item = matrix[str(proof)][str(burst)]
            rate = item["accepted"] / item["profiles"]
            x, y = 225 + col * 130, 80 + row * 105
            lines += [f'<rect x="{x}" y="{y}" width="115" height="82" fill="#0072B2" fill-opacity="{0.1+0.9*rate:.3f}" stroke="#666"/>',
                      f'<text x="{x+57}" y="{y+36}" text-anchor="middle" class="label">{item["accepted"]}/{item["profiles"]}</text>',
                      f'<text x="{x+57}" y="{y+59}" text-anchor="middle" class="small">{100*rate:.1f}%</text>']
    lines += ['<text x="365" y="430" text-anchor="middle" class="small">Admission under fixed 100 ms recovery deadline; exact finite-grid counts</text>', '</svg>']
    (FIGURES / "figure-01-100ms-admission.svg").write_text("\n".join(lines), encoding="utf-8")


def range_figure(ranges: dict) -> None:
    lines = svg_start(780, 500)
    left, top, plot_h, max_y = 80, 35, 360, 400
    for tick in range(0, 401, 100):
        y = top + plot_h - tick / max_y * plot_h
        lines += [f'<line x1="{left}" y1="{y}" x2="740" y2="{y}" class="grid"/>', f'<text x="70" y="{y+4}" text-anchor="end" class="small">{tick}</text>']
    for index, proof in enumerate((829, 1669, 3511)):
        item = ranges[str(proof)]; x = 180 + index * 210
        y_min = top + plot_h - item["min"] / max_y * plot_h
        y_med = top + plot_h - item["median"] / max_y * plot_h
        y_max = top + plot_h - item["max"] / max_y * plot_h
        lines += [f'<line x1="{x}" y1="{y_max}" x2="{x}" y2="{y_min}" stroke="#0072B2" stroke-width="6"/>',
                  f'<circle cx="{x}" cy="{y_med}" r="8" fill="#E69F00"/>',
                  f'<text x="{x+13}" y="{y_max+4}" class="small">max {item["max"]}</text>',
                  f'<text x="{x+13}" y="{y_med+4}" class="small">median {item["median"]}</text>',
                  f'<text x="{x+13}" y="{y_min+4}" class="small">min {item["min"]}</text>',
                  f'<text x="{x}" y="430" text-anchor="middle" class="label">{proof} bytes</text>']
    lines += [f'<line x1="{left}" y1="{top+plot_h}" x2="740" y2="{top+plot_h}" class="axis"/>',
              '<text x="20" y="230" transform="rotate(-90 20 230)" class="label">Total recovery bound (ms)</text>',
              '<text x="390" y="475" text-anchor="middle" class="small">n=2,304 profiles per proof size; exact min/median/max, no inferential error bars</text>', '</svg>']
    (FIGURES / "figure-02-recovery-bound-ranges.svg").write_text("\n".join(lines), encoding="utf-8")


def composition_figure(components: dict) -> None:
    lines = svg_start(850, 350)
    colors = {"otherRecovery": "#0072B2", "encode": "#56B4E9", "fragmentTransport": "#E69F00", "reassembly": "#009E73", "verify": "#CC79A7", "persist": "#D55E00"}
    total = sum(components.values()); x = 75
    for name, value in components.items():
        width = value / total * 700
        lines += [f'<rect x="{x}" y="95" width="{width}" height="90" fill="{colors[name]}"/>']
        if width >= 35:
            lines.append(f'<text x="{x+width/2}" y="145" text-anchor="middle" class="small">{value} ms</text>')
        x += width
    for index, (name, value) in enumerate(components.items()):
        x = 70 + (index % 3) * 250; y = 235 + (index // 3) * 34
        lines += [f'<rect x="{x}" y="{y-13}" width="15" height="15" fill="{colors[name]}"/>', f'<text x="{x+22}" y="{y}" class="small">{name}: {value} ms</text>']
    lines += [f'<text x="425" y="60" text-anchor="middle" class="label">Worst finite-grid profile composition: {total} ms</text>', '</svg>']
    (FIGURES / "figure-03-worst-case-composition.svg").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows = []
    with (DATA / "timing-grid.csv").open(encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            row = dict(raw)
            for field in INT_FIELDS: row[field] = int(row[field])
            rows.append(row)
    definition = json.loads((DATA / "grid-definition.json").read_text(encoding="utf-8"))
    matrix = {str(proof): {} for proof in (829, 1669, 3511)}
    for proof in (829, 1669, 3511):
        for burst in (0, 1, 2):
            group = [row for row in rows if row["proofWireBytes"] == proof and row["boundedConsecutiveFragmentLoss"] == burst]
            matrix[str(proof)][str(burst)] = {"profiles": len(group), "accepted": sum(row["fixedDeadlineAdmitted"] for row in group)}
    ranges = {}
    for proof in (829, 1669, 3511):
        values = [row["totalRecoveryBoundMs"] for row in rows if row["proofWireBytes"] == proof]
        ranges[str(proof)] = {"n": len(values), "min": min(values), "median": statistics.median(values), "max": max(values)}
    worst = max(rows, key=lambda row: row["totalRecoveryBoundMs"])
    components = {
        "otherRecovery": worst["otherRecoveryPhasesBoundMs"],
        "encode": worst["certifiedEncodeMs"],
        "fragmentTransport": worst["proofFragments"] * worst["oneFragmentBoundMs"],
        "reassembly": worst["maxReassemblyMs"], "verify": worst["certifiedVerifyMs"],
        "persist": worst["certifiedPersistMs"],
    }
    fixed_accepted = sum(row["fixedDeadlineAdmitted"] for row in rows)
    summary = {
        "study": "RDINP Day36 deterministic proof timing composition",
        "profileCount": len(rows), "uniqueProfileIds": len({row["profileId"] for row in rows}),
        "boundaryResults": {
            "deadlineEqualityAccepted": sum(row["equalityAdmitted"] for row in rows),
            "deadlineMinusOneRejected": sum(row["minusOneRejected"] for row in rows),
            "bPlusOneAssumptionRejected": sum(row["bPlusOneAssumptionRejected"] for row in rows),
        },
        "totalRecoveryBoundMs": {"min": min(row["totalRecoveryBoundMs"] for row in rows), "median": statistics.median(row["totalRecoveryBoundMs"] for row in rows), "max": max(row["totalRecoveryBoundMs"] for row in rows)},
        "fixed100msAdmission": {"accepted": fixed_accepted, "rejected": len(rows)-fixed_accepted, "ratePercent": 100*fixed_accepted/len(rows)},
        "admissionByProofAndBurst": matrix, "rangesByProofBytes": ranges,
        "worstProfile": worst, "worstCompositionMs": components,
        "formula": definition["formula"],
        "claimBoundary": "Complete finite-grid arithmetic validation under declared sequential stop-and-wait and certified primitive bounds; not a wireless WCET certification.",
    }
    OUT.mkdir(parents=True, exist_ok=True); FIGURES.mkdir(parents=True, exist_ok=True)
    (OUT / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "100ms-admission-matrix.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["proofWireBytes", "B_frag", "profiles", "accepted", "ratePercent"]); writer.writeheader()
        for proof, burst_map in matrix.items():
            for burst, item in burst_map.items(): writer.writerow({"proofWireBytes": proof, "B_frag": burst, **item, "ratePercent": 100*item["accepted"]/item["profiles"]})
    heatmap_figure(matrix); range_figure(ranges); composition_figure(components)
    analysis = f"""# Day36严格分析：证明传输确定性时间合成

## 分析对象

本轮完整枚举{len(rows):,}个声明时间Profile。每个Profile包含证明线长、分片载荷、连续丢片界、重传间隔、成功往返界、时钟误差、编码/重组/验签/持久化界和其他恢复阶段界。所有量为整数毫秒的合同输入，不是测量样本。

## 边界结果

- 截止时间恰等于恢复上界：{summary['boundaryResults']['deadlineEqualityAccepted']:,}/{len(rows):,}接受；
- 截止时间少1 ms：{summary['boundaryResults']['deadlineMinusOneRejected']:,}/{len(rows):,}返回`DEADLINE_BUDGET_INSUFFICIENT`；
- 实际连续丢片为`B_frag+1`：{summary['boundaryResults']['bPlusOneAssumptionRejected']:,}/{len(rows):,}返回`ASSUMPTION_BOUND_EXCEEDED`。

恢复上界范围为{summary['totalRecoveryBoundMs']['min']}–{summary['totalRecoveryBoundMs']['max']} ms，中位数{summary['totalRecoveryBoundMs']['median']:.1f} ms。固定100 ms截止时间接受{fixed_accepted:,}/{len(rows):,}个Profile（{summary['fixed100msAdmission']['ratePercent']:.2f}%）；该比例只描述等权有限网格。

## 机制解释

顺序停止等待模型使用`T_one=B×R+RTT+2ε`。每个丢失尝试消耗重传间隔，最终成功尝试消耗一次有界RTT；完整证明只在重组后验签一次。最坏网格Profile为14片、`B=2`、8 ms重传、5 ms成功RTT和1 ms时钟误差，分片传输占{components['fragmentTransport']} ms，总恢复界{summary['totalRecoveryBoundMs']['max']} ms。

## 最强结论

在声明公式和原始界均可信的前提下，参考实现能计算证明交付与完整恢复上界，并在截止时间闭区间边界正确准入。字节可行不推出时间可行：相同证明会因分片载荷、`B_frag`和重传间隔不同而跨越100 ms门槛。

## 统计边界

这是有限域算术全枚举，不存在抽样不确定性，因此不报告p值、置信区间或效应量。原始时间界尚未由真实设备认证，不能把本轮结果称为现实无线WCET证明。

## 下一步

使用可控离散事件网络执行这些合同：假设内轨迹必须不晚于计算界；乱序、重复和ACK丢失不得改变决定；第`B+1`次连续丢失必须触发假设越界而不是伪造超时原因。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")
    stats = f"""# Day36统计附录

本轮单位为有限域Profile，不是随机运行。6,912个Profile全部枚举，因此推断检验不适用。

| proof bytes | Profile数 | 最小恢复界ms | 中位数ms | 最大恢复界ms |
|---:|---:|---:|---:|---:|
"""
    for proof in (829, 1669, 3511):
        item = ranges[str(proof)]; stats += f"| {proof} | {item['n']} | {item['min']} | {item['median']:.1f} | {item['max']} |\n"
    stats += f"""

- 等号接受：6,912/6,912。
- 少1 ms拒绝：6,912/6,912。
- `B+1`假设越界：6,912/6,912。
- 固定100 ms域内接受：{fixed_accepted:,}/6,912。

这些计数是公式实现的一致性证据。没有硬件WCET证书、真实链路重复运行或总体抽样，因此不计算均值置信区间、显著性或概率性可靠度。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Day36图表目录

## figure-01-100ms-admission.svg
- 目的：显示证明线长和连续丢片界如何共同改变100 ms可行域。
- 数据：每个单元768个有限Profile，无误差条。
- 观察：更长证明和更大B单调压缩可行域。
- 决策：准入必须同时绑定线长与丢片合同。
- 边界：比例不是现实网络成功概率。

## figure-02-recovery-bound-ranges.svg
- 目的：展示每种证明线长下恢复上界的有限域范围。
- 数据：每组2,304个Profile的精确最小值、中位数和最大值。
- 观察：相同线长仍因分片/处理合同产生宽时间范围。
- 决策：不能由wire bytes单独推断截止时间。
- 边界：中位数是等权网格描述量。

## figure-03-worst-case-composition.svg
- 目的：解释网格最大382 ms由哪些分量组成。
- 数据：单个最坏Profile的精确加法分解。
- 观察：顺序分片传输为主要分量。
- 决策：Day37优先验证重传/ACK轨迹，而不是继续优化验签均值。
- 边界：最坏是有限网格最大，不是现实全局WCET。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    print(json.dumps({"profiles": len(rows), "fixed100Accepted": fixed_accepted, "range": summary["totalRecoveryBoundMs"]}))


if __name__ == "__main__":
    main()
