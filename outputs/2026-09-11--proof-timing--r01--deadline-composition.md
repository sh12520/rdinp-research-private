---
type: results-report
date: 2026-09-11
experiment_line: proof-timing
round: 1
purpose: deadline-composition
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day36/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day36/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day36/analysis-output/study-summary.json
linked_experiments:
  - 2026-09-11--proof-boundary-grid--r01--finite-domain-admission.md
linked_results:
  - 6g-rdinp-v0.4-draft/replica-proof-timing.schema.json
  - 6g-rdinp-v0.4-draft/reference/proof_timing.py
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Proof Timing / Round 1 / Deadline Composition / 2026-09-11

## 1. Executive Summary

Day36把Day35的证明字节与分片资源转换为顺序停止等待ARQ下的证明交付时间，并与其他恢复阶段合成为完整恢复界。6,912个有限Profile全部满足截止时间等号接受、少1 ms拒绝和第`B_frag+1`次连续丢片报告假设越界。

有限域恢复界为26–382 ms，中位数79 ms。固定100 ms只接受4,671/6,912个Profile，说明紧凑编码和消息尺寸准入通过后，仍需独立执行时间准入。

## 2. Experiment Identity and Decision Context

Day35已经证明最终证明线长可被资源门禁约束，但尚未回答分片、连续丢失和重传是否能在恢复截止时间内完成。本轮为停止等待传输定义唯一公式、输入Schema、结果Schema和HTTP准入接口。

预注册问题与有限域见`experiments/day36/research-question.md`。其他重传机制被明确排除，避免使用一个公式混合整消息重传、滑动窗口或FEC。

## 3. Setup and Evaluation Protocol

网格包含3种证明线长、3种分片载荷、3种连续丢片界，以及重传间隔、成功RTT、编码、重组、验签、持久化、时钟误差和其他恢复阶段的八个二值时间分量，共6,912个Profile。

每个Profile执行三条核心oracle：剩余时间等于计算恢复界；剩余时间少1 ms；运行时连续丢片比声明上界多1。另行检查分片数复算、时间分量单调性和丢失等待/成功RTT不重复计数。

## 4. Main Findings

| 证据 | 结果 |
|---|---:|
| 唯一时间Profile | 6,912/6,912 |
| 截止时间等号接受 | 6,912/6,912 |
| 截止时间少1 ms拒绝 | 6,912/6,912 |
| `B_frag+1`假设越界 | 6,912/6,912 |
| Day36研究测试 | 9/9 |
| Day35回归 | 9/9 |
| 接口一致性 | 57/57 |

固定100 ms条件下，4,671个Profile可准入，2,241个必须发送前拒绝。最坏有限网格Profile包含14个分片、`B=2`、8 ms重传间隔、5 ms成功RTT和1 ms时钟误差，总恢复界382 ms。

## 5. Statistical Validation

这是预声明有限域的算术全枚举，不是随机运行，因此没有适用的p值、置信区间或抽样效应量。26–382 ms是网格精确范围，79 ms是等权网格中位数；固定100 ms的67.58%接受率不能解释为真实网络成功概率。

本轮的所有毫秒输入都是假设合同，不是测量值。结果只验证公式实现、边界语义和组合逻辑，不能升级为无线设备WCET证据。

## 6. Figure-by-Figure Interpretation

![100ms准入矩阵](6g-rdinp-v0.4-draft/experiments/day36/analysis-output/figures/figure-01-100ms-admission.svg)

图1用于观察证明长度与`B_frag`对100 ms可行域的共同影响。证明越长、连续丢片界越大，可行比例越低，说明两个变量必须在同一Profile中绑定。

![恢复界范围](6g-rdinp-v0.4-draft/experiments/day36/analysis-output/figures/figure-02-recovery-bound-ranges.svg)

图2显示相同证明长度仍对应较宽的恢复界范围。消息线长只能确定分片数，不能独立确定截止时间；重传和处理合同仍是必要输入。

![最坏Profile组成](6g-rdinp-v0.4-draft/experiments/day36/analysis-output/figures/figure-03-worst-case-composition.svg)

图3分解有限域最大382 ms。分片停止等待传输占主要部分，因此下一阶段应优先验证分片/ACK轨迹，而不是继续优化本机平均验签时间。

## 7. Failure Cases / Negative Results / Limitations

固定100 ms拒绝2,241个Profile，这是预期的失败关闭结果。分片数声明不匹配返回`PROOF_TIMING_PROFILE_INVALID`；截止时间不足返回`DEADLINE_BUDGET_INSUFFICIENT`；连续丢片超界返回`ASSUMPTION_BOUND_EXCEEDED`，三者不能混用。

没有使用真实网络、调度器或硬件测量。成功RTT、重传间隔和处理WCET均由Profile输入，尚未证明可由现实6G底层提供。模型也尚未覆盖乱序、重复、ACK丢失与重组缓存状态。

## 8. What Changed Our Belief

Day35表明紧凑证明扩大字节可行域；Day36进一步证明字节可行不推出时间可行。确定性协商必须具有两级准入：先检查最终wire/分片资源，再检查所有恢复阶段能否被剩余截止时间覆盖。

## 9. Next Actions

1. Day37实现可控离散事件分片网络。
2. 覆盖延迟上界、连续丢片、ACK丢失、重复和乱序轨迹。
3. 验证所有假设内轨迹完成时间不超过Day36公式。
4. 验证第`B+1`次连续丢片只触发假设越界，不改变决定安全性。
5. 将网络轨迹接入LEARN持久化状态，为Day39端到端DB-C2PC恢复做准备。

## 10. Artifact and Reproducibility Index

- 时间合同Schema：`6g-rdinp-v0.4-draft/replica-proof-timing.schema.json`
- 结果Schema：`6g-rdinp-v0.4-draft/replica-proof-timing-result.schema.json`
- OpenAPI：`6g-rdinp-v0.4-draft/proof-timing.openapi.yaml`
- 参考公式：`6g-rdinp-v0.4-draft/reference/proof_timing.py`
- 原始网格：`6g-rdinp-v0.4-draft/experiments/day36/data/timing-grid.csv`
- 机器结果：`6g-rdinp-v0.4-draft/experiments/day36/analysis-output/study-summary.json`
- 严格分析：`6g-rdinp-v0.4-draft/experiments/day36/analysis-output/`
- SHA-256清单：`6g-rdinp-v0.4-draft/experiments/day36/study-manifest.json`
- 复现命令：`pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day36\Test-ProofTimingStudy.ps1'`

当前目录未绑定Obsidian项目知识库，因此未进行外部知识库回写。
