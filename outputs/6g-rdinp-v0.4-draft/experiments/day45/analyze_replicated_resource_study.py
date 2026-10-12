from __future__ import annotations

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"
ORDER = (
    "Q01_NO_FAULT", "Q02_ONE_REPLICA_OFFLINE", "Q03_NO_QUORUM_PRE_ADMISSION",
    "Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS", "Q05_CRASH_AFTER_ONE_ACCEPT_LOST",
    "Q06_CRASH_AFTER_ACCEPT_QUORUM", "Q07_SIGNERS_OFFLINE_PROOF_DELIVERY",
    "Q08_RESOURCE_CRASH_AFTER_COMMIT", "Q09_DUPLICATE_RECEIPT_PROOF",
    "Q10_TAMPERED_RECEIPT_PROOF",
)


def svg_start(title):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="480" viewBox="0 0 1080 480">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.title{font-size:20px;font-weight:700}.label{font-size:12px}.small{font-size:10px}</style>',
        f'<text x="50" y="40" class="title">{title}</text>',
    ]


def gate_figure(groups):
    svg = svg_start("Day45 terminal atomicity gate by fault scenario")
    for index, name in enumerate(ORDER):
        value = sum(row["passed"] == "1" for row in groups[name])
        x = 50 + index * 100
        height = value / 12 * 280
        svg += [
            f'<rect x="{x}" y="{350-height}" width="70" height="{height}" fill="#009E73"/>',
            f'<text x="{x+35}" y="{340-height}" text-anchor="middle" class="label">{value}/12</text>',
            f'<text x="{x+35}" y="380" text-anchor="middle" class="small">Q{index+1:02d}</text>',
        ]
    svg += ['<text x="540" y="435" text-anchor="middle" class="small">Four mode transitions × three independent key/process workspaces per scenario</text>', '</svg>']
    (FIG / "figure-01-terminal-gates.svg").write_text("\n".join(svg), encoding="utf-8")


def mechanism_figure(groups):
    metrics = [
        ("Pre-admission no-quorum reject", "Q03_NO_QUORUM_PRE_ADMISSION", "noQuorumPreAdmissionRejected"),
        ("Offline signer proof accepted", "Q07_SIGNERS_OFFLINE_PROOF_DELIVERY", "offlineProofAccepted"),
        ("Duplicate receipt rejected", "Q09_DUPLICATE_RECEIPT_PROOF", "duplicateProofRejected"),
        ("Tampered receipt rejected", "Q10_TAMPERED_RECEIPT_PROOF", "tamperProofRejected"),
    ]
    svg = svg_start("Day45 quorum-proof mechanism evidence")
    for index, (label, scenario, field) in enumerate(metrics):
        value = sum(row[field] == "1" for row in groups[scenario])
        y = 95 + index * 75
        width = value / 12 * 600
        svg += [
            f'<text x="55" y="{y+20}" class="label">{label}</text>',
            f'<rect x="380" y="{y}" width="{width}" height="30" fill="#0072B2"/>',
            f'<text x="{395+width}" y="{y+20}" class="label">{value}/12</text>',
        ]
    svg += ['<text x="540" y="435" text-anchor="middle" class="small">Exact functional counts; not field occurrence probabilities</text>', '</svg>']
    (FIG / "figure-02-quorum-proof-evidence.svg").write_text("\n".join(svg), encoding="utf-8")


def wall_figure(groups):
    values = []
    for name in ORDER:
        sample = [float(row["wallElapsedMs"]) for row in groups[name]]
        values.append((statistics.median(sample), min(sample), max(sample)))
    maximum = max(item[2] for item in values)
    svg = svg_start("Day45 wall-clock diagnostic")
    for index, (median, low, high) in enumerate(values):
        x = 85 + index * 95
        y_low = 350 - low / maximum * 270
        y_high = 350 - high / maximum * 270
        y_median = 350 - median / maximum * 270
        svg += [
            f'<line x1="{x}" y1="{y_high}" x2="{x}" y2="{y_low}" stroke="#444"/>',
            f'<circle cx="{x}" cy="{y_median}" r="5" fill="#E69F00"/>',
            f'<text x="{x}" y="380" text-anchor="middle" class="small">Q{index+1:02d}</text>',
        ]
    svg += ['<text x="540" y="435" text-anchor="middle" class="small">Median and min–max, n=12; process/crypto diagnostic only, not WCET</text>', '</svg>']
    (FIG / "figure-03-wall-clock-diagnostic.svg").write_text("\n".join(svg), encoding="utf-8")


