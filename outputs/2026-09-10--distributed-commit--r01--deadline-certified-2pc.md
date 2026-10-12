---
type: results-report
date: 2026-09-10
experiment_line: distributed-commit
round: 1
purpose: deadline-certified-2pc
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day28/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day28/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day28/data/finite-executions.csv
linked_experiments:
  - 2026-09-10--multi-resource--r01--atomic-bundle.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Distributed Commit / Round 1 / Deadline-Certified 2PC / 2026-09-10

## 1. 执行摘要

本轮回答第27天留下的问题：当一个Bundle的资源由多个独立Agent管理且协调者可能崩溃时，如何同时避免普通2PC阻塞和“本地超时即ABORT”造成的决定分裂。

在256个恢复Profile、14个故障/边界类、3种机制组成的10,752次有限域执行中，普通2PC有3,072/3,584次在终止守卫仍阻塞；本地超时ABORT虽不阻塞，却产生256次参与者不一致和2,560次与持久决定冲突。RDINP DB-C2PC的阻塞、一致性破坏、持久决定冲突、假提交和验证失败均为0。

协议决策是采用“半开投票截止点 + 线性一致唯一决定日志 + 签名决定证书 + 有界恢复”。如果不能证明恢复时间或决定日志契约，则在PREPARE前拒绝确定性准入。

## 2. 问题与机制

研究问题是：协调者在PREPARE之后、决定写入前后或广播中途崩溃时，多个独立资源Agent能否在截止时间内获得相同的COMMIT/ABORT结果，同时不把尚未确认的结果伪装成成功。

候选机制DB-C2PC固定`bundleDigest`、参与者集合、协调者epoch、`decisionBy`和`terminalGuard`。参与者持久化PREPARED/NO投票；PREPARED不得本地超时回滚。决定日志通过单次compare-and-set保存唯一证书；从`decisionBy`起，如果不存在决定，恢复权威才可写入ABORT。

## 3. 有限域与评价协议

Profile网格如下：

| 因子 | 水平 |
|---|---|
| 参与者数 | 2、3 |
| 连续丢包上界`B` | 0、2 |
| 重传间隔`R` | 10、30 ms |
| 单向时延`D` | 10、40 ms |
| 接收处理`P` | 5、15 ms |
| 时钟误差`ε` | 0、2 ms |
| 发送安全处理`S` | 1、5 ms |
| 恢复上界`C_recovery` | 0、50 ms |

共256个Profile。每个Profile执行14类：无故障提交、参与者NO、四个协调者崩溃点、精确边界、预算短1 ms、`B/D/C/S/2ε`分别越界1、证书篡改。三种机制各执行3,584次。

主要门禁是：`blockedAtGuard=0`、`agreementViolation=0`、`durableDecisionConflict=0`、`falseCommit=0`。DB-C2PC还要求每个边界用例符合预声明判定。

## 4. 主要结果

| 机制 | 执行数 | 守卫时阻塞 | 参与者不一致 | 持久决定冲突 | 假提交 |
|---|---:|---:|---:|---:|---:|
| 普通2PC | 3,584 | 3,072 | 0 | 0 | 0 |
| 本地超时ABORT | 3,584 | 0 | 256 | 2,560 | 0 |
| RDINP DB-C2PC | 3,584 | 0 | 0 | 0 | 0 |

普通2PC只在无故障提交和参与者NO两类按时终止；其余12类各有256次阻塞。本地超时ABORT把“不能决定”改成了“各自决定”，在广播中途崩溃时出现256次COMMIT/ABORT分裂，并在十类场景中共出现2,560次与持久日志相反的本地终态。

DB-C2PC在Profile内返回同一认证决定。预算短1 ms时，256个Profile全部在PREPARE前拒绝；六类假设越界或证书篡改均进入`RECOVERY_REQUIRED`，没有产生假COMMIT。

## 5. 时间与决定不变量

安全消息路径和恢复组成新的准入界：

```text
H_X^secure = S_X + B_X × R_X + D_X + P_X + 2ε
G_X^decision = C_recovery + H_X^secure
terminalGuard - decisionBy >= G_X^decision
```

投票窗口采用`[start, decisionBy)`；等于`decisionBy`时不得再写COMMIT。从该时刻起，恢复权威读取已有证书，或在决定为空时原子写ABORT。这个半开区间消除了协调者恰好在截止点写COMMIT、恢复者同时写ABORT的语义歧义。

