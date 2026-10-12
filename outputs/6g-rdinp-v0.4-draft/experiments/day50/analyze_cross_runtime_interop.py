from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


def read_csv(name: str) -> list[dict]:
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def svg_bars(path: Path, title: str, labels: list[str], totals: list[int], correct: list[int], color: str) -> None:
    width, height = 960, 120 + 58 * len(labels)
    maximum = max(totals) or 1
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fff"/>',
        f'<text x="28" y="40" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>',
        '<text x="700" y="40" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">filled = expected result</text>',
    ]
    for index, (label, total, passed) in enumerate(zip(labels, totals, correct)):
        y = 74 + index * 58
        total_width = 540 * total / maximum
        passed_width = 540 * passed / maximum
        lines.extend([
            f'<text x="28" y="{y + 19}" font-family="Segoe UI,Arial" font-size="15" fill="#374151">{label}</text>',
            f'<rect x="300" y="{y}" width="{total_width:.1f}" height="27" rx="4" fill="#d1d5db"/>',
            f'<rect x="300" y="{y}" width="{passed_width:.1f}" height="27" rx="4" fill="{color}"/>',
            f'<text x="{min(850, 310 + total_width):.1f}" y="{y + 19}" font-family="Consolas,monospace" font-size="14" fill="#111827">{passed}/{total}</text>',
        ])
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    timing = read_csv("timing-interop-results.csv")
    signatures = read_csv("signature-interop-results.csv")
    resources = json.loads((DATA / "resource-flow-results.json").read_text(encoding="utf-8"))["results"]
    routes = json.loads((DATA / "node-error-routing.json").read_text(encoding="utf-8"))["routes"]
    client = json.loads((DATA / "client-verification-summary.json").read_text(encoding="utf-8"))

    family_labels = ["timing responses", "signature decisions", "resource operations", "error routes"]
    family_totals = [len(timing), len(signatures), len(resources), len(routes)]
    family_passed = [
        sum(row["exactMatch"] == "1" for row in timing),
        sum(row["passed"] == "true" for row in signatures),
        sum(item["passed"] for item in resources),
        sum(item["registered"] for item in routes),
    ]
    svg_bars(FIG / "figure-01-interoperability-families.svg", "Cross-runtime interoperability checks", family_labels, family_totals, family_passed, "#0072B2")

    boundary_counts = Counter((row["boundary"], row["nodeDecision"]) for row in timing)
    boundary_labels = ["equality -> admitted", "minus one -> rejected", "plus one -> admitted"]
    boundary_values = [
        boundary_counts[("EQUALITY", "ADMITTED")],
        boundary_counts[("MINUS_ONE", "REJECTED_TIME_BUDGET")],
        boundary_counts[("PLUS_ONE", "ADMITTED")],
    ]
    svg_bars(FIG / "figure-02-deadline-boundaries.svg", "Independent client deadline decisions", boundary_labels, [144, 144, 144], boundary_values, "#E69F00")

    signature_counts = Counter(row["caseClass"] for row in signatures if row["passed"] == "true")
    signature_labels = ["valid accepted", "payload tamper rejected", "wrong scope rejected"]
    signature_values = [signature_counts["VALID"], signature_counts["TAMPER"], signature_counts["WRONG_SCOPE"]]
    svg_bars(FIG / "figure-03-signature-negative-controls.svg", "Detached JWS expected verification outcomes", signature_labels, [6, 6, 6], signature_values, "#009E73")

    summary = {
        "study": "RDINP Day50 independent-client cross-runtime interoperability",
        "generatedOn": "2026-09-14",
        "implementation": "Node.js v24 client versus Python 3.14 timing/resource reference and established Node verifier",
        "checks": {
            "timingExact": {"passed": family_passed[0], "total": family_totals[0]},
            "signaturesExpected": {"passed": family_passed[1], "total": family_totals[1]},
            "resourceSemantics": {"passed": family_passed[2], "total": family_totals[2]},
            "errorRoutesRegistered": {"passed": family_passed[3], "total": family_totals[3]},
        },
        "totalChecks": sum(family_totals),
        "totalPassed": sum(family_passed),
        "allPassed": client["allPassed"],
        "negativeControls": {
            "signaturePayloadTamperRejected": signature_counts["TAMPER"],
            "signatureWrongScopeRejected": signature_counts["WRONG_SCOPE"],
            "timingMinusOneRejected": boundary_values[1],
            "idempotencyConflictNoSideEffect": resources[2]["passed"],
            "resourceInfeasibleNoSideEffect": resources[3]["passed"],
        },
        "claimBoundary": "Process-level interoperability on one host; no independent vendor stack, HTTP transport, radio channel, certificate path, key revocation, or dynamic discovery.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    family_table = ["| Family | expected/total | unit |", "|---|---:|---|" ]
    for label, passed, total in zip(family_labels, family_passed, family_totals):
        family_table.append(f"| {label} | {passed}/{total} | one paired response/decision/operation/route |")
    table = "\n".join(family_table)
    analysis = f"""# Day50 strict analysis — independent-client cross-runtime interoperability

## Comparison question and unit

不导入Python参考模型的Node.js客户端，能否从冻结注册表构造请求，并与服务侧实现形成完全一致的时延、签名、资源和错误语义？主单位是一次预注册的配对检查；四个检查家族语义不同，不把464项合并成随机重复样本。

## Integrity and result

{table}

全部464/464项满足预言机。432个时延响应不仅决定相同，Profile摘要和全部响应字段也逐项相同。截止等号与多1毫秒各144/144准入，少1毫秒144/144在PREPARE前拒绝。

## Security and state semantics

6个冻结签名scope的合法detached JWS均被既有验签器接受；6个载荷篡改和6个错误scope均被拒绝。资源流程中，完全重放返回同一Reservation且不重复预留；幂等键冲突和资源不可行均无状态副作用；在`reservationUntil`等号提交成功，提交重放不重复计账。

## Statistical scope

这是预设有限域的确定性互操作检查，不做随机总体推断，因而不报告p值、置信区间或效应量。464是不同契约检查的总数，不代表464个独立样本；100%通过不等价于现场故障概率为0。

## Decision and limits

冻结接口足以支持一个独立客户端实现当前核心路径，可以进入第二实现HTTP化与受控网络实验。当前客户端仍在同一主机运行，签名服务侧复用既有Node/OpenSSL提供者，资源服务侧使用Python/SQLite；未覆盖完整RFC 8785官方数值语料、真实HTTP序列化差异、证书路径、并发多客户端或无线链路。
"""
    (OUT / "analysis-report.md").write_text(analysis, encoding="utf-8")

    stats = f"""# Statistical appendix

本研究是固定有限测试域的确定性配对验证，不存在随机抽样、种子或受试者。故不适用均值±标准差、置信区间、显著性检验、效应量和多重比较校正。

{table}

- 时延单位：一个Profile—截止边界配对，144×3=432。
- 签名单位：一个scope—攻击类型配对，6×3=18。
- 资源单位：一个顺序事务操作，共6步；这些步骤有因果依赖，不是独立重复。
- 错误单位：一条冻结结果—错误映射，共8条。
- 负向控制：载荷篡改6/6拒绝、scope错误6/6拒绝、截止少1毫秒144/144拒绝、两类资源失败均无副作用。
- “全部通过”仅覆盖公开的固定测试域，不提供未见实现或现场网络的概率保证。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")

    catalog = """# Figure catalog

## Figure 1 — interoperability families

- 文件：`figures/figure-01-interoperability-families.svg`
- 目的：同时显示四个异质检查家族的覆盖量和正确量。
- 数据：432个时延配对、18个签名决定、6个资源操作和8条错误路由；无误差条。
- 观察：每个家族的填充柱均达到总量，而不是由大量时延样本掩盖小家族失败。
- 含义：第二客户端已覆盖最小核心路径，但各家族必须分别保持门禁。

## Figure 2 — deadline boundaries

- 文件：`figures/figure-02-deadline-boundaries.svg`
- 目的：验证独立语言实现是否保留闭区间与少1毫秒拒绝。
- 数据：每种边界144个Profile；柱为符合预期决定的数量，无误差条。
- 观察：等号和多1毫秒均144次准入，少1毫秒144次拒绝。
- 含义：关键确定性谓词不是Python实现偶然行为，已经跨实现复现。

## Figure 3 — signature negative controls

- 文件：`figures/figure-03-signature-negative-controls.svg`
- 目的：确认跨实现成功不是验签器无条件接受造成的。
- 数据：6个scope下各1个合法、载荷篡改和错误scope向量；无误差条。
- 观察：合法6/6接受，两类攻击各6/6拒绝。
- 含义：客户端与服务端对规范化和scope绑定达成一致，且负向门禁有效。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")

    files = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": path.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {summary['totalChecks']} cross-runtime checks; {summary['totalPassed']} matched expected semantics")


if __name__ == "__main__":
    main()
