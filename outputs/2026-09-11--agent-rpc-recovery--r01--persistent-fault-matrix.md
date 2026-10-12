---
type: results-report
date: 2026-09-11
experiment_line: agent-rpc-recovery
round: 1
purpose: persistent-fault-matrix
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day43/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day43/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day43/research-question.md
linked_results:
  - 2026-09-11--negotiation-timeline--r01--composed-safety-liveness.md
---

# Agent RPC Recovery / Round 1 / Persistent Fault Matrix / 2026-09-11

## 1. Executive Summary

第43天将协商拆为真实INITIATOR和RESPONDER进程，每个进程使用独立SQLite账本，通过localhost JSON/HTTP交换消息。四类模式转换、10类故障和3个独立进程工作区形成120次执行，120/120同时满足资源安全、跨代理决定一致和逻辑截止前终止。

96次双方形成COMMIT，24次时钟假设越界或对端不可达保持双方NONE。响应方和发起方的三类崩溃点均从原SQLite正确恢复，没有因为响应丢失形成第二个决定。

## 2. Experiment Identity and Decision Context

Day42证明的是单进程事件模型。第43天检验这些语义是否依赖共享内存或理想原子步骤，特别关注“状态已经持久化、但RPC响应尚未送达”这一最危险崩溃窗口。

决策标准不是RPC是否从未失败，而是故障发生后能否查询持久状态、重放同一决定，并保证无证据的一方不会单边确认。

## 3. Setup and Evaluation Protocol

从Day40四种模式转换各选一个真实Profile。INITIATOR和RESPONDER分别运行独立HTTP进程，拥有独立数据库、消息去重表和事件表。每类故障在3个全新临时工作区重复，因此每类有12次执行，总计120次。

故障包括重复消息、COMMIT早于OFFER、响应方在OFFER或COMMIT持久化后立即退出、发起方在OFFER持久化后退出、偏差ε及ε+1、对端不可达，以及Profile更新后旧围栏COMMIT。进程恢复使用原数据库文件重新启动。

## 4. Main Findings

- 全部门禁：120/120；
- 资源安全：120/120；
- 发起方与响应方决定一致：120/120；
- 逻辑截止前终止：120/120；
- COMMIT/COMMIT：96；NONE/NONE：24。

响应方崩溃恢复24/24：OFFER后恢复为OFFERED，COMMIT后恢复为COMMITTED。发起方OFFER后崩溃恢复12/12为OFFERED。重复消息12/12只写入一次事件；乱序COMMIT 12/12在无前置OFFER时被拒绝；旧围栏12/12被拒绝后由新围栏完成提交。

## 5. Statistical Validation

本轮是固定功能故障矩阵，不是随机部署抽样。120/120及各场景12/12为完整矩阵精确计数，因此不报告成功率置信区间、p值或多重比较结果。

每个场景的墙钟耗时提供均值、样本标准差、中位数和min–max，但只用于发现重启与RPC超时的工程成本。不同场景包含不同数量的进程操作，不满足性能因果比较前提。

## 6. Figure-by-Figure Interpretation

`figure-01-fault-gates.svg`显示10类场景均为12/12通过。它支持把单进程语义提升为双代理原型，但不能外推现场故障率。

`figure-02-cross-agent-decisions.svg`显示P08时钟越界和P09对端不可达均为双方NONE，其余场景均为双方COMMIT，没有单边或冲突格。这是本轮最重要的跨代理一致性证据。

`figure-03-wall-clock-diagnostic.svg`显示含进程重启或连接超时的场景耗时明显更宽。该图的作用是提示下一轮必须给恢复路径单独建立认证上界，而不是把本机观测值直接写入Guarantee Profile。

## 7. Failure Cases / Negative Results / Limitations

ε+1场景全部失败关闭，说明协议不会通过临时放宽时钟裕量换取成功；对端不可达也不会单边确认。这两类“失败”是预期的安全结果。

当前HTTP运行在同一主机，没有真实无线丢包、跨主机网络分区、NTP/PTP同步故障或资源代理间分布式事务。SQLite提供单代理本地原子性，尚未证明多个资源所有者之间的提交一致性。Python HTTPServer也是研究原型，不是性能实现。

## 8. What Changed Our Belief

Day42的因果规则只有与持久化顺序绑定才可在崩溃后成立。单纯依赖“先处理COMMIT、后处理更新”的内存顺序无法恢复；必须把决定、围栏、选择摘要和消息去重结果放进同一事务。

同时，响应丢失不等于操作失败。恢复方必须先查询对端持久状态：查询到COMMITTED就重放同一决定，查询不到证据才允许在保护截止时间结束为NONE。

## 9. Next Actions

Day44应把两个逻辑代理扩展为“协商代理 + 两个独立资源代理”，采用准备/提交或已有DB-C2PC证明，并注入一个资源代理在PREPARE、COMMIT及回执阶段崩溃。研究重点是端到端协商决定与多资源实际提交是否保持原子对应。

另一路后续工作是把本机恢复墙钟替换为可认证恢复上界，包括进程拉起、SQLite恢复、状态查询和决定重放四部分。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day43/Test-AgentRpcRecoveryStudy.ps1`
- 执行明细：`data/agent-fault-results.csv`
- 故障证据：`data/representative-scenarios.json`
- 恢复状态向量：`data/representative-recovered-state.json`
- 严格分析：`analysis-output/analysis-report.md`
- 统计与图表：`analysis-output/stats-appendix.md`、`analysis-output/figures/`
- 代理实现：`agent_rpc_server.py`、`agent_process_harness.py`
- 接口：`agent-persistent-state.schema.json`、`agent-recovery.openapi.yaml`
- 协议规范：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第30节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
