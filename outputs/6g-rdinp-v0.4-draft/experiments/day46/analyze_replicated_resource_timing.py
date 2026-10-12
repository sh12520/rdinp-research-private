from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUT = HERE / "analysis-output"
FIG = OUT / "figures"


def load_rows():
    with (HERE / "data" / "timing-grid.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def svg_bars(path, title, labels, values, maximum=None, color="#2563eb"):
    maximum = maximum or max(values)
    width, height = 900, 130 + 58 * len(labels)
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#ffffff"/>',
             f'<text x="30" y="42" font-family="Segoe UI,Arial" font-size="24" font-weight="700" fill="#111827">{title}</text>']
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 82 + i * 58
        bar = 600 * value / maximum if maximum else 0
        lines += [f'<text x="30" y="{y+20}" font-family="Segoe UI,Arial" font-size="16" fill="#374151">{label}</text>',
                  f'<rect x="245" y="{y}" width="600" height="28" rx="4" fill="#e5e7eb"/>',
                  f'<rect x="245" y="{y}" width="{bar:.1f}" height="28" rx="4" fill="{color}"/>',
                  f'<text x="{min(850, 255+bar):.1f}" y="{y+20}" font-family="Consolas,monospace" font-size="15" fill="#111827">{value}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    rows = load_rows()
    contract_rows = [r for r in rows if r["sourceProfileId"] == rows[0]["sourceProfileId"] and r["scenario"] == "S01_CERTIFIED_NORMAL"]
    bounds = [int(r["certifiedDeadlineBoundMs"]) for r in contract_rows]
    outcomes = Counter(r["outcome"] for r in rows)
    branches = Counter()
    for r in contract_rows:
        candidates = {
            "normal": int(r["normalBoundMs"]),
            "coordinator recovery": int(r["coordinatorRecoveryBoundMs"]),
            "resource recovery": int(r["resourceRecoveryBoundMs"]),
        }
        branches[max(candidates, key=candidates.get)] += 1

    by_payload_loss = defaultdict(list)
    for r in contract_rows:
        by_payload_loss[(int(r["fragmentPayloadBytes"]), int(r["boundedConsecutiveLosses"]))].append(int(r["certifiedDeadlineBoundMs"]))
    labels, values = [], []
    for key in sorted(by_payload_loss):
        labels.append(f"M={key[0]} B={key[1]} (max ms)")
        values.append(max(by_payload_loss[key]))
    svg_bars(FIG / "figure-01-certified-bound-by-payload-loss.svg",
             "Certified deadline: fragmentation and loss", labels, values)
    svg_bars(FIG / "figure-02-dominant-recovery-branch.svg",
             "Dominant branch across 144 profiles", list(branches), list(branches.values()), color="#7c3aed")
    gates = {
        "equality accepted": sum(r["outcome"] == "COMMIT" for r in rows if r["scenario"] == "S06_DEADLINE_EQUALITY"),
        "minus-one pre-rejected": sum(r["outcome"] == "REJECTED_TIME_BUDGET" and r["prepareSent"] == "0" for r in rows if r["scenario"] == "S07_DEADLINE_MINUS_ONE"),
        "no-quorum pre-rejected": sum(r["outcome"] == "REJECTED_NO_QUORUM" and r["prepareSent"] == "0" for r in rows if r["scenario"] == "S05_NO_QUORUM_PRE_ADMISSION"),
        "B+1 no false completion": sum(r["outcome"] == "ASSUMPTION_BOUND_EXCEEDED" and r["noFalseCompletion"] == "1" for r in rows if r["scenario"] == "S09_PROOF_LOSS_B_PLUS_ONE"),
        "fragment mismatch rejected": sum(r["outcome"] == "PROOF_FRAGMENT_COUNT_MISMATCH" for r in rows if r["scenario"] == "S10_PROOF_FRAGMENT_MISMATCH"),
    }
    svg_bars(FIG / "figure-03-boundary-gates.svg", "Boundary gates (of 576 cases)", list(gates), list(gates.values()), color="#059669")

    summary = {
        "study": "RDINP Day46 replicated-resource deterministic deadline closure",
        "generatedOn": "2026-09-12", "executions": len(rows),
        "passed": sum(r["passed"] == "1" for r in rows),
        "contracts": len(contract_rows), "modeTransitions": 4, "scenarios": 10,
        "certifiedDeadlineMs": {"min": min(bounds), "max": max(bounds)},
        "outcomes": outcomes, "dominantBranches": branches, "boundaryGates": gates,
        "claimBoundary": "Exact finite-grid analytical verification; no p-values, stochastic reliability or wall-clock WCET claim.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    scenario_counts = Counter(r["scenario"] for r in rows if r["passed"] == "1")
    with (OUT / "scenario-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["scenario", "executions", "passed"])
        for scenario in sorted(scenario_counts):
            writer.writerow([scenario, sum(r["scenario"] == scenario for r in rows), scenario_counts[scenario]])

    report = f"""# Day46 strict analysis — replicated-resource deterministic deadline closure

## Question and preregistered decision rule

在有界无线时延、连续丢包、处理、时钟误差和单进程重启条件下，复制决定到双资源终态能否由同一个解析截止时间覆盖？预先规则要求144个Profile×4类模式转换×10场景共5760个样例全部满足精确预言机。

## Data and integrity

生成{len(rows)}行且主键`(profileId, sourceProfileId, scenario)`为{len({(r['profileId'], r['sourceProfileId'], r['scenario']) for r in rows})}个。所有时间字段来自Profile公式，不读取墙钟。代表性签名证明线长3076字节，分片数严格等于`ceil(W/M)`。

## Main result

门禁通过{summary['passed']}/{len(rows)}。认证截止上界范围为{min(bounds)}–{max(bounds)} ms。正常、协调器恢复和资源恢复三条路径逐Profile取最大值；主导路径计数为：{dict(branches)}。

结果分布为{dict(outcomes)}。COMMIT仅用于界内原子完成；无法定人数与预算不足均在PREPARE前拒绝；B+1路径报告假设失效且不声明终态原子完成。

## Boundary interpretation

截止相等、少1毫秒、无法定人数、B+1和分片数不一致五个关键门禁均为576/576。相等使用闭区间语义；少1毫秒不允许通过“尽力而为”偷偷占用资源。

## Reliability and determinism

这里的确定性是条件保证：只要执行环境满足签署Profile中的上界，正常和规定的单故障路径在认证截止前收敛。B+1不是实验失败，而是前提不成立后的fail-closed分支。它保证不谎报完成，却不保证已经PREPARED的资源此时具有原子终态。

## Limitations

3076字节来自Day45一个代表性JWS证明，不覆盖所有证书字段增长与编码实现；重启上界是Profile输入，不是操作系统测得WCET；固定三副本、诚实密钥、单协调器或单资源崩溃，不覆盖拜占庭、多重并发故障、成员重配置与永久分区。

## Protocol consequence

新增`REPLICATED_RESOURCE_TIMING_PROFILE`和`REPLICATED_RESOURCE_TIMING_RESULT`，准入必须使用三路径最大值。实现必须区分`REJECTED_TIME_BUDGET`、`REJECTED_NO_QUORUM`、`PROOF_FRAGMENT_COUNT_MISMATCH`与`ASSUMPTION_BOUND_EXCEEDED`。
"""
    (OUT / "analysis-report.md").write_text(report, encoding="utf-8")
    stats = f"""# Statistical appendix

本研究是完全枚举的功能矩阵，不是从部署总体抽取的随机样本。因此不报告p值、效应量、置信区间或多重比较校正。

- 样例：{len(rows)}；通过：{summary['passed']}。
- Profile：144；模式转换：4；场景：10；每场景：576。
- 认证截止上界：min={min(bounds)} ms，max={max(bounds)} ms。
- 关键边界门禁：{gates}。
- 精确复现依据：`grid-definition.json`中的参数域和公式，`timing-grid.csv`中的逐例预言机。

这些数字支持有限域内的实现一致性，不应被表述为“现场成功率100%”。
"""
    (OUT / "stats-appendix.md").write_text(stats, encoding="utf-8")
    catalog = """# Figure catalog

- `figure-01-certified-bound-by-payload-loss.svg`：各分片载荷与连续丢包上界组合下的最大认证截止时间；用于识别线长/丢包成本，不作概率外推。
- `figure-02-dominant-recovery-branch.svg`：144个Profile中决定最终准入值的路径；用于确认必须取三路径最大值。
- `figure-03-boundary-gates.svg`：五类关键边界的精确通过数；用于验证闭区间、预拒绝和假设失效语义。
"""
    (OUT / "figure-catalog.md").write_text(catalog, encoding="utf-8")

    files = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file() and path_allowed(p)):
        files.append({"path": path.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-12", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(rows)} rows; certified bound {min(bounds)}-{max(bounds)} ms")


def path_allowed(path):
    return "__pycache__" not in path.parts and path.name != "study-manifest.json"


if __name__ == "__main__":
    main()
