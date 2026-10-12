---
type: results-report
date: 2026-09-14
experiment_line: retry-timer-semantics
round: 1
purpose: candidate-decision
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day54/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day54/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day54/research-question.md
linked_results:
  - 2026-09-14--udp-datagram-boundary--r01--semantic-pass-timing-gap.md
---

# Retry Timer Semantics / Round 1 / Candidate Decision / 2026-09-14

## 1. Executive Summary

第54天比较三种把Profile的B/R映射为真实传输定时器的方案。`ABSOLUTE_RETRY_SCHEDULE`以28/30成为唯一候选：同一逻辑消息在`t0+iR, i=0..B`发送，最终守卫为`t0+B·R+S`，合法匹配响应在闭区间内优先于同刻重传和守卫。

12/12边界向量通过，5个错误实现反例成立，3份派生候选合同通过Schema验证。生产Schema和注册表未修改；候选必须先通过Day55真实调度器和Day56形式细化。

## 2. Experiment Identity and Decision Context

Day53证明真实UDP数据报上的资源/一致性语义，但发现80 ms接收超时没有进入`B·R`。本轮决策的目标不是调大截止，而是消除“何时重传、何时终止、迟到响应如何处理”的规范空白。

比较对象是三个完整方案：绝对重传时刻表、显式检测上界加退避、下层有界失败通知。

## 3. Setup and Evaluation Protocol

使用六个等权序数维度评分：公式闭合、语义清晰、V0.4兼容、实现可行、低跨层依赖和形式简单。每项1–5分，1表示严重障碍、3表示有可解决代价、5表示直接满足。

候选随后在B=0/1/2下执行四类边界：响应等于最终守卫、截止少1、响应晚1、响应等于首次重传时刻，共12个完全预定义向量。

## 4. Main Findings

| 方案 | 公式 | 得分 | 决策 |
|---|---|---:|---|
| 绝对重传时刻表 | `B·R+S` | 28/30 | 选择 |
| 显式检测+退避 | `B·(Tdetect+R)+S` | 23/30 | 不选 |
| 有界下层通知 | `B·(Lnotify+R)+S` | 14/30 | 后续扩展 |

绝对时刻表没有满分：R的含义需要更明确文字，持久接收与迟到响应取消竞态增加实现难度。但它保持既有公式和字段，不依赖新的下层通知。

## 5. Statistical Validation

本轮没有随机样本、种子或总体推断。三方案是固定候选集合，评分是工程决策量表；12个向量是有限边界全枚举。因此不报告p值、效应量或置信区间。

证据为：唯一最高分28/30；四类边界各3/3通过；5个反例覆盖未预算等待、两个同刻偏一和无界通知。评分只能决定优先实现顺序，不能证明运行时正确。

## 6. Figure-by-Figure Interpretation

`figure-01-option-scores.svg`公开三方案得分。读者应注意胜出原因主要是公式和兼容闭合；决策含义是进入实现验证，而不是宣称性能最好。

`figure-02-boundary-vectors.svg`显示四类边界各3/3通过，说明候选在有限离散语义上没有等号偏一。它支持进入Day55。

`figure-03-unbudgeted-wait.svg`显示旧实现对B=1/2分别漏预算80/160 ms。它说明不能用扩大总截止或平均墙钟掩盖丢失检测项。

## 7. Failure Cases / Negative Results / Limitations

首次回归因Python缺少未声明的`jsonschema`依赖而失败。修复后改用仓库既有PowerShell `Test-Json`验证Draft 2020-12 Schema，同时保留Python公式断言。该失败未触及协议预言机，但已写入复现记录。

候选尚未经历真实定时器抖动、持久socket、迟到响应乱序和并发事件竞态，也未进入TLA+模型。序数评分包含工程判断，不是客观实验指标。

## 8. What Changed Our Belief

Day53后初步倾向新增Tdetect；审计既有规范和公式后，发现R原本就是“重传间隔”，没有承诺“检测后附加等待”。绝对时刻调度可以直接实现`B·R+S`，并将“判断每次是否已丢失”替换为“按认证时刻表发送冗余，最终守卫统一判断”。

这保留了协议紧凑性，但把正确性压力转移到持久接收、响应匹配和同刻优先级，正是Day55–56必须验证的内容。

## 9. Next Actions

Day55实现单个持久UDP socket和绝对时刻调度器，生成真实发送时刻、响应时刻、取消事件及最终守卫轨迹。重点测试响应与重传/守卫同刻、迟到旧响应、B+1全部失败和截止少1。

Day56将同一事件语义加入TLA+。若任一层无法保持一致，撤销候选并按破坏性版本升级重新评估显式Tdetect。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day54/Test-TimerSemanticsDecision.ps1`
- 决策记录：`experiments/day54/timer-semantics-decision.md`
- 候选Schema：`experiments/day54/loss-detection-contract.schema.json`
- 方案评分：`experiments/day54/data/option-comparison.csv`
- 12个向量：`experiments/day54/data/boundary-vectors.json`
- 5个反例：`experiments/day54/data/minimal-counterexamples.json`
- 负结果：`experiments/day54/data/integration-remediation.json`
- 严格分析：`experiments/day54/analysis-output/analysis-report.md`
- 完整性清单：`experiments/day54/study-manifest.json`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第41节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C311–C322

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
