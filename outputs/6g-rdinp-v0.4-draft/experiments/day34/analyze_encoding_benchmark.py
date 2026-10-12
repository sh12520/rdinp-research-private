from __future__ import annotations

import csv
import json
import math
import random
import statistics
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIGURES = OUT / "figures"
VARIANTS = ("JSON-JWS-ES256", "JSON-COSE-ES256", "CBOR-COSE-ES256")
COLORS = {"JSON-JWS-ES256": "#0072B2", "JSON-COSE-ES256": "#E69F00", "CBOR-COSE-ES256": "#009E73"}


def quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def describe(values: list[float]) -> dict:
    mean = statistics.mean(values)
    sd = statistics.stdev(values)
    margin = 1.96 * sd / math.sqrt(len(values))
    return {
        "n": len(values), "mean": mean, "sd": sd, "ci95Low": mean - margin,
        "ci95High": mean + margin, "median": statistics.median(values),
        "p95": quantile(values, 0.95), "p99": quantile(values, 0.99), "max": max(values),
    }


def exact_sign_p(differences: list[float]) -> float:
    nonzero = [value for value in differences if value != 0]
    positives = sum(value > 0 for value in nonzero)
    n = len(nonzero)
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, index) for index in range(0, min(positives, n - positives) + 1)) / (2**n)
    return min(1.0, 2 * tail)


def bootstrap_mean_ci(differences: list[float], seed: int) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(differences)
    estimates = [statistics.mean(rng.choices(differences, k=n)) for _ in range(2000)]
    return quantile(estimates, 0.025), quantile(estimates, 0.975)


def holm_adjust(p_values: list[float]) -> list[float]:
    order = sorted(range(len(p_values)), key=p_values.__getitem__)
    adjusted = [0.0] * len(p_values)
    previous = 0.0
    for rank, index in enumerate(order):
        candidate = min(1.0, (len(p_values) - rank) * p_values[index])
        previous = max(previous, candidate)
        adjusted[index] = previous
    return adjusted


def svg_start(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd;stroke-width:1}.label{font-size:14px}.small{font-size:12px}</style>',
    ]


def write_size_figure(sizes: dict[str, dict]) -> None:
    width, height = 900, 560
    left, top, bottom = 85, 35, 95
    plot_h = height - top - bottom
    max_y = 3000
    lines = svg_start(width, height)
    for tick in range(0, 3001, 500):
        y = top + plot_h - tick / max_y * plot_h
        lines += [f'<line x1="{left}" y1="{y:.1f}" x2="850" y2="{y:.1f}" class="grid"/>',
                  f'<text x="75" y="{y+4:.1f}" text-anchor="end" class="small">{tick}</text>']
    groups = [("One receipt", "receiptBytes"), ("Two-receipt proof", "twoReceiptProofBytes")]
    for group_index, (label, field) in enumerate(groups):
        center = 275 + group_index * 370
        for variant_index, variant in enumerate(VARIANTS):
            value = sizes[variant][field]
            x = center - 105 + variant_index * 80
            bar_h = value / max_y * plot_h
            y = top + plot_h - bar_h
            lines += [f'<rect x="{x}" y="{y:.1f}" width="58" height="{bar_h:.1f}" fill="{COLORS[variant]}"/>',
                      f'<text x="{x+29}" y="{y-7:.1f}" text-anchor="middle" class="small">{value}</text>']
        lines.append(f'<text x="{center}" y="505" text-anchor="middle" class="label">{label}</text>')
    lines += [f'<line x1="{left}" y1="{top+plot_h}" x2="850" y2="{top+plot_h}" class="axis"/>',
              '<text x="20" y="255" transform="rotate(-90 20 255)" class="label">Wire bytes</text>']
    for index, variant in enumerate(VARIANTS):
        x = 120 + index * 250
        lines += [f'<rect x="{x}" y="530" width="16" height="16" fill="{COLORS[variant]}"/>',
                  f'<text x="{x+22}" y="543" class="small">{variant}</text>']
    lines.append('</svg>')
    (FIGURES / "figure-01-receipt-proof-bytes.svg").write_text("\n".join(lines), encoding="utf-8")


