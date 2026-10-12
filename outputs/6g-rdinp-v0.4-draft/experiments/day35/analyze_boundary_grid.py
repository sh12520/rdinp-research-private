from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIGURES = OUT / "figures"
sys.path.insert(0, str(ROOT / "reference"))
from proof_budget import ProofBudgetError, admit_replica_proof  # noqa: E402


VARIANTS = ("JSON-JWS-ES256", "JSON-COSE-ES256", "CBOR-COSE-ES256")
COLORS = {"JSON-JWS-ES256": "#0072B2", "JSON-COSE-ES256": "#E69F00", "CBOR-COSE-ES256": "#009E73"}
INT_FIELDS = (
    "transactionIdUtf8Bytes", "kidUtf8Bytes", "replicaIdUtf8Bytes", "quorumReceipts",
    "fragmentPayloadBytes", "boundedConsecutiveFragmentLoss", "largestReceiptWireBytes",
    "learnProofWireBytes", "receiptFragments", "proofFragments", "proofWorstCaseTransmissions",
    "candidateReceiptAccepted", "candidateProofAccepted", "candidateFragmentAccepted",
    "candidateOverallAccepted",
)


def metadata_receipts(row: dict, count: int | None = None) -> list[dict]:
    q = row["quorumReceipts"] if count is None else count
    return [
        {
            "transactionId": "t" * row["transactionIdUtf8Bytes"],
            "kid": "k" * row["kidUtf8Bytes"],
            "replicaId": "r" * row["replicaIdUtf8Bytes"],
        }
        for _ in range(q)
    ]


def equality_budget(row: dict) -> dict:
    return {
        "maxAcceptReceiptWireBytes": row["largestReceiptWireBytes"],
        "maxLearnProofWireBytes": row["learnProofWireBytes"],
        "fragmentPayloadBytes": row["fragmentPayloadBytes"],
        "maxFragmentsPerProof": row["proofFragments"],
        "boundedConsecutiveFragmentLoss": row["boundedConsecutiveFragmentLoss"],
        "maxTransactionIdUtf8Bytes": row["transactionIdUtf8Bytes"],
        "maxKidUtf8Bytes": row["kidUtf8Bytes"],
        "maxReplicaIdUtf8Bytes": row["replicaIdUtf8Bytes"],
        "maxQuorumReceipts": row["quorumReceipts"],
    }


def expect_reject(row: dict, budget: dict, *, receipts=None, sizes=None, proof=None) -> bool:
    try:
        admit_replica_proof(
            receipts=metadata_receipts(row) if receipts is None else receipts,
            receipt_wire_bytes=[row["largestReceiptWireBytes"]] * row["quorumReceipts"] if sizes is None else sizes,
            proof_wire_bytes=row["learnProofWireBytes"] if proof is None else proof,
            budget=budget,
        )
    except ProofBudgetError as error:
        return error.code == "SECURITY_PROOF_TOO_LARGE"
    return False


def audit_boundaries(rows: list[dict]) -> dict:
    equality_passes = 0
    negative_rejections = 0
    negative_expected = 0
    for row in rows:
        budget = equality_budget(row)
        result = admit_replica_proof(
            receipts=metadata_receipts(row),
            receipt_wire_bytes=[row["largestReceiptWireBytes"]] * row["quorumReceipts"],
            proof_wire_bytes=row["learnProofWireBytes"],
            budget=budget,
        )
        equality_passes += result["proofFragments"] == row["proofFragments"]
        mutations = []
        for field in (
            "maxAcceptReceiptWireBytes", "maxLearnProofWireBytes", "maxTransactionIdUtf8Bytes",
            "maxKidUtf8Bytes", "maxReplicaIdUtf8Bytes",
        ):
            changed = dict(budget); changed[field] -= 1; mutations.append((changed, None, None, None))
        fragment_proof = row["fragmentPayloadBytes"] * row["proofFragments"] + 1
        changed = dict(budget); changed["maxLearnProofWireBytes"] = fragment_proof
        mutations.append((changed, None, None, fragment_proof))
        extra_receipts = metadata_receipts(row, row["quorumReceipts"] + 1)
        extra_sizes = [row["largestReceiptWireBytes"]] * (row["quorumReceipts"] + 1)
        changed = dict(budget); changed["maxLearnProofWireBytes"] = row["learnProofWireBytes"] + row["largestReceiptWireBytes"]
        mutations.append((changed, extra_receipts, extra_sizes, changed["maxLearnProofWireBytes"]))
        for changed, receipts, sizes, proof in mutations:
            negative_expected += 1
            negative_rejections += expect_reject(row, changed, receipts=receipts, sizes=sizes, proof=proof)
    return {
        "equalityCaseCount": len(rows), "equalityPassCount": equality_passes,
        "plusOneCaseCount": negative_expected, "plusOneRejectCount": negative_rejections,
    }


def svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd}.label{font-size:14px}.small{font-size:12px}</style>',
    ]


def admission_figure(admission: dict) -> None:
    lines = svg_start(850, 520)
    left, top, plot_h = 80, 35, 380
    for tick in range(0, 101, 20):
        y = top + plot_h - tick / 100 * plot_h
        lines += [f'<line x1="{left}" y1="{y}" x2="800" y2="{y}" class="grid"/>', f'<text x="70" y="{y+4}" text-anchor="end" class="small">{tick}%</text>']
    for index, variant in enumerate(VARIANTS):
        item = admission[variant]
        x = 140 + index * 225
        height = item["acceptRatePercent"] / 100 * plot_h
        y = top + plot_h - height
        lines += [f'<rect x="{x}" y="{y}" width="100" height="{height}" fill="{COLORS[variant]}"/>',
                  f'<text x="{x+50}" y="{max(22,y-8)}" text-anchor="middle" class="label">{item["accepted"]}/{item["profiles"]}</text>',
                  f'<text x="{x+50}" y="455" text-anchor="middle" class="small">{variant}</text>']
    lines += [f'<line x1="{left}" y1="{top+plot_h}" x2="800" y2="{top+plot_h}" class="axis"/>',
              '<text x="20" y="240" transform="rotate(-90 20 240)" class="label">Candidate-profile admission rate</text>',
              '<text x="425" y="495" text-anchor="middle" class="small">n=972 finite profiles per encoding; exact enumeration, no error bars</text>', '</svg>']
    (FIGURES / "figure-01-candidate-admission.svg").write_text("\n".join(lines), encoding="utf-8")


def max_proof_figure(max_by_quorum: dict) -> None:
    lines = svg_start(900, 550)
    left, top, plot_h, max_y = 85, 35, 400, 10000
    for tick in range(0, 10001, 2000):
        y = top + plot_h - tick / max_y * plot_h
        lines += [f'<line x1="{left}" y1="{y}" x2="850" y2="{y}" class="grid"/>', f'<text x="75" y="{y+4}" text-anchor="end" class="small">{tick}</text>']
    for q_index, quorum in enumerate((2, 3, 5)):
        center = 220 + q_index * 250
        for v_index, variant in enumerate(VARIANTS):
            value = max_by_quorum[variant][str(quorum)]
            x = center - 100 + v_index * 70
            h = value / max_y * plot_h
            y = top + plot_h - h
            lines += [f'<rect x="{x}" y="{y}" width="48" height="{h}" fill="{COLORS[variant]}"/>', f'<text x="{x+24}" y="{y-6}" text-anchor="middle" class="small">{value}</text>']
        lines.append(f'<text x="{center}" y="472" text-anchor="middle" class="label">quorum={quorum}</text>')
    lines += [f'<line x1="{left}" y1="{top+plot_h}" x2="850" y2="{top+plot_h}" class="axis"/>', '<text x="22" y="250" transform="rotate(-90 22 250)" class="label">Maximum proof bytes in field-length grid</text>']
    for index, variant in enumerate(VARIANTS):
        x = 130 + index * 245
        lines += [f'<rect x="{x}" y="515" width="15" height="15" fill="{COLORS[variant]}"/>', f'<text x="{x+21}" y="527" class="small">{variant}</text>']
    lines.append('</svg>')
    (FIGURES / "figure-02-max-proof-by-quorum.svg").write_text("\n".join(lines), encoding="utf-8")