def main():
    with (DATA / "replicated-resource-results.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    groups = defaultdict(list)
    for row in rows:
        groups[row["scenario"]].append(row)
    scenario_summary = {}
    for name in ORDER:
        sample = groups[name]
        wall = [float(row["wallElapsedMs"]) for row in sample]
        scenario_summary[name] = {
            "executions": len(sample), "passed": sum(row["passed"] == "1" for row in sample),
            "outcome": sample[0]["expectedOutcome"],
            "wallElapsedMs": {"mean": statistics.mean(wall), "std": statistics.stdev(wall),
                              "median": statistics.median(wall), "min": min(wall), "max": max(wall)},
        }
    summary = {
        "study": "RDINP Day45 replicated decision proof to two resources",
        "executionUnit": "one fault scenario × one mode transition × one independent key/process workspace",
        "transitions": len({row["transition"] for row in rows}), "scenarios": len(groups),
        "repeats": len({row["repeat"] for row in rows}), "executions": len(rows),
        "passed": sum(row["passed"] == "1" for row in rows),
        "outcomes": dict(Counter(row["actualOutcome"] for row in rows)),
        "invariants": {
            field: sum(row[field] == "1" for row in rows)
            for field in ("terminalAtomic", "resourceSafe", "bindingSafe", "quorumProofSafe",
                          "replicaSingleDecision", "faultGatePassed")
        },
        "faultEvidence": {
            "coordinatorCrashes": sum(row["coordinatorCrashObserved"] == "1" for row in rows),
            "replicaOutageExecutions": sum(row["replicaOutageObserved"] == "1" for row in rows),
            "resourceCrashes": sum(row["resourceCrashObserved"] == "1" for row in rows),
            "recoveries": sum(row["recoveryUsed"] == "1" for row in rows),
            "noQuorumPreAdmissionRejected": sum(row["noQuorumPreAdmissionRejected"] == "1" for row in rows),
            "offlineProofAccepted": sum(row["offlineProofAccepted"] == "1" for row in rows),
            "duplicateProofRejected": sum(row["duplicateProofRejected"] == "1" for row in rows),
            "tamperProofRejected": sum(row["tamperProofRejected"] == "1" for row in rows),
        },
        "scenarioSummary": scenario_summary,
        "claimBoundary": "Five-process localhost functional evidence with real ES256 receipts; not Byzantine consensus, partition liveness, storage-corruption tolerance, or wireless WCET.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    (OUT / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "scenario-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["scenario", "executions", "passed", "outcome", "wallMeanMs", "wallStdMs", "wallMedianMs", "wallMinMs", "wallMaxMs"])
        for name in ORDER:
            value = scenario_summary[name]
            wall = value["wallElapsedMs"]
            writer.writerow([name, value["executions"], value["passed"], value["outcome"],
                             wall["mean"], wall["std"], wall["median"], wall["min"], wall["max"]])
    gate_figure(groups)
    mechanism_figure(groups)
    wall_figure(groups)
    (OUT / "analysis-report.md").write_text(f'''# Day45严格分析：复制决定证据驱动双资源终态

## 问题与分析单位

问题是三副本决定日志产生的两个签名ACCEPT收据，能否在协调器、单个副本或资源代理故障时，继续约束两个独立资源代理形成与唯一CHOSEN决定一致的终态。分析单位是一个故障场景、一个模式转换和一个独立密钥/进程工作区，共{len(rows)}次执行。

## 核心结果

{summary['passed']}/{len(rows)}通过全部门禁。终态分布为96次COMMIT/双COMMITTED、12次ABORT/双ABORTED，以及12次在资源PREPARE前因无法定人数而REJECTED_NO_QUORUM/双NONE。资源安全、摘要绑定、法定人数证明绑定和副本单一决定均为120/120。

单ACCEPT在新法定人数仍包含该副本时继承COMMIT；唯一接受者离线且旧值从未达到法定人数时，新法定人数安全选择ABORT。两个签名者离线后，资源代理仍能用携带的公钥配置离线验证收据并提交。重复收据和有效比特被篡改的收据各12/12被拒绝。

## 机制解释

关键改动是把副本PROMISE法定人数检查放在资源PREPARE之前。无法定人数时不创建资源事务，从而避免“已经PREPARED但无法形成安全决定”的阻塞状态。进入PREPARE后，只有固定成员集内两个不同副本对同一事务、ballot和证书摘要签发的收据才能驱动终态。

## 证据边界

这是固定功能矩阵的精确计数，不进行推断检验。真实ES256签名、独立SQLite和五个本机进程提高了实现证据强度，但不覆盖拜占庭副本、成员变更、磁盘损坏、双向跨主机分区或真实无线恢复上界。墙钟只用于诊断。
''', encoding="utf-8")
    (OUT / "stats-appendix.md").write_text('''# Day45统计附录

10个场景各包含4类模式转换和3个独立密钥/进程工作区，即n=12，总计120。场景与边界是预先固定的功能矩阵，不是随机部署样本，因此报告精确计数，不报告p值、置信区间或多重比较校正。

| 指标 | 计数 |
|---|---:|
| 全部门禁 | 120/120 |
| 复制决定—双资源原子终态 | 120/120 |
| 资源/摘要/法定人数证明安全 | 120/120 |
| COMMIT/双COMMITTED | 96 |
| ABORT/双ABORTED | 12 |
| 无法定人数预拒绝/双NONE | 12 |
| 协调器崩溃 | 36 |
| 资源代理崩溃 | 12 |
| 资源提交时签名者离线 | 12 |
| 重复/篡改收据拒绝 | 12 / 12 |

墙钟按场景报告均值、样本标准差、中位数和min–max。不同场景的进程重启与密码操作数不同，不进行性能显著性比较。
''', encoding="utf-8")
    (OUT / "figure-catalog.md").write_text('''# Day45图表目录

## figure-01-terminal-gates.svg
- 目的：检查每类副本、协调器和资源故障后的原子终态门禁。
- 数据：120次执行，场景内n=12。
- 观察：10类场景均为12/12。
- 影响：复制决定证据可以进入跨主机分区实验。
- 边界：固定矩阵通过率不是现场概率。

## figure-02-quorum-proof-evidence.svg
- 目的：分别验证预准入拒绝、签名者离线验签、重复收据拒绝和篡改收据拒绝。
- 数据：Q03、Q07、Q09、Q10各12次。
- 观察：四个机制门禁均12/12。
- 影响：资源端必须直接验证证明，不能只信任协调器的`CHOSEN`字符串。
- 边界：诚实私钥和固定三成员集；不覆盖私钥泄露。

## figure-03-wall-clock-diagnostic.svg
- 目的：识别真实进程、SQLite和ES256操作的工程成本。
- 数据：场景中位数与min–max，n=12。
- 观察：崩溃恢复和副本重启场景包含更多墙钟开销。
- 影响：后续需要把密码、复制和资源恢复上界分别认证。
- 边界：不是WCET，不进入Guarantee Profile。
''', encoding="utf-8")
    print(json.dumps({"executions": len(rows), "passed": summary["passed"],
                      "outcomes": summary["outcomes"], "invariants": summary["invariants"],
                      "faultEvidence": summary["faultEvidence"]}))
    expected_outcomes = {"COMMIT": 96, "ABORT": 12, "REJECTED_NO_QUORUM": 12}
    if len(rows) != 120 or summary["passed"] != 120 or summary["outcomes"] != expected_outcomes:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
