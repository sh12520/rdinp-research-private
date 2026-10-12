---
type: results-report
date: 2026-09-10
experiment_line: multiprocess-recovery
round: 1
purpose: crash-injection
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day30/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day30/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day30/data/multiprocess-fault-results.csv
linked_experiments:
  - 2026-09-10--replicated-decision-log--r01--quorum-contract.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Multiprocess Recovery / Round 1 / Crash Injection / 2026-09-10

## 1. 执行摘要

本轮把第29天同一Python进程内的三副本控制模型升级为真实操作系统进程：三个副本进程分别监听本机HTTP端口、分别持有SQLite文件；协调者和恢复者也是独立进程，并在指定持久化阶段用`os._exit`真实退出。

12类场景各执行3个独立事务，共36次。预期决定错误和单决定错误均为0；18次预定协调者崩溃全部由非零退出码确认；旧协调者并发隔离3/3，无人数拒绝3/3。结果支持Day29安全契约跨越进程和RPC边界，但不构成生产共识实现或确定性恢复时间证明。

## 2. 实验身份与决策背景

- 实验线：multiprocess-recovery；
- 轮次：r01；
- 目的：验证真实进程退出、重启和RPC重传下的决定唯一性；
- 上游结果：Day29有限矩阵要求promise quorum、最高accepted值继承和epoch fencing；
- 决策问题：这些性质是否只是同进程调用顺序造成的假象。

本地仓库没有绑定Obsidian知识库，因此报告写入`outputs`，未执行外部知识库回写。

## 3. 设置与评价协议

副本使用Python标准库`HTTPServer`，每个进程拥有一个SQLite数据库。协调者worker按`PROMISE → ACCEPT → LEARN`执行，并在指定阶段写入标记后立即退出。恢复者使用不同`coordinatorRank`生成更高ballot。

| 场景 | 关键故障 | 期望 |
|---|---|---|
| P01 | 无故障 | COMMIT |
| P02 | PROMISE后崩溃 | ABORT |
| P03 | 一份ACCEPT后崩溃 | 观察到accepted时继承COMMIT |
| P04 | 两份ACCEPT后崩溃 | COMMIT |
| P05 | 一份LEARN后崩溃 | COMMIT并修复 |
| P06 | 唯一接受者随后失效 | ABORT |
| P07 | 两份接受后一个接受者失效 | COMMIT |
| P08 | 旧协调者与恢复者并发 | ABORT且旧者被隔离 |
| P09 | 重复RPC | 幂等COMMIT |
| P10 | LEARN先于本地ACCEPT | 有法定证明时学习COMMIT |
| P11 | 副本停止并重启 | 修复为COMMIT |
| P12 | 只剩一个副本 | 拒绝形成决定 |

主要指标为预期终态、CHOSEN摘要数量、真实崩溃退出、旧epoch隔离和无人数拒绝。墙钟时间仅作为诊断指标。

## 4. 主要发现

| 门禁 | 结果 |
|---|---:|
| 预期终态正确 | 36/36 |
| 单决定安全 | 36/36 |
| 预定协调者崩溃被真实观察 | 18/18 |
| 旧协调者隔离 | 3/3 |
| 无法定人数正确拒绝 | 3/3 |

P06与P07构成最关键的一对边界反例。P06中COMMIT只写到r1，随后r1不可达；它从未形成法定人数，因此r2/r3可以安全选择ABORT。P07中COMMIT已经写到r1/r2，随后r1不可达；恢复法定人数r2/r3与原法定人数相交于r2，因此必须继承COMMIT。

这说明协议不能把“曾经看到一份ACCEPT”和“已经形成决定”混为一谈，也不能在恢复时忽略法定人数交集返回的accepted值。

## 5. 统计验证

功能性结果是36个预声明执行实例的精确计数。每类只有3次，且场景之间执行工作量不同，没有定义可抽样的真实部署总体，因此不报告p值、置信区间、效应量或跨场景显著性比较。

