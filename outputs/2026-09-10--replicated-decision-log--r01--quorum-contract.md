---
type: results-report
date: 2026-09-10
experiment_line: replicated-decision-log
round: 1
purpose: quorum-contract
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day29/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day29/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day29/data/quorum-fault-matrix.csv
linked_experiments:
  - 2026-09-10--distributed-commit--r01--deadline-certified-2pc.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Replicated Decision Log / Round 1 / Quorum Contract / 2026-09-10

## 1. 执行摘要

本轮把第28天抽象的“线性一致持久决定日志”展开为三个独立SQLite副本上的最小`PROMISE → ACCEPT → LEARN`可执行契约。关键结论是：三副本镜像写入本身不能支持DB-C2PC恢复；恢复者必须先取得promise quorum，并继承该法定人数返回的最高ballot accepted值。

有限矩阵包含40个有法定人数场景和3个单副本负向场景。40个场景的预期决定错误、单决定不变量错误、旧epoch隔离错误和三副本修复错误均为0；3个无人数场景全部显式拒绝。10项持久状态回归和2个Schema正负向量全部通过。

## 2. 实验身份与决策背景

- 实验线：replicated-decision-log；
- 轮次：r01；
- 目的：确定RDINP对复制决定存储的最小安全契约；
- 上游：第28天DB-C2PC依赖一个线性一致唯一决定日志；
- 决策压力：不能把单机SQLite结果直接写成“分布式确定性”。

本仓库没有绑定Obsidian知识库，因此报告写入本地`outputs`，没有执行外部知识库回写。

## 3. 设置与评价协议

每个场景使用固定副本集合`r1,r2,r3`，quorum为2。每个副本用独立SQLite文件持久化promise、accepted和learned状态。控制器串行触发故障，以便每条轨迹可复现。

| 因子 | 水平 |
|---|---|
| 初始候选决定 | COMMIT、ABORT |
| 有法定人数布局 | 全部在线、分别固定下线r1/r2/r3 |
| 故障点 | 无故障、PROMISE后、1份ACCEPT后、2份ACCEPT后、1份LEARN后 |
| 无法定人数 | 仅r1、仅r2、仅r3在线 |

主要通过条件是最终决定符合Paxos式值继承规则、一个事务至多一个CHOSEN摘要、旧ballot无法重新获得accept quorum，以及节点恢复后全部三副本学习同一证书。

## 4. 主要发现

| 门禁 | 场景数 | 失败数 |
|---|---:|---:|
| 预期决定 | 40 | 0 |
| 单决定不变量 | 40 | 0 |
| 旧epoch隔离 | 40 | 0 |
| 三副本最终修复 | 40 | 0 |
| 无人数正确拒绝 | 3 | 0 |

PROMISE之后、任何ACCEPT之前崩溃时，没有值被接受，恢复者可以提出新的有效决定。一旦替代协调者的promise quorum观察到accepted值，它就必须继承最高ballot的证书。因而获得法定人数但尚未LEARN的COMMIT，以及只完成部分LEARN的COMMIT，均不能被恢复ABORT覆盖。

## 5. 统计验证

本轮完整枚举声明的43个有限场景，结果是该域内的精确计数，不存在抽样总体。因此不报告p值、置信区间、效应量估计或多重比较校正。

这里的“0次失败”只意味着可执行模型满足当前矩阵，不意味着真实网络中的失败概率为0。推断性统计不适合替代分布式安全不变量检查。

## 6. 逐图解释

### 图1：故障点与最终值来源

![故障点与最终值来源](6g-rdinp-v0.4-draft/experiments/day29/analysis-output/figures/figure-01-decision-source-by-fault.svg)

该图用于区分恢复者何时可以选择新值。只有PROMISE之后且ACCEPT之前的故障会选择恢复请求值；从第一份可见ACCEPT开始，当前固定可用布局中的替代协调者继承初始值。它直接支持`CarryForward`成为规范强制规则。

### 图2：法定人数门禁

![法定人数门禁](6g-rdinp-v0.4-draft/experiments/day29/analysis-output/figures/figure-02-quorum-gate.svg)

40个有法定人数场景全部安全完成，3个单副本场景全部拒绝。该结果支持把“多数派可用”写入确定性准入条件，而不是看到一个副本仍在线就继续签发决定。

## 7. 失败、负向结果与局限

- 少于两个副本时无法形成决定，这是协议必要拒绝，不是待隐藏的实现失败；
- 当前控制器在一个Python进程中串行操作三个数据库，不包含真正的RPC、并发领导者或选举实现；
- 副本不可用布局在一次场景内固定，没有覆盖ACCEPT之后故障节点迁移；
- 未覆盖任意长分区、两个并发故障、磁盘损坏、成员变更和拜占庭副本；
- 证书密码学验证仍由上层DB-C2PC契约代表；
- 本轮没有测量或证明`C_recovery`。

## 8. 本轮改变了什么认识

“复制决定日志”不能只定义为把COMMIT写到多个节点。真正决定恢复安全的是三个细节：副本持久promise、替代协调者继承最高accepted值、以及新ballot对旧协调者的法定人数隔离。LEARN只是传播已经选择的值，不是决定是否成立的唯一依据。

因此，第28天的线性一致存储假设现在被分解成了可测试的协议接口和五条不变量，而不再是一个无法检查的黑箱前提。

## 9. 下一步

第30天应把当前串行模型改造成真实多进程故障注入环境：三个副本进程、一个协调者进程、一个恢复者进程，通过本机RPC发送PROMISE/ACCEPT/LEARN。新增故障应包括节点在ACCEPT后切换失效、旧协调者与恢复者并发、消息重复/乱序和进程重启。

这一步只测经验恢复时间和状态安全。普通操作系统上的P99或观测最大值必须继续标为`EMPIRICAL_PROBABILISTIC`，不能直接填入确定性`C_recovery`。

## 10. 成果与复现索引

- [严格分析](6g-rdinp-v0.4-draft/experiments/day29/analysis-output/analysis-report.md)
- [证据附录](6g-rdinp-v0.4-draft/experiments/day29/analysis-output/stats-appendix.md)
- [故障矩阵](6g-rdinp-v0.4-draft/experiments/day29/data/quorum-fault-matrix.csv)
- [无人数负向用例](6g-rdinp-v0.4-draft/experiments/day29/data/no-quorum-cases.csv)
- [研究问题](6g-rdinp-v0.4-draft/experiments/day29/research-question.md)
- [故障模型](6g-rdinp-v0.4-draft/experiments/day29/fault-model.md)
- [三副本参考模型](6g-rdinp-v0.4-draft/reference/replicated_decision_log.py)
- [复制记录Schema](6g-rdinp-v0.4-draft/replicated-decision-record.schema.json)

复现命令：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day29\Test-ReplicatedDecisionLog.ps1'
```
