---
type: results-report
date: 2026-09-11
experiment_line: negotiation-timeline
round: 1
purpose: composed-safety-liveness
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day42/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day42/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day42/research-question.md
linked_results:
  - 2026-09-11--selection-reservation--r01--profile-update-atomicity.md
---

# Negotiation Timeline / Round 1 / Composed Safety-Liveness / 2026-09-11

## 1. Executive Summary

第42天把有界无线消息传输、反馈感知模式重选择、多资源预留和COMMIT终态组合为完整协商时间线。317个模式切换Profile、12个时序合同和8个场景完全交叉，共30,432次执行，全部同时满足资源安全、决定一致和截止前终止。

19,020条成功路径各形成一个COMMIT；11,412条资源拒绝、时间拒绝或假设越界路径保持`decision=NONE`。一次Profile重选择的确定性时延代价被量化为一个完整双向周期`H_IR+H_RI`。

## 2. Experiment Identity and Decision Context

Day41只验证了资源事务本身，没有证明把事务放回PROPOSE/OFFER/COMMIT消息链后仍能按时完成。本轮锁定三项同时成立的组合性质，而不是分别报告资源、网络和状态机的局部正确性。

主要决策问题是：是否可以把普通协商和一次在途Profile更新分别表示为固定消息腿之和，并为资源不足、B+1连续丢包与H-1时间不足给出截止前无决定终态。

## 3. Setup and Evaluation Protocol

每个方向采用安全界`H_X=S_X+B_X×R_X+D_X+P_X+2ε`。12个合同来自`B∈{0,1,2}`、`R∈{4,8}`、方向时延两档；与Day40全部317个MODE_SWITCH Profile交叉。

八类路径为普通提交、B边界丢包提交、可行Profile更新、资源不足更新、陈旧更新后提交、COMMIT因果先行、COMMIT腿B+1丢包和总预算H-1。评价单位是一条终态时间线，指标为资源安全、决定一致、截止终止、终态码和截止余量。

## 4. Main Findings

- 资源安全：30,432/30,432；
- 决定一致：30,432/30,432；
- 截止前终止：30,432/30,432；
- 唯一COMMIT：19,020；
- 无决定拒绝或终止：11,412。

普通协商最坏界为`2(H_IR+H_RI)`；一次Profile重选择为`3(H_IR+H_RI)`。在本研究合同中，一个双向周期为15–53 ms，中位数30 ms，因此重选择增加15–53 ms。

## 5. Statistical Validation

研究域为317×12×8的完全枚举，不是随机样本，因此30,432/30,432是域内精确计数，不报告置信区间、p值或抽样效应量。各场景均包含3,804条时间线。

B边界场景全部恰在闭截止时间成功；B+1场景全部在保护时刻释放TENTATIVE且不形成决定；H-1场景全部发送前拒绝。这三组构成确定性边界的正向、假设越界和预算不足对照。

## 6. Figure-by-Figure Interpretation

`figure-01-terminal-outcomes.svg`区分五类确认路径和三类无决定路径。它说明“截止前终止”不等于一律成功，而是必须得到可解释且资源安全的终态。

`figure-02-composed-bounds.svg`比较12个合同下的普通界和重选择界。两者差值始终等于一个双向周期，因此OFFER窗口必须在每次有效重选择后重算。

`figure-03-deadline-slack.svg`显示七类执行路径在构造的最坏边界上余量为0；H-1场景则在发送前拒绝。由此确定协议的截止语义是闭区间，并禁止时间不足后仍启动协商。

## 7. Failure Cases / Negative Results / Limitations

资源不足更新会释放旧预留并结束协商，不提供高可用回退；这是避免继续使用已违反新Profile的旧模式所付出的可用性代价。B+1只证明按时无决定终止，不证明越界网络何时恢复。

离散事件时间由解析上界推进，没有运行真实无线栈、独立时钟或多进程资源代理。COMMIT与Profile更新使用单账本持久化顺序形成因果全序；跨节点场景仍需共识日志或可验证序号。

## 8. What Changed Our Belief

此前可以把资源安全和截止时间看作两个串联检查；本轮显示它们必须共享同一窗口状态。重选择不仅改变模式与资源，还会增加完整往返，因此旧`commitBy`即使资源仍可用也可能已经失效。

此外，COMMIT竞态不能用“Profile版本永远优先”或“COMMIT永远优先”的静态规则解决，应以可审计持久化因果顺序决定：先提交则冻结，先替换则旧围栏失效。

## 9. Next Actions

Day43应把单进程事件模型升级为两个代理与独立SQLite账本，通过真实本地RPC注入消息重排、重复、进程崩溃和时钟偏差。重点验证终态证据能否在重启后重建，以及资源代理一方崩溃时是否仍保持单一决定和截止前失败关闭。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day42/Test-NegotiationTimelineStudy.ps1`
- 30,432条时间线：`data/timeline-results.csv`
- 代表性逐事件跟踪：`data/representative-scenarios.json`
- 严格分析：`analysis-output/analysis-report.md`
- 统计附录：`analysis-output/stats-appendix.md`
- 图表：`analysis-output/figures/`
- 参考模型：`reference/negotiation_timeline.py`
- 终态证据接口：`negotiation-terminal-trace.schema.json`、`negotiation-timeline.openapi.yaml`
- 协议规范：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第29节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