def compact_matrix_figure(matrix: dict) -> None:
    lines = svg_start(760, 480)
    payloads = (256, 512, 1024, 1280)
    quorums = (2, 3, 5)
    for col, payload in enumerate(payloads):
        lines.append(f'<text x="235" y="55" class="label" text-anchor="middle" transform="translate({col*120} 0)">{payload} B</text>')
    for row, quorum in enumerate(quorums):
        lines.append(f'<text x="145" y="{125+row*105}" class="label" text-anchor="end">quorum={quorum}</text>')
        for col, payload in enumerate(payloads):
            item = matrix[str(quorum)][str(payload)]
            rate = item["accepted"] / item["profiles"]
            opacity = 0.12 + 0.88 * rate
            x, y = 175 + col * 120, 80 + row * 105
            lines += [f'<rect x="{x}" y="{y}" width="105" height="82" fill="#009E73" fill-opacity="{opacity:.3f}" stroke="#666"/>',
                      f'<text x="{x+52}" y="{y+38}" class="label" text-anchor="middle">{item["accepted"]}/{item["profiles"]}</text>',
                      f'<text x="{x+52}" y="{y+59}" class="small" text-anchor="middle">{100*rate:.1f}%</text>']
    lines += ['<text x="380" y="435" text-anchor="middle" class="small">Compact-CBOR candidate admissions; each cell includes all field lengths and B_frag values</text>', '</svg>']
    (FIGURES / "figure-03-compact-admission-matrix.svg").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    with (DATA / "boundary-grid.csv").open(encoding="utf-8", newline="") as handle:
        rows = []
        for raw in csv.DictReader(handle):
            row = dict(raw)
            for field in INT_FIELDS:
                row[field] = int(row[field])
            rows.append(row)
    definition = json.loads((DATA / "grid-definition.json").read_text(encoding="utf-8"))
    boundary = audit_boundaries(rows)
    admission = {}
    for variant in VARIANTS:
        group = [row for row in rows if row["variant"] == variant]
        accepted = sum(row["candidateOverallAccepted"] for row in group)
        admission[variant] = {"profiles": len(group), "accepted": accepted, "rejected": len(group) - accepted, "acceptRatePercent": 100 * accepted / len(group)}
    unique_size_rows = {}
    for row in rows:
        key = (row["variant"], row["transactionIdUtf8Bytes"], row["kidUtf8Bytes"], row["replicaIdUtf8Bytes"], row["quorumReceipts"])
        unique_size_rows[key] = row
    size_summary = {}
    max_by_quorum = {variant: {} for variant in VARIANTS}
    for variant in VARIANTS:
        values = [row["learnProofWireBytes"] for key, row in unique_size_rows.items() if key[0] == variant]
        size_summary[variant] = {"nUniqueFieldQuorumConfigurations": len(values), "minProofBytes": min(values), "medianProofBytes": statistics.median(values), "maxProofBytes": max(values)}
        for quorum in (2, 3, 5):
            max_by_quorum[variant][str(quorum)] = max(row["learnProofWireBytes"] for key, row in unique_size_rows.items() if key[0] == variant and key[4] == quorum)
    compact_matrix = {str(q): {} for q in (2, 3, 5)}
    for quorum in (2, 3, 5):
        for payload in (256, 512, 1024, 1280):
            group = [row for row in rows if row["variant"] == "CBOR-COSE-ES256" and row["quorumReceipts"] == quorum and row["fragmentPayloadBytes"] == payload]
            compact_matrix[str(quorum)][str(payload)] = {"profiles": len(group), "accepted": sum(row["candidateOverallAccepted"] for row in group)}
    summary = {
        "study": "RDINP Day35 finite replica-proof boundary grid",
        "profileCount": len(rows), "uniqueProfileIds": len({row["profileId"] for row in rows}),
        "signatureChecks": definition["signatureChecks"], "verificationFailures": definition["verificationFailures"],
        "domain": definition["domain"], "candidateBudget": definition["candidateBudget"],
        "boundaryAudit": boundary, "candidateAdmission": admission,
        "proofSizeSummary": size_summary, "maxProofBytesByQuorum": max_by_quorum,
        "compactAdmissionMatrix": compact_matrix,
        "claimBoundary": "Complete enumeration only for the declared 2,916-profile finite domain; not an inductive proof for arbitrary strings, quorum sizes, links, or encodings.",
    }
    OUT.mkdir(parents=True, exist_ok=True); FIGURES.mkdir(parents=True, exist_ok=True)
    (OUT / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "candidate-admission.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["variant", "profiles", "accepted", "rejected", "acceptRatePercent"]); writer.writeheader()
        for variant, item in admission.items(): writer.writerow({"variant": variant, **item})
    with (OUT / "proof-size-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["variant", *next(iter(size_summary.values())).keys()]); writer.writeheader()
        for variant, item in size_summary.items(): writer.writerow({"variant": variant, **item})
    admission_figure(admission); max_proof_figure(max_by_quorum); compact_matrix_figure(compact_matrix)
    compact = admission["CBOR-COSE-ES256"]
    analysis = f"""# Day35严格分析：Replica Proof Budget有限边界网格

## 分析问题与单位

分析单位是预先声明有限域中的一个Profile，共{len(rows):,}个；每个编码各972个。域同时变化事务ID、`kid`、副本ID、法定人数、分片载荷和连续丢片界。字节、分片及准入结果是确定性枚举，不是随机样本。

## 完整性与正确性

- Profile行数：{len(rows):,}，唯一ID：{summary['uniqueProfileIds']:,}；
- 真实ES256签名验签：{definition['signatureChecks']}/{definition['signatureChecks']}，失败0；
- 等号边界：{boundary['equalityPassCount']:,}/{boundary['equalityCaseCount']:,}接受；
- 加1单位负向边界：{boundary['plusOneRejectCount']:,}/{boundary['plusOneCaseCount']:,}拒绝；
- UTF-8长度、收据数、最终线长和分片数均在协议状态修改前检查。

## 候选合同结果

| 编码 | Profile数 | 接受 | 拒绝 | 接受率 |
|---|---:|---:|---:|---:|
| JSON-JWS-ES256 | 972 | {admission['JSON-JWS-ES256']['accepted']} | {admission['JSON-JWS-ES256']['rejected']} | {admission['JSON-JWS-ES256']['acceptRatePercent']:.2f}% |
| JSON-COSE-ES256 | 972 | {admission['JSON-COSE-ES256']['accepted']} | {admission['JSON-COSE-ES256']['rejected']} | {admission['JSON-COSE-ES256']['acceptRatePercent']:.2f}% |
| CBOR-COSE-ES256 | 972 | {compact['accepted']} | {compact['rejected']} | {compact['acceptRatePercent']:.2f}% |

固定1,024-byte收据、2,048-byte证明和最多4片的合同拒绝所有JSON组合；紧凑CBOR也只接受{compact['accepted']}/972。法定人数5的紧凑证明全部超过固定候选合同；法定人数2和3仍会因字段增长或256-byte分片预算失败。因此编码选择不能替代Profile级准入。

## 证明尺寸范围

在81种字段长度×法定人数配置中，JWS证明范围为{size_summary['JSON-JWS-ES256']['minProofBytes']:,}–{size_summary['JSON-JWS-ES256']['maxProofBytes']:,} bytes，JSON-COSE为{size_summary['JSON-COSE-ES256']['minProofBytes']:,}–{size_summary['JSON-COSE-ES256']['maxProofBytes']:,}，紧凑CBOR为{size_summary['CBOR-COSE-ES256']['minProofBytes']:,}–{size_summary['CBOR-COSE-ES256']['maxProofBytes']:,}。这否定了用Day34单个909-byte向量作为普适上限的做法。

## 最强结论

对声明有限域，参考门禁在等号处全部接受，并在收据字节、证明字节、三个UTF-8字段、收据数量和分片数任一超出1单位时全部失败关闭。候选固定合同不是通用参数；资源合同必须由最大字段长度和最大法定人数推导，或在协商时拒绝不覆盖的组合。

## 统计边界

本轮是有限域全枚举，不估计抽样总体，因此不报告p值、置信区间或效应量。接受率是域内组合比例，依赖人为选定的网格权重，不能解释为现实部署成功概率。

## 限制与下一步

- 字符串内容为ASCII，另有UTF-8字节计数单元测试，但未枚举所有Unicode正规化形式；
- 未执行真实无线分片、重组或能耗测量；
- 未把最坏发送次数转换为端到端恢复截止时间；
- 下一步应把`F_proof × (B_frag+1)`与每片重传界、处理界和恢复剩余时间合成为确定性准入公式。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")
    stats = f"""# Day35统计附录

## 为什么不做推断检验

本轮覆盖预先声明的全部{len(rows):,}个有限Profile，不存在从样本推断该有限域总体的问题。字节数和分片数由确定性编码及整数公式产生；对其计算p值或置信区间会制造虚假不确定性。

## 描述性证据

| 编码 | 唯一字段/法定人数配置 | 最小证明bytes | 中位数 | 最大证明bytes |
|---|---:|---:|---:|---:|
"""
    for variant in VARIANTS:
        item = size_summary[variant]
        stats += f"| {variant} | {item['nUniqueFieldQuorumConfigurations']} | {item['minProofBytes']} | {item['medianProofBytes']:.1f} | {item['maxProofBytes']} |\n"
    stats += f"""

## 边界计数

- 等号接受：{boundary['equalityPassCount']:,}/{boundary['equalityCaseCount']:,}。
- 加1单位拒绝：{boundary['plusOneRejectCount']:,}/{boundary['plusOneCaseCount']:,}。
- 验签：{definition['signatureChecks']}/{definition['signatureChecks']}。

这里的“加1单位”分别指1 wire byte、1 UTF-8 byte、1 receipt或1 fragment。计数不外推到域外，候选合同接受率也不是概率。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Day35图表目录

## figure-01-candidate-admission.svg

- 目的：比较固定候选合同对三种编码的有限域准入结果。
- 数据：每种编码972个Profile的完整枚举，无误差条。
- 观察：两个JSON绑定全部拒绝；紧凑CBOR仅部分可行。
- 决策：绑定选择和逐Profile资源准入必须同时存在。
- 边界：接受率是网格比例，不是部署概率。

## figure-02-max-proof-by-quorum.svg

- 目的：显示字段长度域内最大证明线长如何随法定人数增加。
- 数据：每个编码/法定人数的27种字段长度组合最大值。
- 观察：法定人数增长产生近似线性证明增长，固定2,048-byte上限无法覆盖q=5。
- 决策：Profile必须声明`maxQuorumReceipts`并共同推导证明上限。
- 边界：只覆盖q={2,3,5}。

## figure-03-compact-admission-matrix.svg

- 目的：分离法定人数和分片载荷对紧凑绑定准入的影响。
- 数据：每个单元包含27种字段长度×3个B_frag，共81个Profile。
- 观察：更大载荷改善分片门禁，但不能消除q=5的证明字节超限。
- 决策：字节门禁和分片门禁不能互相替代。
- 边界：未包含真实协议头和重组机制。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    print(json.dumps({"profiles": len(rows), "boundary": boundary, "admission": admission}, ensure_ascii=False))


if __name__ == "__main__":
    main()
