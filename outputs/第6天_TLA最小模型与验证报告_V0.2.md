# 第6天成果：TLA+ 最小模型与验证报告 V0.2

**课题：** 面向 6G 智能体网络的意图协商协议与机制设计  
**日期：** 2026-09-08  
**依据：** 第3天状态机、第4天时间预算、第5天 JSON Schema  
**本日目标：** 把核心状态与资源副作用变成可执行模型，先检查安全性，再暴露进入有界终止证明前必须解决的竞态

## 1. 结论

已完成一个可由 TLC 穷举执行的 6G-RDINP 双边最小模型。结果分为三类：

1. **并发资源安全通过。** 两个 negotiation 竞争一个资源，完整遍历 5,580 个不同状态，没有发现 11 项安全不变量的反例。
2. **无线故障与重放安全通过。** 在单 negotiation、两个物理副本、任意丢弃、任意接收顺序和一次未认证消息注入下，完整遍历 27,874 个不同状态，没有发现安全不变量反例。
3. **发现一个真实的确定性缺口。** 在无时钟守卫模型中，I 持久化并发送 COMMIT 后，R 可以在 COMMIT 到达前执行预留超时并形成失败决定。TLC 用 7 个状态给出反例。这说明“COMMIT 不接受失败”只保护了 I 的单调性，尚未保证双边决定一致；必须把第4天的 `commitBy`、`reservation.validUntil` 和消息送达上界写进状态机。

负向对照也成功：故意允许第二个协商覆盖已占资源后，TLC 在深度 7 处违反 `NoOverselling`，证明检查器和资源不变量能识别超售缺陷。

## 2. 本次模型范围

### 2.1 保留的协议结构

- 发起方 I 与资源方 R 的独立局部状态；
- `NONE → TENTATIVE → COMMITTED/RELEASED` 的资源账本；
- `PROPOSE → OFFER → COMMIT → COMMIT_ACK` 成功路径；
- `ABORT_REQUEST → ABORT_DECISION` 和 R 本地超时失败路径；
- R 是唯一资源副作用执行者和终局证据签发者；
- `message kind + negotiationId` 的幂等键抽象；
- 物理消息副本、丢失、乱序和未认证消息。

### 2.2 有意省略的内容

- COUNTER 和多轮提议；
- STATUS 查询与恢复；
- 毫秒时钟、截止时间、租约和连续丢包计数；
- 资源快照数值及容量下降界；
- 真实密码运算。

省略这些内容是为了先验证资源和决定的核心安全骨架。它们不能被解释为已证明。

## 3. 建模判断过程

### 3.1 为什么不能只建一个“全局状态”

无线异步网络中，I 已发送 COMMIT 时，R 仍可能处于 RESERVED；R 已提交时，ACK 也可能尚未到达 I。若用一个全局 `state=CONFIRMED/ABORTED`，这些消息在途状态会被抹去，也就看不到最关键的竞态。因此模型分别保存 `iState`、`rState` 和 `ledgerState`。

### 3.2 为什么显式保存副作用历史

仅检查当前 `ledgerState=COMMITTED` 不足以证明不可逆，因为错误模型可能先提交、后回滚。`everCommitted` 是单调历史位；一旦为真，`CommitIsIrreversible` 要求账本、R 状态和成功决定永久保持提交状态。`commitCount` 则直接检查重复 COMMIT 不会执行第二次资源提交。

### 3.3 如何抽象无线网络

`network` 是一个无序集合：任意在途消息都能成为下一条被处理消息，所以覆盖乱序；`Discard` 可移除任意副本，所以覆盖丢失；同一逻辑消息由 `Copies` 生成多个物理副本，所以覆盖重复发送。认证失败消息只能进入网络，不能满足任何业务接收动作的 `authenticated` 守卫。

### 3.4 为什么拆分 TLC 配置

首次把两个协商、两个副本和恶意注入全部组合时，TLC 已生成 31,591,503 个状态、发现 5,476,597 个不同状态，队列仍有 3,050,474 个状态，出现典型状态爆炸。因此改用正交场景：

- `concurrency` 专门检查资源竞争；
- `faults` 专门检查副本、丢包、乱序、重放和认证隔离；
- 两组使用同一模型和同一安全不变量。

这种拆分保留了可解释性和可复现性，但不能替代未来更大范围的组合验证。

## 4. 检查结果

| 配置 | 场景 | 生成状态 | 不同状态 | 深度 | 结果 |
|---|---|---:|---:|---:|---|
| `RDINP_concurrency.cfg` | 2 协商、1 资源、1 副本 | 17,581 | 5,580 | 17 | 11 项不变量全部通过 |
| `RDINP_faults.cfg` | 1 协商、1 资源、2 副本、任意丢弃/顺序、1 次未认证注入 | 160,345 | 27,874 | 15 | 11 项不变量全部通过 |
| `RDINP_commit_timeout_race.cfg` | I 持久化 COMMIT 后 R 本地超时 | 50 | 37 | 7 | 预期反例：`NoAbortAfterPersistedCommit` |
| `RDINP_negative_control.cfg` | 故意允许覆盖已占资源 | 288 | 146 | 7 | 预期反例：`NoOverselling` |

正向配置均显示 `0 states left on queue`，表示该有限配置的可达状态已遍历完毕。这里的结论仅对给定有限实例和抽象成立，不是对任意规模系统的数学归纳证明。

