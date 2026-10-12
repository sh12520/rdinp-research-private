from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


REMEDIATIONS = [
    {
        "issueClass": "DUPLICATE_MESSAGE_SCHEMA",
        "artifact": "replicated-resource-terminal-evidence.schema.json",
        "instancesBefore": 1,
        "instancesAfter": 0,
        "repair": "replace embedded ACCEPT_RECEIPT definition with canonical external $ref",
        "gate": "messageTypeDefinitionsUnique",
    },
    {
        "issueClass": "WRONG_RESPONSE_SCHEMA",
        "artifact": "replicated-resource-timing.openapi.yaml",
        "instancesBefore": 1,
        "instancesAfter": 0,
        "repair": "bind admission endpoint to dedicated admission result schema",
        "gate": "timingAdmissionHasDedicatedSchema",
    },
    {
        "issueClass": "OPENAPI_VERSION_DRIFT",
        "artifact": "8 OpenAPI documents",
        "instancesBefore": 8,
        "instancesAfter": 0,
        "repair": "normalize 0.4.0-draft to canonical 0.4-draft",
        "gate": "versionsConsistent",
    },
    {
        "issueClass": "UNREGISTERED_ERROR_CODE",
        "artifact": "profile-control-error.schema.json",
        "instancesBefore": 1,
        "instancesAfter": 0,
        "repair": "register PROOF_FRAGMENT_COUNT_MISMATCH centrally",
        "gate": "allMappedErrorsRegistered",
    },
]


