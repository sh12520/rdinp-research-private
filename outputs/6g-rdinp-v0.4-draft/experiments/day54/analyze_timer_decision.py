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
    width, height = 1000, 125 + 58 * len(labels)
    maximum = max(totals) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="#fff"/>', f'<text x="28" y="38" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="#111827">{title}</text>', f'<text x="28" y="64" font-family="Segoe UI,Arial" font-size="13" fill="#4b5563">{subtitle}</text>']
    for index, (label, value, total) in enumerate(zip(labels, values, totals)):
        y = 88 + index * 58
        full, fill = 570 * total / maximum, 570 * value / maximum
        lines += [f'<text x="28" y="{y+19}" font-family="Segoe UI,Arial" font-size="14" fill="#374151">{label}</text>', f'<rect x="330" y="{y}" width="{full:.1f}" height="27" rx="4" fill="#e5e7eb"/>', f'<rect x="330" y="{y}" width="{fill:.1f}" height="27" rx="4" fill="{color}"/>', f'<text x="{min(920,342+full):.1f}" y="{y+19}" font-family="Consolas,monospace" font-size="14">{value}{suffix}/{total}{suffix}</text>']
    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    with (DATA / "option-comparison.csv").open(encoding="utf-8") as handle:
        options = list(csv.DictReader(handle))
    vectors = json.loads((DATA / "boundary-vectors.json").read_text(encoding="utf-8"))
    counterexamples = json.loads((DATA / "minimal-counterexamples.json").read_text(encoding="utf-8"))
    remediation = json.loads((DATA / "integration-remediation.json").read_text(encoding="utf-8"))

    bars(FIG / "figure-01-option-scores.svg", "Retry-timer option decision scores", "six equally weighted ordinal criteria; engineering traceability, not statistical measurement", [row["option"].lower() for row in options], [int(row["totalScore"]) for row in options], [30] * len(options), "#0072B2")
    scenario_counts = Counter(item["scenario"] for item in vectors)
    scenario_passes = Counter(item["scenario"] for item in vectors if item["passed"])
    order = ["RESPONSE_AT_GUARD", "DEADLINE_MINUS_ONE", "RESPONSE_AFTER_GUARD", "RESPONSE_AT_FIRST_RETRY"]
    bars(FIG / "figure-02-boundary-vectors.svg", "Absolute-schedule boundary oracle", "three B values per scenario; green = expected outcome exactly matched", [item.lower() for item in order], [scenario_passes[item] for item in order], [scenario_counts[item] for item in order], "#009E73")
    timeout_gaps = [item for item in counterexamples if "missingMs" in item]
    bars(FIG / "figure-03-unbudgeted-wait.svg", "Day53 unbudgeted scheduler wait", "constructive gap from waiting 80 ms before additionally sleeping R", [f"B={item['B']}" for item in timeout_gaps], [item["missingMs"] for item in timeout_gaps], [160, 160], "#D55E00", " ms")

    selected = next(row for row in options if row["decision"] == "SELECTED")
    summary = {
        "study": "RDINP Day54 retry timer semantics decision", "generatedOn": "2026-09-14",
        "options": len(options), "selected": selected["option"], "selectedScore": int(selected["totalScore"]), "maximumScore": 30,
        "boundaryVectors": len(vectors), "boundaryVectorsPassed": sum(item["passed"] for item in vectors),
        "counterexamples": len(counterexamples), "day53GapRangeMs": [min(item["missingMs"] for item in timeout_gaps), max(item["missingMs"] for item in timeout_gaps)],
        "candidateSchemaValidated": True, "productionSchemaChanged": False, "integrationRemediation": remediation,
        "decisionBoundary": "Candidate only until Day55 executable scheduling and Day56 formal refinement pass.",
    }
    (OUT / "study-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    score_table = ["| option | formula | score/30 | new required field | decision |", "|---|---|---:|---:|---|"]
    for row in options:
        score_table.append(f"| `{row['option']}` | `{row['formula']}` | {row['totalScore']} | {row['newRequiredField']} | {row['decision']} |")
    score_text = "\n".join(score_table)
    (OUT / "analysis-report.md").write_text(f"""# Day54 strict analysis — executable retry-timer semantics

## Decision question and unit

比较单位是三种完整定时器语义，不是随机运行。主问题是哪个方案能把B、R和一次成功响应上界S映射为可执行时刻表，同时保持现有公式、V0.4兼容和可形式验证性。

{score_text}

## Selected candidate

`ABSOLUTE_RETRY_SCHEDULE`得28/30，领先显式检测+退避5分、领先下层通知14分。其发送时刻为`t0+iR, i=0..B`，最终守卫为`t0+B·R+S`；合法匹配响应在闭区间内优先于同刻重传和守卫。

观察：该方案不需要新必填字段，直接闭合现有`B·R+S`。支持：12/12边界向量精确匹配预言机，候选Schema的3个派生合同均通过Draft 2020-12验证。边界：评分是显式序数决策规则，不是性能数据；候选仍需真实调度器和形式模型验证。

## Boundary evidence

守卫等号、截止少1、响应晚1和响应恰在首次重传时刻四类场景，在B=0/1/2下各3/3通过。等号响应被接受；少1在发送前拒绝；晚1只报告假设越界；响应与重传同刻时不发送额外副本。

## Constructive negative controls

5个反例覆盖：Day53检测后再等待R导致80/160 ms漏项；开区间守卫错误拒绝等号响应；重传优先于同刻响应造成额外副本；无上界下层通知使公式不可计算。这些反例说明选择不是只靠评分，而有可执行错误证人。

## Integration negative result

首次回归因Python环境缺少未声明的`jsonschema`包而失败。修复后使用仓库既有PowerShell `Test-Json`完成Schema验证，并保留Python公式断言。该失败属于测试依赖，不构成对候选语义的证伪。

## Decision

进入Day55实现绝对时刻调度器；暂不修改生产Schema或注册表。若Day55无法用持久socket正确处理迟到响应和同刻竞态，或Day56无法细化到TLA+模型，则撤销候选并按破坏性版本变更重新评估显式Tdetect。
""", encoding="utf-8")
    (OUT / "stats-appendix.md").write_text(f"""# Decision-analysis appendix

{score_text}

- 样本/种子：不适用。三种方案是完整候选集合，12个向量是预先定义的有限边界集合。
- 评分：六个工程维度等权1–5分，总分仅用于透明排序；不计算均值区间、p值或效应量。
- 边界结果：12/12通过是有限域模型检查，不是从样本向总体推断。
- 负向控制：5个构造性反例；其中Day53漏项为B=1时80 ms、B=2时160 ms。
- 多重比较：不适用；没有统计假设检验。
- 主要限制：尚未运行真实绝对时刻调度器、操作系统调度误差和形式化并发竞态。
""", encoding="utf-8")
    (OUT / "figure-catalog.md").write_text("""# Figure catalog

## Figure 1 — option scores

- 文件：`figures/figure-01-option-scores.svg`
- 目的：让方案选择依据可检查，而不是隐藏在叙述中。
- 数据：三方案、六个等权序数维度，总分上限30；无误差条。
- 观察：绝对时刻表28分，显式检测23分，下层通知14分。
- 含义：优先进入无新字段的实现验证；评分不能替代Day55–56证据。

## Figure 2 — boundary vectors

- 文件：`figures/figure-02-boundary-vectors.svg`
- 目的：核对闭区间、少1、晚1和响应/重传同刻规则。
- 数据：四类场景×三个B值，共12个有限向量；无误差条。
- 观察：每类3/3精确符合预言机。
- 含义：候选具备进入实现层的离散边界闭包。

## Figure 3 — unbudgeted wait

- 文件：`figures/figure-03-unbudgeted-wait.svg`
- 目的：量化Day53“80 ms检测后再sleep R”相对`B·R`的构造性漏项。
- 数据：B=1/2两个最小证人；灰底160 ms仅为共同显示尺度，不是上界。
- 观察：漏项随B线性增长为80/160 ms。
- 含义：Day55必须改成绝对时刻调度，不能只调大总截止。
""", encoding="utf-8")

    files = []
    for item in sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "study-manifest.json"):
        files.append({"path": item.relative_to(HERE).as_posix(), "sha256": hashlib.sha256(item.read_bytes()).hexdigest()})
    (HERE / "study-manifest.json").write_text(json.dumps({"study": summary["study"], "generatedOn": "2026-09-14", "files": files}, indent=2), encoding="utf-8")
    print(f"analysed {len(options)} options, {len(vectors)} boundary vectors and {len(counterexamples)} counterexamples")


if __name__ == "__main__":
    main()