## 5. 已通过的核心性质

### 5.1 资源可行性

```text
NoOverselling:
  对任意 n1 ≠ n2，若二者账本都处于 TENTATIVE 或 COMMITTED，
  则 reservation[n1] ≠ reservation[n2]
```

并辅以 `OwnershipConsistent`，防止出现 negotiation 声称持有资源、而 `heldBy` 指向其他协商的账实不符。

### 5.2 唯一决定与不可逆性

```text
¬(successDecided[n] ∧ abortDecided[n])

everCommitted[n] ⇒
  ledgerState[n] = COMMITTED
  ∧ rState[n] = CONFIRMED
  ∧ successDecided[n]
  ∧ ¬abortDecided[n]
```

`commitCount∈0..1` 以及首次 COMMIT 的守卫共同保证相同 COMMIT 的多个副本不会重复提交资源。

### 5.3 证据约束

R 只有在账本原子变为 COMMITTED 时才能生成 certificate。I 只有收到认证 ACK、且 R 已保存 certificate 和成功决定时，才能把 `certificateKnown` 置真并进入 CONFIRMED。

## 6. TLC 暴露的 COMMIT—超时竞态

最短反例的关键步骤为：

```text
1. IStart:             I 发送 PROPOSE
2. RReceivePropose:    R 进入 EVALUATING
3. RMakeOffer:         R 创建 TENTATIVE 预留并发 OFFER
4. IReceiveOffer:      I 进入 OFFERED
5. ICommit:            I 持久化 COMMIT，进入 COMMITTING，COMMIT 在途
6. RTimeoutAbort:      R 未看到在途 COMMIT，释放预留并形成 ABORT_DECISION
```

结果是：

```text
I: commitPersisted = TRUE, iState = COMMITTING
R: abortDecided = TRUE, rState = ABORTED
Ledger: RELEASED
```

I 按协议不能接受失败决定，但 R 已经不可逆地形成失败决定；若没有额外机制，双方不能在原 negotiation 上得到同一成功或失败证据。

这不是 TLC 的误报，而是无时间语义下真实存在的异步竞态：R 无法观察“仍在网络中的 COMMIT”。解决不能依赖检查在途队列，而必须依赖可验证的时间窗口。

## 7. 对 V0.3 的强制设计修改

下一版模型应引入离散逻辑时钟 `now`，并把第4天公式变成可执行守卫：

```text
commitBy = D - H_IR - H_RI
reservation.validUntil = D - H_RI

I 允许发送 COMMIT：
  now_I <= commitBy

R 允许接受 COMMIT：
  signedCommitTime <= commitBy
  ∧ receiveTime <= reservation.validUntil

R 允许超时释放：
  now_R > reservation.validUntil
```

由于 `reservation.validUntil - commitBy = H_IR`，在 `B_IR/Δ_IR/ρ_I/Π_R/ε` 假设成立时，最晚合法 COMMIT 必须在 R 可释放预留之前送达并完成处理。R 的失败决定随后还预留 `H_RI`，可在 D 前送达 I。

必须同步落实以下协议字段和语义校验：

- OFFER 必含 R 签名的 `commitBy` 与 `reservation.validUntil`；
- COMMIT 必引用 OFFER 摘要和 reservationId，并携带签发时刻；
- R 以认证时间证据和偏差界判定 COMMIT 是否及时，不使用本地“刚好先超时”的到达顺序裁决；
- `RTimeoutAbort` 只能在严格越过有效期后执行；
- `NoAbortAfterPersistedCommit` 从诊断性质升级为正向配置必须通过的不变量。

## 8. 尚未证明的核心命题

本日通过的是安全性，不是完整的确定性协商定理。以下仍需继续：

- 在连续丢包不超过 B、单向时延不超过 Δ、处理时间不超过 Π、时钟偏差不超过 ε 时，每条关键消息在 H 内完成；
- 所有已准入执行在 D 前进入双方一致的成功或失败终局；
- 物理发送次数、逻辑消息数和轮次数不超过声明预算；
- 资源容量动态下降不超过 γ 时，OFFER 仍资源可行；
- 超出假设时在 D 前进入明确的 `RECOVERY_REQUIRED`，而不是伪造成功/失败保证。

## 9. 可复现环境

- TLC：2.17（TLA+ tools 1.7.2）
- Java：1.8.0_381
- 模型检查：单 worker、广度优先
- 固定工具：`tools/tla/tla2tools-1.7.2.jar`
- SHA-1：`7F21FAA2CDAE3189E7D5FADB4488F0DFCC658407`

运行方式与文件映射见 `outputs/formal/README.md`。

## 10. 第6天验收与下一步

- 已把协议的双边状态、账本和在途消息转成 TLA+；
- 已形成两个可快速回归的正向配置；
- 已穷举检查资源、终局、不可逆、幂等和认证隔离性质；
- 已用负向对照验证 `NoOverselling` 的检错能力；
- 已发现并复现 COMMIT—超时竞态；
- 下一步不是扩展动态发现，而是做 **第7天：加入逻辑时钟、租约守卫、有界连续丢包和重传预算，使 `NoAbortAfterPersistedCommit` 转为通过，并检查 D 前共同终局。**