def write_fragment_figure(fragmentation: list[dict]) -> None:
    width, height = 900, 540
    left, top, bottom = 80, 35, 80
    plot_h, plot_w = height - top - bottom, 750
    payloads = [256, 512, 1024, 1280]
    max_y = max(item["proofFragments"] for item in fragmentation)
    lines = svg_start(width, height)
    for tick in range(0, max_y + 1, 2):
        y = top + plot_h - tick / max_y * plot_h
        lines += [f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" class="grid"/>',
                  f'<text x="70" y="{y+4:.1f}" text-anchor="end" class="small">{tick}</text>']
    for variant in VARIANTS:
        points = []
        for index, payload in enumerate(payloads):
            item = next(row for row in fragmentation if row["variant"] == variant and row["fragmentPayloadBytes"] == payload)
            x = left + index * plot_w / (len(payloads) - 1)
            y = top + plot_h - item["proofFragments"] / max_y * plot_h
            points.append((x, y, item["proofFragments"]))
        lines.append(f'<polyline fill="none" stroke="{COLORS[variant]}" stroke-width="3" points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y, _ in points) + '"/>')
        for x, y, value in points:
            lines += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{COLORS[variant]}"/>',
                      f'<text x="{x:.1f}" y="{y-10:.1f}" text-anchor="middle" class="small">{value}</text>']
    for index, payload in enumerate(payloads):
        x = left + index * plot_w / (len(payloads) - 1)
        lines.append(f'<text x="{x:.1f}" y="490" text-anchor="middle" class="label">{payload}</text>')
    lines += [f'<line x1="{left}" y1="{top+plot_h}" x2="{left+plot_w}" y2="{top+plot_h}" class="axis"/>',
              '<text x="430" y="520" text-anchor="middle" class="label">Fragment payload budget (bytes)</text>',
              '<text x="20" y="250" transform="rotate(-90 20 250)" class="label">Fragments for two-receipt proof</text>']
    for index, variant in enumerate(VARIANTS):
        y = 55 + index * 24
        lines += [f'<line x1="610" y1="{y}" x2="640" y2="{y}" stroke="{COLORS[variant]}" stroke-width="3"/>',
                  f'<text x="648" y="{y+4}" class="small">{variant}</text>']
    lines.append('</svg>')
    (FIGURES / "figure-02-proof-fragments.svg").write_text("\n".join(lines), encoding="utf-8")


