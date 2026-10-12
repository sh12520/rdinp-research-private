---
type: results-report
date: 2026-09-11
experiment_line: proof-transport-mechanisms
round: 1
purpose: pareto-selection
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day38/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day38/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day38/research-question.md
linked_results:
  - 2026-09-11--fragment-network--r01--bounded-trace-validation.md
---

# Proof Transport Mechanisms / Round 1 / Pareto Selection / 2026-09-11

## 1. Executive Summary

本轮把证明传输从固定的顺序停止等待扩展为四机制确定性选择。完整评价1,296个合同和5,184个机制—合同单元后，1,288个合同存在截止时间可行的Pareto模式，8个50 ms合同无机制可行并正确拒绝。所有选择都同时满足截止时间与非支配判据。

选择结果不是“FEC永远最好”：整消息ARQ因零固定冗余被选择1,125次；混合FEC+ARQ、块FEC和分片ARQ分别被选择97、38和28次。在紧截止时间下，预置冗余才成为必要代价。

## 2. Experiment Identity and Decision Context

第37天已经证明顺序分片ARQ在`B_frag`假设内可以按界完成，但尚未回答该机制是否值得在所有资源条件下固定使用。本轮决策问题是：是否应把传输模式写死，还是把模式选择建模为资源感知准入的一部分。

比较使用新的`maxProofBlockErasures=E`统一故障合同。它是每证明块总擦除界，不是连续失败界`B_frag`；这一语义分离是本轮的重要规范结论。

## 3. Setup and Evaluation Protocol

参数域包含3种证明线长、3种分片载荷、3个擦除界、2个重传间隔、2个成功RTT、2个时钟误差、2种链路速率和3个截止时间，笛卡尔积为1,296个合同。每个合同评价四种机制：整消息ARQ、顺序分片ARQ、块FEC和混合FEC+ARQ。

主要目标均为越小越好：`nominalWireBytes`表示无擦除时固定发送字节，`worstLatencyMs`表示在E个擦除合同下的最坏完成时间。弱支配判据保留完全并列点。选择策略在截止时间可行的Pareto点中先最小化固定线长，再最小化最坏时延，最后按规范顺序确定性破同值。

## 4. Main Findings

- Pareto成员计数：整消息ARQ 1,254，顺序分片ARQ 189，块FEC 1,188，混合FEC+ARQ 1,296；同一合同可以有多个并列成员。
- 最终选择：整消息ARQ 1,125，混合FEC+ARQ 97，块FEC 38，顺序分片ARQ 28，拒绝8。
- 50 ms截止时间：424/432可选择、8/432拒绝；100 ms和200 ms均为432/432可选择。
- 零擦除的432个合同全部选择整消息ARQ，说明没有故障冗余需求时，预置校验没有资源优势。
- 正擦除的864个合同中，块FEC最坏线长全部不超过整消息ARQ，因为它补发校验分片而不是完整证明。

## 5. Statistical Validation

本研究是有限参数域的完整枚举，不存在抽样误差。因此不使用p值、置信区间或随机效应量；机制内中位数仅描述等权网格。所有1,288个选择均由逐合同配对检查确认同时满足`deadlineFeasible=true`和`paretoOptimal=true`，8个拒绝合同均不存在截止时间可行候选。

最坏时延范围分别为：整消息ARQ 6–105 ms、顺序分片ARQ 6–190 ms、块FEC 6–57 ms、混合FEC+ARQ 6–61 ms。固定冗余范围分别为0、0、0–2,048和0–1,024 bytes。

## 6. Figure-by-Figure Interpretation

`figure-01-pareto-membership.svg`回答哪些机制在多大合同范围内保持非支配。混合机制在全部1,296个合同中处于前沿，但不等于全部被选中；它的意义是提供稳定的折中点，而不是无条件最优。

`figure-02-selection-by-deadline.svg`显示截止时间直接改变选择分布。50 ms时出现块FEC和混合机制的大量选择以及8个明确拒绝；截止时间放宽后，零固定冗余的ARQ更常满足约束。由此决定把`deadlineMs`纳入选择请求和摘要绑定。

`figure-03-representative-pareto.svg`展示3511 bytes证明、512 bytes载荷、E=2、100 ms截止时间的具体权衡：整消息和分片ARQ都超过截止时间；块FEC为4,535 bytes/49 ms，混合模式为4,023 bytes/53 ms，两者均非支配，选择器按固定线长优先选混合模式。

## 7. Failure Cases / Negative Results / Limitations

8个50 ms合同没有任何机制满足截止时间，选择器返回`NO_TRANSPORT_MECHANISM_FEASIBLE`，而不是选择“最接近”的失败方案。顺序分片ARQ只在189个合同中进入前沿，说明第37天验证其正确性并不等于证明其资源效率最优。

FEC编码1 ms/校验片、解码2 ms/擦除是声明输入，不是目标硬件测量；链路速率和擦除界也不是现实分布样本。本轮不能声称某种机制具有现实成功概率优势。

## 8. What Changed Our Belief

此前可合理采用顺序分片ARQ作为最小可验证机制；本轮证据表明，部署协议不应固定一种传输方式。真正的资源感知应包含“证明大小—链路速率—擦除预算—截止时间—固定冗余”的联合选择，并在无解时确定性拒绝。

同时，连续失败界和块擦除界必须作为两个不同Profile字段保留。把它们混为一个`lossBound`会产生不可审计的保证转换。

## 9. Next Actions

第39天将四机制接入离散事件执行器，验证具体擦除位置、ACK/NACK丢失、FEC恢复与解码失败。优先测试三类边界：E个擦除应恢复、E+1个擦除应失败关闭、完成时刻等于截止时间应接受。动态发现仍不进入当前阶段。

## 10. Artifact and Reproducibility Index

- 实验入口：`6g-rdinp-v0.4-draft/experiments/day38/Test-TransportMechanismStudy.ps1`
- 原始评价：`data/mechanism-grid.csv`
- 选择结果：`data/selection-results.csv`
- 严格分析：`analysis-output/analysis-report.md`
- 统计附录：`analysis-output/stats-appendix.md`
- 图表说明：`analysis-output/figure-catalog.md`
- 机器汇总：`analysis-output/study-summary.json`
- 请求/结果Schema：`proof-transport-selection.schema.json`、`proof-transport-selection-result.schema.json`
- OpenAPI：`proof-transport-selection.openapi.yaml`
- 参考实现：`reference/transport_mechanisms.py`

当前目录未绑定Obsidian知识库，因此没有执行Obsidian回写。
