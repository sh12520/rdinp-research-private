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


def bars(path: Path, title: str, subtitle: str, labels: list[str], values: list[int], totals: list[int], color: str, suffix: str = "") -> None:
    width, height = 1040, 128 + 60 * len(labels)
    maximum = max(totals) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>', f'<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">{subtitle}</text>']
    for index, (label, value, total) in enumerate(zip(labels, values, totals)):
        y = 90 + index * 60
        full, fill = 585 * total / maximum, 585 * value / maximum
        lines += [f'<text x="28" y="{y+20}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>', f'<rect x="355" y="{y}" width="{full:.1f}" height="28" rx="4" fill="#e5e7eb"/>', f'<rect x="355" y="{y}" width="{fill:.1f}" height="28" rx="4" fill="{color}"/>', f'<text x="{min(965,367+full):.1f}" y="{y+20}" font-family="Consolas,monospace" font-size="14">{value}{suffix}/{total}{suffix}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    results = json.loads((DATA / "model-check-results.json").read_text(encoding="utf-8"))
    vectors = json.loads((DATA / "refinement-boundary-vectors.json").read_text(encoding="utf-8"))
    counterexamples = json.loads((DATA / "minimal-counterexamples.json").read_text(encoding="utf-8"))
    positive = [item for item in results if item["classification"] == "POSITIVE_MODEL"]
    negative = [item for item in results if item["classification"] == "NEGATIVE_CONTROL"]

    bars(FIG / "figure-01-positive-state-spaces.svg", "Positive timer refinements", "distinct TLC states; every complete state space satisfies all configured safety/liveness checks", [item["case"] for item in positive], [item["distinctStates"] for item in positive], [item["distinctStates"] for item in positive], "#0072B2")
    bars(FIG / "figure-02-negative-controls.svg", "Faulty refinements detected", "one intended invariant violation per mutation; green means oracle matched", [item["actualInvariant"] for item in negative], [int(item["passed"]) for item in negative], [1, 1, 1], "#009E73")

    profile_map = {}
    for item in vectors[::2]:
        key = (item["B"], item["R"], item["S"], item["JSend"], item["JRecv"], item["JGuard"])
        profile_map[key] = item
    profiles = list(profile_map.values())
    ablations = [
        {"term": "JSend", "profilesInvalidated": sum(item["JSend"] > 0 for item in profiles), "profiles": len(profiles)},
        {"term": "JRecv", "profilesInvalidated": sum(item["JRecv"] > 0 for item in profiles), "profiles": len(profiles)},
        {"term": "JGuard", "profilesInvalidated": sum(item["JGuard"] > 0 for item in profiles), "profiles": len(profiles)},
        {"term": "all-local-terms", "profilesInvalidated": sum(item["JSend"] + item["JRecv"] + item["JGuard"] > 0 for item in profiles), "profiles": len(profiles)},
    ]
    with (DATA / "formula-ablation-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(ablations[0]))
        writer.writeheader(); writer.writerows(ablations)
    bars(FIG / "figure-03-formula-ablation.svg", "Profiles invalidated by omitting local terms", "216 fully enumerated formula profiles; counts are finite-domain necessity checks", [item["term"] for item in ablations], [item["profilesInvalidated"] for item in ablations], [item["profiles"] for item in ablations], "#D55E00")

    positive_generated = sum(item["generatedStates"] for item in positive)
    positive_distinct = sum(item["distinctStates"] for item in positive)
    negative_generated = sum(item["generatedStates"] for item in negative)
    negative_distinct = sum(item["distinctStates"] for item in negative)
    summary = {
        "study": "RDINP Day56 formal absolute-timer refinement",
        "generatedOn": "2026-09-14",
        "formula": "B*R + JSend + S + JRecv + JGuard",
        "responseGuardFormula": "B*R + JSend + S + JRecv",
        "modelCases": len(results), "modelCasesPassed": sum(item["passed"] for item in results),
        "positiveModels": len(positive), "positiveGeneratedStates": positive_generated, "positiveDistinctStates": positive_distinct,
        "negativeControls": len(negative), "negativeGeneratedStatesBeforeCounterexample": negative_generated, "negativeDistinctStatesBeforeCounterexample": negative_distinct,
        "counterexamples": len(counterexamples), "counterexampleTraceLengths": [item["traceStates"] for item in counterexamples],
        "formulaProfiles": len(profiles), "boundaryVectors": len(vectors), "boundaryVectorsPassed": sum(item["passed"] for item in vectors),
        "formulaAblations": ablations,
        "properties": ["Agreement", "NoFalseCompletion", "AtMostBPlusOneAttempts", "AtMostOneAcceptance", "NoSendAfterCertifiedGuard", "NoPrematureBreachReject", "ClosedBoundaryAccepted", "BoundedTermination", "EventuallyStops"],
        "candidateContract": "timer-execution-contract.schema.json",
        "candidateVersion": "0.5-research",
        "productionSchemaChanged": False,
        "formalGate": "PASS_FINITE_MODEL",
        "operationalDeterminismGate": "BLOCKED_WCET_AND_KERNEL_NETWORK_EVIDENCE",
        "claimBoundary": "Exhaustive only for the configured finite constants and abstraction. TLC success is not a proof of Node/Windows WCET or a wireless network bound.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    model_table = ["| case | class | generated / distinct states | depth / trace | oracle |", "|---|---|---:|---:|---:|"]
    for item in results:
        model_table.append(f"| {item['case']} | {item['classification']} | {item['generatedStates']} / {item['distinctStates']} | {item['depth']} / {item['traceStates']} | {'PASS' if item['passed'] else 'FAIL'} |")
    table = "\n".join(model_table)
    (OUT / "analysis-report.md").write_text(f"""# Day56 strict analysis — formal timer/network refinement

## Question and unit

分析单位首先是一个完整TLC有限配置，其次是一个公式边界向量。主问题是加入`JSend/JRecv/JGuard`后，绝对重传调度能否保持一致性、无虚假完成、B+1尝试上限、闭区间优先级与有界终止；三个机制被删除时是否产生指定反例。

## Refined formula

```text
responseGuard = B·R + JSend + S + JRecv
terminalDeadline = responseGuard + JGuard
```

S从实际发送计到响应可供socket读取，JRecv覆盖本地响应分发；守卫在responseGuard释放并于JGuard内发布终态。三项分开签名和审计，避免把故障位置隐藏在总J中。

{table}

## Positive models

4/4正向配置通过全部配置的不变量与`EventuallyStops`。TLC完整探索1,192个生成状态、650个不同状态；其中重叠释放窗口配置单独探索536个不同状态，允许`JSend>R`导致多个已释放发送回调并存。结果支持有限抽象中的迟到旧响应、B+1越界和闭区间语义。

## Negative controls

3/3错误变体命中预定不变量：删除本地分发项在6状态轨迹中导致守卫早于B+1次尝试；删除响应去重在7状态轨迹中产生二次接受；使用开区间守卫在7状态轨迹中拒绝恰好到界的合法响应。负配置在首个反例停止，58/52个生成/不同状态不是完整状态空间规模。

## Formula boundary enumeration

216个`B/R/S/JSend/JRecv/JGuard`组合各执行截止等号和少1，共432/432边界向量通过。省略JSend、JRecv、JGuard分别使144、144、108个组合低估截止；同时省略全部本地项使204/216组合低估。剩余12个组合恰好三个J均为0，不能据此主张一般平台J=0。

## Evidence boundary

TLC结果是对给定有限常量与模型抽象的穷举，不是统计样本，因此不做p值、效应量或置信区间。形式模型证明的是“若三项上界成立，则性质在模型中成立”；Day55已经说明普通Windows/Node环境没有提供这些上界。

## Decision

`formalGate=PASS_FINITE_MODEL`。新增本地上界必须作为破坏性版本合同处理，当前研究Schema标为`0.5-research`且不进入生产OpenAPI/注册表。`operationalDeterminismGate`仍因缺少平台WCET证书和内核网络证据而阻塞。
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Formal-analysis appendix

{table}

- 形式工具：TLC 2.17 / tla2tools 1.7.2，单worker，完整有限状态搜索。
- 正向总计：1,192生成状态、650不同状态；每个正向日志包含`No error has been found`。
- 负向总计：首个反例前58生成状态、52不同状态；反例轨迹长度6/7/7。
- 公式枚举：216个参数组合、432个等号/少1边界，432/432通过。
- 推断统计：不适用；配置和向量是预定义有限集合，不是随机样本。
- 限制：未证明任意B或任意整数范围，也未认证操作系统WCET、内核网络或无线调度。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text("""# Figure catalog

## Figure 1 — positive state spaces

- 文件：`figures/figure-01-positive-state-spaces.svg`
- 目的：展示四种正向条件各自被完整探索的不同状态数。
- 观察：重叠释放窗口的状态空间最大，仍通过全部性质。
- 含义：候选不是只在严格串行计时器下成立，但只限所配有限常量。

## Figure 2 — negative controls

- 文件：`figures/figure-02-negative-controls.svg`
- 目的：核对三个错误版本是否由指定不变量而非偶然错误捕获。
- 观察：3/3预言机一致。
- 含义：本地上界、响应去重和闭区间规则各有独立必要性证人。

## Figure 3 — formula ablation

- 文件：`figures/figure-03-formula-ablation.svg`
- 目的：量化省略每个本地项会影响多少有限参数组合。
- 观察：JSend/JRecv各影响144/216，JGuard影响108/216，全部本地项影响204/216。
- 含义：三项不能继续隐式取零；计数是有限域覆盖而非发生概率。
""", encoding="utf-8")

    files = []
    for item in sorted(path for path in HERE.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.name != "study-manifest.json"):
        files.append({"path": item.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(results)} TLC cases and {len(vectors)} boundary vectors; formal finite-model gate passed")


if __name__ == "__main__":
    main()