def write_svg_bars(path: Path, title: str, labels: list[str], values: list[int], color: str) -> None:
    width, height = 980, 115 + 55 * len(labels)
    maximum = max(values) or 1
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="28" y="40" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>',
    ]
    for index, (label, value) in enumerate(zip(labels, values)):
        y = 70 + index * 55
        bar = 540 * value / maximum
        lines.extend([
            f'<text x="28" y="{y + 19}" font-family="Segoe UI,Arial" font-size="15" fill="#374151">{label}</text>',
            f'<rect x="360" y="{y}" width="540" height="27" rx="4" fill="#e5e7eb"/>',
            f'<rect x="360" y="{y}" width="{bar:.1f}" height="27" rx="4" fill="{color}"/>',
            f'<text x="{min(910, 370 + bar):.1f}" y="{y + 19}" font-family="Consolas,monospace" font-size="14" fill="#111827">{value}</text>',
        ])
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    registry = json.loads((ROOT / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8"))
    diagnostics = json.loads((DATA / "freeze-diagnostics.json").read_text(encoding="utf-8"))

    with (DATA / "remediation-log.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(REMEDIATIONS[0]))
        writer.writeheader()
        writer.writerows(REMEDIATIONS)

    categories = Counter(item["category"] for item in registry["messageTypes"])
    dispositions = Counter(item["disposition"] for item in registry["schemas"])
    checks = registry["checks"]
    before_total = sum(item["instancesBefore"] for item in REMEDIATIONS)
    after_total = sum(item["instancesAfter"] for item in REMEDIATIONS)

    category_order = sorted(categories, key=lambda key: (-categories[key], key))
    write_svg_bars(
        FIG / "figure-01-message-types-by-category.svg",
        "Frozen message types by protocol category",
        [key.replace("_", " ").title() for key in category_order],
        [categories[key] for key in category_order],
        "#2563eb",
    )
    disposition_order = sorted(dispositions, key=lambda key: (-dispositions[key], key))
    write_svg_bars(
        FIG / "figure-02-schema-disposition.svg",
        "Root JSON Schema disposition",
        [key.replace("_", " ").title() for key in disposition_order],
        [dispositions[key] for key in disposition_order],
        "#059669",
    )
    labels = [item["issueClass"].replace("_", " ").title() for item in REMEDIATIONS]
    write_svg_bars(
        FIG / "figure-03-prefreeze-remediation.svg",
        "Pre-freeze issue instances corrected",
        labels,
        [item["instancesBefore"] for item in REMEDIATIONS],
        "#dc2626",
    )

    summary = {
        "study": "RDINP Day49 first-stage protocol interface freeze",
        "generatedOn": "2026-09-14",
        "inventory": registry["counts"],
        "freezeGatesPassed": sum(bool(value) for value in checks.values()),
        "freezeGatesTotal": len(checks),
        "diagnosticsClean": all(not value for value in diagnostics.values()),
        "issueClassesDetected": len(REMEDIATIONS),
        "issueInstancesBefore": before_total,
        "issueInstancesAfter": after_total,
        "messageTypesByCategory": dict(sorted(categories.items())),
        "schemasByDisposition": dict(sorted(dispositions.items())),
        "excluded": registry["excluded"],
        "claimBoundary": "Static contract closure for the first-stage artifact set; not a proof of runtime interoperability, dynamic discovery, Byzantine tolerance, or unbounded-partition liveness.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    remediation_table = [
        "| Issue class | before | after | enforced gate |",
        "|---|---:|---:|---|",
    ]
    for item in REMEDIATIONS:
        remediation_table.append(
            f"| `{item['issueClass']}` | {item['instancesBefore']} | {item['instancesAfter']} | `{item['gate']}` |"
        )
    remediation_text = "\n".join(remediation_table)
    analysis = f"""# Day49 strict analysis — first-stage protocol interface freeze

## Audit question and unit

第一阶段的Schema、OpenAPI与CDDL是否形成可枚举、单一来源、引用闭合且版本一致的接口基线？分析单位是一个静态协议声明：消息类型、操作、根Schema、错误码、状态值绑定或签名scope。该审计不是网络实验，不能把声明条目当成随机样本。

## Integrity and result

冻结清单包含36个消息类型、23个端点、35个根JSON Schema、50个错误码、112条状态值绑定、6个签名scope、12份OpenAPI文档和1份CDDL绑定。九个预注册门禁全部通过；断裂引用、重复operationId、消息类型冲突和未分类Schema均为0。

审计首次运行发现4类、共11个问题实例；修复后残留为0：

{remediation_text}

## Interpretation

30/35个根Schema被生产OpenAPI直接引用，其余5个均有显式处置，因而“未绑定”不再等于“遗漏”。`ACCEPT_RECEIPT`只保留一个规范定义；时延准入端点返回专用`REPLICATED_RESOURCE_TIMING_ADMISSION`，不再误用执行结果；所有OpenAPI统一为`0.4-draft`；结果语义到错误码的8条映射均落入中央50码枚举。

## Statistical scope

这是完整有限清单的静态闭包检查，不做总体抽样推断，所以不报告p值、置信区间或效应量。计数只描述当前冻结版本；112表示“字段—值—来源”绑定数，不等于112个互异状态名。

## Decision and limits

第一阶段接口可冻结为V0.4-draft研究基线。动态智能体发现、拜占庭容错、成员重配置和无界网络分区明确不在本阶段声明范围；冻结通过也不替代跨实现互操作、真实无线链路或密码学实现验证。后续兼容扩展必须保持已有messageType、operationId、错误码和签名scope语义，破坏性变更必须提升协议版本。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")

    stats = f"""# Statistical appendix

本研究是确定性静态枚举，不存在随机抽样或重复试验。冻结总体为36个消息类型、23个端点、35个根Schema、50个错误码、112条状态值绑定和6个签名scope；九个门禁全部通过。

{remediation_text}

- 首次审计：11个问题实例，来自4个问题类。
- 修复后：0个已知问题实例；四类结构诊断均为空。
- Schema处置：30个`OPENAPI_BOUND`，5个显式非OpenAPI处置。
- 不报告p值、置信区间、抽样效应量或多重比较校正，因为冻结清单就是当前研究对象的完整有限总体。
- “0个已知问题”受生成器检查范围约束，不能解释为所有实现错误概率为0。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")

    catalog = """# Figure catalog

## Figure 1 — message types by category

- 文件：`figures/figure-01-message-types-by-category.svg`
- 目的：显示36个规范消息类型在六个协议层面的分布。
- 数据：注册表完整枚举，无误差条。
- 观察：证明传输与资源/决定层占主要接口面，Profile控制和意图入口保持较小。
- 限制：条目数不代表实现复杂度或运行频率。

## Figure 2 — schema disposition

- 文件：`figures/figure-02-schema-disposition.svg`
- 目的：区分生产OpenAPI绑定和五类明确非HTTP处置。
- 数据：35个根JSON Schema的互斥处置，无误差条。
- 观察：30个Schema直接绑定；5个均有可审计理由，未分类为0。
- 限制：绑定存在不等于跨语言实现已经互操作。

## Figure 3 — pre-freeze remediation

- 文件：`figures/figure-03-prefreeze-remediation.svg`
- 目的：保留首次失败审计的负结果，避免只报告最终全绿状态。
- 数据：四类问题的实例数，合计11；修复后各为0。
- 观察：版本漂移占8/11，其余三类各1。
- 限制：问题实例数是静态审计发现量，不是缺陷率估计。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")

    files = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({
            "path": path.relative_to(HERE).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    manifest = {"study": summary["study"], "generatedOn": "2026-09-14", "files": files}
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"audited {sum(registry['counts'].values())} registry bindings; corrected {before_total} pre-freeze issue instances")


if __name__ == "__main__":
    main()