最终复现实验的场景墙钟时间中位数为1,130.49 ms，范围186.96–5,365.16 ms。P12约5.3秒主要来自不可达HTTP端点的超时路径；这不是无线或复制协议固有时延。该数据只能用于发现测量拆分需求，不能写入`C_recovery`。

## 6. 逐图解释

### 图1：场景安全门禁

![多进程故障场景门禁](6g-rdinp-v0.4-draft/experiments/day30/analysis-output/figures/figure-01-scenario-gates.svg)

该图用于检查是否存在某一类进程故障系统性失败。12类场景均为3/3通过，支持继续保留当前RPC原型用于形式化映射和后续定时分解；由于每类仅3次，它不能证明未测试故障也安全。

### 图2：诊断性墙钟时间

![诊断性墙钟时间](6g-rdinp-v0.4-draft/experiments/day30/analysis-output/figures/figure-02-diagnostic-wall-time.svg)

图中点为每类3次的中位数，线为min–max。不同场景包含不同数量的进程启动、RPC超时和副本重启，因此不能把高低差异解释成机制性能优劣。它改变的研究决策是：后续必须分别测量故障检测、promise quorum、accept quorum和learn传播。

## 7. 失败、负向结果与局限

- P12必须等待本机HTTP超时后才能拒绝，暴露了故障检测配置对恢复时间的主导作用；
- 每类3次不足以估计任何部署时延分布；
- 本机回环网络没有无线丢包、时延抖动和跨主机时钟问题；
- `HTTPServer`和当前worker不是生产Raft/Paxos实现；
- LEARN中的`acceptedBy`在实验中是可信输入，尚未做副本签名证明验证；
- 没有覆盖磁盘损坏、拜占庭节点、成员变更、多事务并发和资源竞争；
- 墙钟结果不是WCET，也不满足`LOWER_LAYER_DETERMINISTIC`证据要求。

## 8. 本轮改变了什么认识

Day29的安全性质没有依赖三个副本共享一个进程才能成立。真实进程退出后，稳定写入的promise和accepted状态足以让恢复者重建决定；同时，故障检测超时成为`C_recovery`中不可忽略且可能占主导的部分。

本轮还明确了同ballot消息必须幂等。无线网络中的重复传输不应生成新ballot或新签名决定，否则会把可靠性重传错误地转换成协调者竞争。

## 9. 下一步

第31天应建立DB-C2PC加三副本日志的TLA+模型，重点检查：单决定、COMMIT有效性、法定人数值继承、旧epoch隔离、PREPARED不得本地ABORT，以及在明确公平性和有界恢复假设下的终止性。

第32天再进行恢复路径定时分解。应将`C_recovery`拆为故障检测、恢复协调者启动、promise quorum、accept quorum、证书处理和learn传播，并区分经验Profile与确定性下层契约。

## 10. 成果与复现索引

- [严格分析](6g-rdinp-v0.4-draft/experiments/day30/analysis-output/analysis-report.md)
- [统计边界](6g-rdinp-v0.4-draft/experiments/day30/analysis-output/stats-appendix.md)
- [执行级数据](6g-rdinp-v0.4-draft/experiments/day30/data/multiprocess-fault-results.csv)
- [研究问题](6g-rdinp-v0.4-draft/experiments/day30/research-question.md)
- [场景矩阵](6g-rdinp-v0.4-draft/experiments/day30/scenario-matrix.md)
- [副本RPC服务器](6g-rdinp-v0.4-draft/experiments/day30/rpc_replica_server.py)
- [协调者worker](6g-rdinp-v0.4-draft/experiments/day30/rpc_coordinator_worker.py)
- [进程与RPC控制器](6g-rdinp-v0.4-draft/experiments/day30/rpc_process_cluster.py)

复现命令：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day30\Test-MultiprocessFaultStudy.ps1'
```