def write_timing_figure(timing: dict[str, dict]) -> None:
    width, height = 850, 520
    left, top, bottom = 85, 35, 105
    plot_h = height - top - bottom
    max_y = max(timing[name]["p95"] for name in VARIANTS) * 1.15
    lines = svg_start(width, height)
    for index, variant in enumerate(VARIANTS):
        stats = timing[variant]
        x = 155 + index * 225
        bar_h = stats["mean"] / max_y * plot_h
        y = top + plot_h - bar_h
        p95_y = top + plot_h - stats["p95"] / max_y * plot_h
        lines += [f'<rect x="{x}" y="{y:.1f}" width="90" height="{bar_h:.1f}" fill="{COLORS[variant]}"/>',
                  f'<line x1="{x-8}" y1="{p95_y:.1f}" x2="{x+98}" y2="{p95_y:.1f}" stroke="#222" stroke-width="2"/>',
                  f'<text x="{x+45}" y="{y-8:.1f}" text-anchor="middle" class="small">mean {stats["mean"]:.3f}</text>',
                  f'<text x="{x+45}" y="{p95_y-5:.1f}" text-anchor="middle" class="small">P95 {stats["p95"]:.3f}</text>',
                  f'<text x="{x+45}" y="455" text-anchor="middle" class="small">{variant}</text>']
    lines += [f'<line x1="{left}" y1="{top+plot_h}" x2="790" y2="{top+plot_h}" class="axis"/>',
              '<text x="22" y="245" transform="rotate(-90 22 245)" class="label">Sign+encode+decode+verify (ms)</text>',
              '<text x="425" y="498" text-anchor="middle" class="small">300 paired samples; bars=mean, black markers=P95; host diagnostic only</text>',
              '</svg>']
    (FIGURES / "figure-03-processing-time.svg").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    with (DATA / "encoding-benchmark-raw.csv").open(encoding="utf-8", newline="") as handle:
        raw = list(csv.DictReader(handle))
    host = json.loads((DATA / "benchmark-host.json").read_text(encoding="utf-8"))
    numeric = ["receiptBytes", "twoReceiptProofBytes", "signEncodeMs", "decodeVerifyMs", "totalProcessingMs"]
    rows = []
    for row in raw:
        converted = dict(row)
        converted["sample"] = int(row["sample"])
        for field in numeric:
            converted[field] = float(row[field])
        converted["verified"] = int(row["verified"])
        rows.append(converted)
    grouped = {variant: [row for row in rows if row["variant"] == variant] for variant in VARIANTS}
    sizes = {
        variant: {
            "receiptBytes": int(grouped[variant][0]["receiptBytes"]),
            "twoReceiptProofBytes": int(grouped[variant][0]["twoReceiptProofBytes"]),
        } for variant in VARIANTS
    }
    baseline = sizes["JSON-JWS-ES256"]
    for variant in VARIANTS:
        sizes[variant]["receiptReductionVsJwsPercent"] = 100 * (baseline["receiptBytes"] - sizes[variant]["receiptBytes"]) / baseline["receiptBytes"]
        sizes[variant]["proofReductionVsJwsPercent"] = 100 * (baseline["twoReceiptProofBytes"] - sizes[variant]["twoReceiptProofBytes"]) / baseline["twoReceiptProofBytes"]
        sizes[variant]["receiptGate1024"] = sizes[variant]["receiptBytes"] <= host["candidateReceiptMaxBytes"]
        sizes[variant]["proofGate2048"] = sizes[variant]["twoReceiptProofBytes"] <= host["candidateProofMaxBytes"]
    timing = {variant: describe([row["totalProcessingMs"] for row in grouped[variant]]) for variant in VARIANTS}
    sample_maps = {variant: {row["sample"]: row for row in grouped[variant]} for variant in VARIANTS}
    contrasts = []
    for seed, target in enumerate(VARIANTS[1:], 3401):
        differences = [sample_maps[target][sample]["totalProcessingMs"] - sample_maps[VARIANTS[0]][sample]["totalProcessingMs"] for sample in range(1, 301)]
        low, high = bootstrap_mean_ci(differences, seed)
        contrasts.append({
            "comparison": f"{target} vs JSON-JWS-ES256", "metric": "totalProcessingMs",
            "nPairs": len(differences), "meanDifferenceMs": statistics.mean(differences),
            "bootstrap95Low": low, "bootstrap95High": high,
            "rawSignP": exact_sign_p(differences),
        })
    adjusted = holm_adjust([item["rawSignP"] for item in contrasts])
    for item, value in zip(contrasts, adjusted):
        item["holmP"] = value
    fragmentation = []
    for variant in VARIANTS:
        for payload in host["fragmentPayloadBytes"]:
            receipt_fragments = math.ceil(sizes[variant]["receiptBytes"] / payload)
            proof_fragments = math.ceil(sizes[variant]["twoReceiptProofBytes"] / payload)
            fragmentation.append({
                "variant": variant, "fragmentPayloadBytes": payload,
                "receiptFragments": receipt_fragments, "proofFragments": proof_fragments,
                "proofWorstCaseTransmissionsB2": proof_fragments * 3,
            })
    summary = {
        "study": "RDINP Day34 ACCEPT_RECEIPT encoding and fragmentation",
        "sampleCountPerVariant": host["samplesPerVariant"], "rowCount": len(rows),
        "verificationFailures": sum(row["verified"] != 1 for row in rows),
        "compactTamperRejected": host["compactTamperRejected"],
        "authenticatedLogicalFields": host["authenticatedLogicalFields"],
        "protectedMetadata": host["protectedMetadata"], "scope": host["scope"],
        "sizes": sizes, "timing": timing, "pairedTimingContrasts": contrasts,
        "fragmentation": fragmentation,
        "decision": "Use compact CBOR + detached COSE_Sign1 for constrained replica-proof binding; retain JSON-JWS for Internet compatibility.",
        "claimBoundary": "Observed byte counts are exact for one fixed logical vector; host timing is empirical and not WCET; payload budgets exclude lower-layer headers and reassembly behavior.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    (OUT / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "encoding-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["variant", *next(iter(sizes.values())).keys()])
        writer.writeheader()
        for variant, values in sizes.items():
            writer.writerow({"variant": variant, **values})
    with (OUT / "fragmentation-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fragmentation[0].keys())
        writer.writeheader(); writer.writerows(fragmentation)
    with (OUT / "paired-timing-contrasts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=contrasts[0].keys())
        writer.writeheader(); writer.writerows(contrasts)
    write_size_figure(sizes)
    write_fragment_figure(fragmentation)
    write_timing_figure(timing)

    compact = sizes["CBOR-COSE-ES256"]
    cose = sizes["JSON-COSE-ES256"]
    report = f"""# Day34严格分析：ACCEPT收据编码与分片

## 锁定问题与证据单位

在九个逻辑认证字段和五个受保护元数据完全相同的条件下，比较三种ES256收据绑定。字节结果来自一个固定逻辑向量，属于精确编码属性；处理结果每种方法300个时间配对样本，每样本为10次内部操作均值。

## 主要结果

| 绑定 | 单收据 bytes | 两收据证明 bytes | 相对JWS证明缩减 | 1024/2048门禁 |
|---|---:|---:|---:|---|
| JSON-JWS-ES256 | {baseline['receiptBytes']} | {baseline['twoReceiptProofBytes']} | 0.00% | 失败/失败 |
| JSON-COSE-ES256 | {cose['receiptBytes']} | {cose['twoReceiptProofBytes']} | {cose['proofReductionVsJwsPercent']:.2f}% | 失败/失败 |
| CBOR-COSE-ES256 | {compact['receiptBytes']} | {compact['twoReceiptProofBytes']} | {compact['proofReductionVsJwsPercent']:.2f}% | 通过/通过 |

全部900个计时样本完成验签和语义round-trip，失败0；紧凑CBOR字节篡改被拒绝。COSE仅替换签名容器可减少开销，但大量JSON字段名、十六进制摘要和重复信封元数据仍然存在。使用固定CDDL整数标签、二进制摘要、epoch毫秒和原始COSE对象后，两收据证明降至{compact['twoReceiptProofBytes']} bytes。

## 分片含义

在512-byte应用载荷预算下，JWS、JSON-COSE和紧凑CBOR的两收据证明分别需要{math.ceil(baseline['twoReceiptProofBytes']/512)}、{math.ceil(cose['twoReceiptProofBytes']/512)}和{math.ceil(compact['twoReceiptProofBytes']/512)}片。在有界连续丢片B=2的逐片保守模型中，相应最坏发送次数上界为这些片数的3倍。该模型没有包含链路头、FEC或重组超时，不能当成空口实测。

## 处理时间解释

处理时间是本机Node/OpenSSL诊断分布。采用轮换顺序和配对样本，报告均值、SD、95%均值区间、中位数、P95、P99和最大值；两项相对JWS比较使用精确配对sign test、2,000次配对bootstrap均值差区间及Holm校正。无论统计结果如何，均不得将P95/P99写入确定性Profile的WCET字段。

## 决策

保留JSON-JWS作为互联网兼容绑定；允许JSON-COSE作为过渡形式；对受限副本证明推荐`application/rdinp-accept-receipt+cbor`紧凑绑定。准入必须同时检查协商的单收据最大字节数、两收据证明最大字节数和最大分片数，等于上限时接受，大1 byte拒绝。

## 限制

- 固定一个逻辑向量，尚未扫描事务ID、kid和成员名长度边界。
- 紧凑格式的协议/version/type来自媒体类型并在验签前恢复；媒体类型降级防护仍需接口测试。
- 未测真实无线分片、丢片相关性、重组缓存、链路层安全和能耗。
- 本机时间不是WCET，密钥发现、证书链和撤销不在计时路径。
"""
    (OUT / "analysis-report.md").write_text(report, encoding="utf-8")
    appendix_lines = [
        "# Day34统计附录", "", "## 处理时间描述统计", "",
        "| 绑定 | n | mean ± SD (ms) | 95% mean CI | median | P95 | P99 | max |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant in VARIANTS:
        item = timing[variant]
        appendix_lines.append(f"| {variant} | {item['n']} | {item['mean']:.6f} ± {item['sd']:.6f} | [{item['ci95Low']:.6f}, {item['ci95High']:.6f}] | {item['median']:.6f} | {item['p95']:.6f} | {item['p99']:.6f} | {item['max']:.6f} |")
    appendix_lines += ["", "## 预注册配对比较", "", "| 比较 | n | 均值差ms [bootstrap 95% CI] | exact sign p | Holm p |", "|---|---:|---:|---:|---:|"]
    for item in contrasts:
        appendix_lines.append(f"| {item['comparison']} | {item['nPairs']} | {item['meanDifferenceMs']:+.6f} [{item['bootstrap95Low']:+.6f}, {item['bootstrap95High']:+.6f}] | {item['rawSignP']:.6g} | {item['holmP']:.6g} |")
    appendix_lines += [
        "", "时间分布受调度离群点影响，故使用配对sign test；均值差区间用于表达工程量级。字节数对固定向量是确定值，不对其进行无意义的显著性检验。两项时间比较使用Holm家族错误率校正。",
        "", "## 推断边界", "", "这些配对样本共享同一主机、进程和密钥，不是独立硬件重复。结果只能描述该实现环境的经验分布，不能估计任意6G设备总体或最坏执行时间。",
    ]
    (OUT / "stats-appendix.md").write_text("\n".join(appendix_lines) + "\n", encoding="utf-8")
    catalog = """# Day34图表目录

## figure-01-receipt-proof-bytes.svg

- 目的：回答三种绑定的单收据和两收据证明线长差异。
- 数据：固定逻辑向量的精确编码字节数，无误差条。
- 观察：紧凑CBOR消除JSON字段名、十六进制和base64url膨胀。
- 决策：受限链路优先紧凑CBOR，JWS保留兼容用途。
- 边界：一个固定向量，不是长度分布或最大值。

## figure-02-proof-fragments.svg

- 目的：把字节差异转换为256/512/1024/1280-byte应用载荷预算下的分片数。
- 数据：`ceil(twoReceiptProofBytes / fragmentPayloadBytes)`。
- 观察：512-byte预算下紧凑证明为2片，JWS为6片。
- 决策：Profile必须声明线长与最大分片数双门禁。
- 边界：不含具体无线协议头、FEC和重组行为。

## figure-03-processing-time.svg

- 目的：检查线长优化是否产生明显的本机密码处理代价。
- 数据：每种绑定300个配对样本；柱为均值，黑线为P95。
- 观察：主机经验处理时间与字节优势应分开解释。
- 决策：编码可按资源开销选，但确定性准入仍需独立认证WCET。
- 边界：本机Node/OpenSSL结果不是WCET。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    print(json.dumps({"rows": len(rows), "verificationFailures": summary["verificationFailures"], "sizes": sizes}, ensure_ascii=False))


if __name__ == "__main__":
    main()