## 6. 逐图解释

### 图1：普通2PC阻塞位置

![普通2PC阻塞](6g-rdinp-v0.4-draft/experiments/day28/analysis-output/figures/figure-01-blocking-by-case.svg)

图中定位了协调者不可用和边界异常下的PREPARED阻塞。含义不是“2PC总会失败”，而是没有恢复时间契约时不能给出本课题要求的截止时间终止保证。

### 图2：本地超时决定冲突

![本地超时决定冲突](6g-rdinp-v0.4-draft/experiments/day28/analysis-output/figures/figure-02-durable-conflict-by-case.svg)

本地ABORT可以使状态机停止等待，却可能与已持久化COMMIT矛盾。它证明“按时终止”必须和“所有参与者服从同一决定”联合评价。

### 图3：DB-C2PC边界判定

![DB-C2PC边界判定](6g-rdinp-v0.4-draft/experiments/day28/analysis-output/figures/figure-03-certified-verdict-by-case.svg)

所有256个Profile在14类用例上的预期判定均通过；假设外输入不是被计为成功，而是显式降级到`RECOVERY_REQUIRED`。

### 图4：决定预算空间

![决定预算空间](6g-rdinp-v0.4-draft/experiments/day28/analysis-output/figures/figure-04-decision-bound-profile-space.svg)

`C_recovery`对准入界产生直接平移，说明故障恢复不能作为协议外的运维参数；它必须进入签名Profile和截止时间计算。

## 7. 统计解释与证据边界

本轮完整枚举预先声明的有限域，因此计数是该域内的精确结果，不适用p值、置信区间、效应量估计或多重比较校正。不能把“0次失败”解释成真实部署失败概率为0。

模拟假设线性一致的持久决定日志、有界crash recovery、有界无线传输/处理/时钟误差和有效认证。它没有证明任意长分区、日志永久丢失、非线性一致存储、拜占庭节点或跨域密钥撤销下的活性。

## 8. 参考实现与接口成果

SQLite参考实现把决定写入放在`BEGIN IMMEDIATE`事务和`decision IS NULL`条件更新中。8项测试覆盖：全PREPARED提交、NO拒绝、截止前禁止推定ABORT、截止点ABORT、持久COMMIT重放、篡改证书、终止守卫和并发决定。

接口新增：

- `POST /rdinp/v0.4/distributed-bundles/{transactionId}/votes`；
- `POST /rdinp/v0.4/distributed-bundles/{transactionId}/decision-queries`；
- `prepare-vote.schema.json`、`prepare-vote-receipt.schema.json`；
- `decision-query.schema.json`、`decision-certificate.schema.json`。

整体接口回归现为21个生成向量和47项测试，全部通过。

## 9. 失败、局限与下一步

- 当前SQLite只代表单机线性化点，不等于多副本共识实现；
- `authenticated=true`仍代表外层已经完成第13章真实签名验证；
- `RECOVERY_REQUIRED`是安全的非成功终态，但假设外情况下可能继续占用PREPARED资源；
- 尚未测量Raft/Paxos日志法定人数、故障检测和领导者切换的WCET；
- 尚未验证两个以上管理域的身份、授权和证书撤销。

下一轮应实现三节点复制决定日志与进程故障注入，实测并分解`C_recovery`，再做TLA+安全/活性模型。只有获得指定硬件、调度与负载条件下的上界证据，才能把该实现接入`LOWER_LAYER_DETERMINISTIC` Profile。

## 10. 成果与复现索引

- [严格分析](6g-rdinp-v0.4-draft/experiments/day28/analysis-output/analysis-report.md)
- [证据附录](6g-rdinp-v0.4-draft/experiments/day28/analysis-output/stats-appendix.md)
- [执行级数据](6g-rdinp-v0.4-draft/experiments/day28/data/finite-executions.csv)
- [研究问题锁定](6g-rdinp-v0.4-draft/experiments/day28/research-question.md)
- [模拟器](6g-rdinp-v0.4-draft/experiments/day28/distributed_commit_simulator.py)
- [持久决定日志](6g-rdinp-v0.4-draft/reference/distributed_bundle_commit.py)
- [决定证书Schema](6g-rdinp-v0.4-draft/decision-certificate.schema.json)
- [OpenAPI](6g-rdinp-v0.4-draft/openapi.yaml)

复现命令：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day28\Test-DistributedCommitStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\conformance\Test-InterfaceConformance.ps1'
```
