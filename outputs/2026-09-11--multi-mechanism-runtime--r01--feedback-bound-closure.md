---
type: results-report
date: 2026-09-11
experiment_line: multi-mechanism-runtime
round: 1
purpose: feedback-bound-closure
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day39/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day39/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day39/research-question.md
linked_results:
  - 2026-09-11--transport-mechanisms--r01--pareto-selection.md
---

# Multi-Mechanism Runtime / Round 1 / Feedback Bound Closure / 2026-09-11

## 1. Executive Summary

第39天把整消息ARQ、分片ARQ、块FEC和混合FEC+ARQ接入事件级执行。19,008条轨迹证明第38天的机制基础上界遗漏ACK/NACK反馈恢复：当允许正反馈丢失时，2,304/2,304条轨迹均超过基础上界，缺口严格等于`C_ack×R_ack`。

加入反馈恢复项后，13,824/13,824条假设内轨迹在修正界内完成一次学习；3,456/3,456条`E+1`轨迹和1,728/1,728条FEC解码失败轨迹在截止时间内零副作用失败关闭。

## 2. Experiment Identity and Decision Context

第38天回答了“哪个机制在固定线长—最坏时延上非支配”，但该时延只计算证明和校验数据交付。本轮决定是否能直接把该值用于端到端准入，或必须增加独立反馈可靠性合同。

预注册假设是：如果接收端已完成恢复但ACK/NACK连续丢失，发送端确认完成时间会超过第38天基础上界；缓存反馈重放可以用一个独立且可加的上界封闭该缺口。

## 3. Setup and Evaluation Protocol

完整枚举864个合同，参数包含证明线长、载荷、E∈{1,2}、重传间隔、成功RTT、时钟误差、链路速率和`C_ack∈{0,1,2}`。四机制均执行无擦除、块首E擦除、分散E擦除、最大反馈丢失和`E+1`越界；两种FEC机制额外执行强制解码失败，总计19,008条轨迹。

`controlRetryIntervalMs`固定4 ms。每种模式的截止时间设为`T_mechanism+C_ack×4`的等号，直接检查闭区间边界。

## 4. Main Findings

- 正常终态：`LEARNED` 13,824次。
- `E+1`轨迹中：2,696次先检测到`ASSUMPTION_BOUND_EXCEEDED`，760次由截止守卫先返回`DEADLINE_EXPIRED`；两类均零学习写入。
- 强制FEC解码失败：`FEC_DECODE_FAILED` 1,728次，全部零学习写入。
- C=0时反馈缺口为0 ms；C=1时1,152/1,152条轨迹缺口为4 ms；C=2时1,152/1,152条轨迹缺口为8 ms。
- 3,456条最大反馈丢失轨迹全部恰在修正截止时间完成，验证闭区间等号语义。

修正执行界范围为：整消息ARQ 22–113 ms、分片ARQ 22–198 ms、块FEC 10–65 ms、混合FEC+ARQ 10–69 ms。

## 5. Statistical Validation

分析单位是完整枚举的确定性轨迹，无随机抽样，因此p值、置信区间和随机效应量不适用。主要判据以完整计数报告：13,824/13,824界内学习、3,456/3,456越界失败关闭、1,728/1,728解码失败关闭以及2,304/2,304基础上界反例。

位置对照显示块首擦除和分散擦除的终态时间在3,456个“合同—模式”配对中完全一致，符合本轮总擦除合同；这不代表现实编码器对任意相关错误模型均具有相同能力。

## 6. Figure-by-Figure Interpretation

`figure-01-feedback-gap.svg`用于回答基础上界是否遗漏反馈恢复。C=1和C=2的柱高精确为4和8 ms，说明缺口与证明大小或传输机制无关，而由缓存反馈重放合同线性决定。因此反馈项应作为独立Profile字段，而不是埋入经验裕量。

`figure-02-terminal-outcomes.svg`审计全部19,008条轨迹的终态。假设内只出现`LEARNED`；擦除越界和解码故障只产生机器可区分的失败终态。该图支持“不从超时制造决定”的安全语义。

`figure-03-corrected-bound-ranges.svg`比较四机制加入反馈恢复后的执行界。FEC模式仍保持较短范围，但所有机制都会随`C_ack`整体增加。由此，机制选择器也必须使用修正界，不能只在运行时增加守卫。

## 7. Failure Cases / Negative Results / Limitations

第38天基础上界在所有2,304条正反馈丢失轨迹上失效，这是一个被确认的负结果。继续使用该值会产生误准入。760条`DEADLINE_EXPIRED`表示截止守卫早于第`E+1`次擦除检测，不代表物理链路原因或事务决定。

本轮FEC为抽象擦除恢复语义，没有调用真实Reed–Solomon/Raptor实现。编解码、缓存反馈持久化和操作系统调度上界仍未经硬件认证；轨迹计数不能解释为现实发生概率。

## 8. What Changed Our Belief

端到端确定性保证不能停在“数据到达接收端”。协议必须定义何时认为协商双方共同知道结果，并为最终ACK/NACK的丢失恢复分配预算。缓存反馈重放使该预算成为简单可组合项，同时避免重新发送完整签名证明。

这也改变了第38天选择器的输入：`controlAckLossBound`和`controlRetryIntervalMs`必须在选择时已知并受到摘要或签名保护。

## 9. Next Actions

第40天重算加入反馈恢复项后的Pareto与准入边界，量化旧选择器的误准入数量、模式切换数量和资源代价。随后选择一个真实FEC库进行编码/解码基准，替换当前声明的1/2 ms处理界。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day39/Test-MultiMechanismExecution.ps1`
- 原始19,008条轨迹：`data/execution-grid.csv`
- 机器汇总：`analysis-output/study-summary.json`
- 严格分析与统计：`analysis-output/analysis-report.md`、`stats-appendix.md`
- 图表说明：`analysis-output/figure-catalog.md`
- 参考实现：`reference/multi_mechanism_network.py`
- Schema：`proof-transport-execution-profile.schema.json`、`proof-transport-execution-trace.schema.json`
- OpenAPI：`proof-transport-runtime.openapi.yaml`

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
