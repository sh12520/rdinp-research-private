# 6G-RDINP V0.2：TLA+ 最小安全模型

## 1. 用途

本目录把 6G-RDINP V0.2 的双边意图协商抽象为一个有限状态系统，用 TLC 穷举检查并发资源竞争、消息丢失、重复、乱序和未认证消息注入下的安全性质。

该模型是“协议核心的可执行数学草图”，不是最终证明。它当前回答：

- 两个协商竞争同一资源时是否可能超售；
- OFFER 是否必有资源预留；
- COMMIT 是否最多生效一次且不可回滚；
- 成功决定与失败决定是否互斥；
- 重复消息是否重复执行资源副作用；
- 未认证消息是否能推动状态；
- 无时间守卫时，COMMIT 与资源方超时是否存在竞态。

## 2. 文件

| 文件 | 作用 | 预期结果 |
|---|---|---|
| `RDINP.tla` | 状态、动作和不变量 | SANY 解析通过 |
| `RDINP_concurrency.cfg` | 2 个协商竞争 1 个资源 | 全部安全不变量通过 |
| `RDINP_faults.cfg` | 1 个协商、2 份消息副本、任意丢弃、一次未认证注入 | 全部安全不变量通过 |
| `RDINP_commit_timeout_race.cfg` | 检查 COMMIT 持久化与 R 超时竞态 | 预期发现反例 |
| `RDINP_negative_control.cfg` | 故意启用不安全资源覆盖 | 预期由 `NoOverselling` 抓到反例 |
| `RDINP.cfg` | 大组合实验配置 | 可运行，但状态空间较大，不作为日常回归 |
| `运行TLC.ps1` | 统一运行入口 | 返回 TLC 的退出码 |

## 3. 协议到模型的映射

### 3.1 局部状态与账本

| 协议概念 | TLA+ 变量 | 说明 |
|---|---|---|
| 发起方局部状态 | `iState[n]` | 从创建、等待、报价、提交到终局 |
| 资源方局部状态 | `rState[n]` | 从空闲、评估、预留到终局 |
| 资源账本状态 | `ledgerState[n]` | `NONE/TENTATIVE/COMMITTED/RELEASED` |
| 协商绑定的资源 | `reservation[n]` | 一个抽象资源单元或 `NoResource` |
| 资源当前占用者 | `heldBy[u]` | 一个 negotiation 或 `NoOwner` |
| I 的不可逆提交记录 | `commitPersisted[n]` | COMMIT 在 I 侧先持久化后发送 |
| R 的权威成功/失败裁决 | `successDecided[n]`、`abortDecided[n]` | 必须互斥 |
| 提交证书 | `certificate[n]` | R 原子提交时生成 |
| I 已知提交证书 | `certificateKnown[n]` | I 验证 ACK 后置真 |
| 提交副作用次数 | `commitCount[n]` | 必须为 0 或 1 |
| 单调提交历史 | `everCommitted[n]` | 用于检查提交不可逆 |
| 无线网络 | `network` | 无序消息集合，接收顺序非确定 |
| 逻辑消息发送记录 | `sentLogical` | 防止同一种业务决定被重新创建 |
| 逻辑消息处理记录 | `processedLogical` | 幂等键抽象 |

### 3.2 消息与动作

| 消息 | 首次处理动作 | 重复/恢复动作 |
|---|---|---|
| `PROPOSE` | `IStart`、`RReceivePropose` | `RReplayOffer` |
| `OFFER` | `RMakeOffer`、`IReceiveOffer` | 副本被幂等忽略或丢弃 |
| `COMMIT` | `ICommit`、`RReceiveCommit` | `RReplayAck` |
| `COMMIT_ACK` | `IReceiveAck` | 副本被幂等忽略或丢弃 |
| `ABORT_REQUEST` | `IAbort`、`RReceiveAbortRequest` | `RReplayAbortDecision` |
| `ABORT_DECISION` | `RTimeoutAbort`/请求处理、`IReceiveAbortDecision` | 副本被幂等忽略或丢弃 |

`Discard` 表示任一在途物理副本丢失；集合中任意消息都可先被处理，因此自然覆盖乱序。`Copies` 表示同一逻辑消息的多个物理副本。`InjectOneUnauthenticated` 最多注入一条认证失败消息，所有业务接收动作都要求 `authenticated=TRUE`。

## 4. 已检查不变量

| 不变量 | 含义 |
|---|---|
| `TypeOK` | 全部变量始终落在定义域内 |
| `NoOverselling` | 两个活动协商不能持有同一资源 |
| `OwnershipConsistent` | negotiation 的预留与资源占用者双向一致 |
| `OfferBackedByReservation` | R 发出 OFFER 后必有 TENTATIVE 预留 |
| `CommitBackedByCertificate` | R 确认意味着账本提交、唯一证书和一次副作用 |
| `FailureHasNoCommittedResource` | 失败裁决不得保留已提交资源 |
| `UniqueTerminalDecision` | 权威成功和权威失败不能同时成立 |
| `CommitIsIrreversible` | 一旦提交，账本和 R 终局不再倒退 |
| `InitiatorNeverAcceptsFailureAfterCommit` | I 持久化 COMMIT 后不能进入失败终局 |
| `LocalTerminalConsistency` | I 的终局必须由 R 的相同终局支持 |
| `CertificateKnowledgeIsSound` | I 已知证书意味着 R 确已成功裁决 |

诊断性质 `NoAbortAfterPersistedCommit` 目前不成立：无时钟/租约守卫时，I 发出 COMMIT 后，R 仍可能先执行本地超时。它是下一版时间模型要修复并转为回归不变量的性质。

## 5. 运行方法

需要 Java 8 或更高版本。仓库中固定使用 `tools/tla/tla2tools-1.7.2.jar`，SHA-1：

```text
7F21FAA2CDAE3189E7D5FADB4488F0DFCC658407
```

在仓库根目录运行：

```powershell
& '.\outputs\formal\运行TLC.ps1' -Config 'RDINP_concurrency.cfg'
& '.\outputs\formal\运行TLC.ps1' -Config 'RDINP_faults.cfg'
```

两个命令都应出现 `Model checking completed. No error has been found.`。

运行两个预期失败的诊断：

```powershell
& '.\outputs\formal\运行TLC.ps1' -Config 'RDINP_commit_timeout_race.cfg'
& '.\outputs\formal\运行TLC.ps1' -Config 'RDINP_negative_control.cfg'
```

前者应违反 `NoAbortAfterPersistedCommit`；后者应违反 `NoOverselling`。预期失败配置返回非零退出码，不代表脚本故障。

## 6. 抽象边界

当前已建模：

- 两个角色和多个 negotiation；
- 一个或多个离散资源单元；
- 双边局部状态、R 权威账本和提交证书；
- 任意接收顺序、有限副本丢失、幂等重放；
- 一次未认证消息注入；
- 原子预留、提交和释放。

当前未建模：

- 逻辑时间、截止时间、时钟偏差、租约窗口；
- `B_IR/B_RI` 连续丢包界与周期重传计数；
- `COUNTER`、多轮提议和 `STATUS_QUERY/REPLY`；
- 动态资源容量下降 `gamma`；
- 真实 JSON Schema、摘要、签名算法和密钥生命周期；
- 公平性、活性以及“截止时间前共同终局”的证明。

因此，本模型只能支持有限实例的安全结论，不能单独证明 6G-RDINP 已实现确定性有界终止。

## 7. V0.3 定时模型

第7天新增 `RDINP_Timed.tla`，把第4天的有界送达和租约公式转成离散时间模型。它与 V0.2 无时钟模型分开，避免把两种抽象混为一谈。

| 文件 | 场景 | 预期结果 |
|---|---|---|
| `RDINP_Timed.tla` | 单协商定时模型 | 语法和语义通过 |
| `RDINP_timed.cfg` | 对称方向 Profile | 安全、预算、截止时间和活性全部通过 |
| `RDINP_timed_asymmetric.cfg` | 上下行不对称 Profile | 全部通过 |
| `RDINP_timed_short_lease.cfg` | 租约缩短且故意绕过 I 侧发送守卫 | 预期违反 `NoAbortAfterPersistedCommit` |
| `运行TimedTLC.ps1` | 单配置运行入口 | 返回 TLC 退出码 |
| `回归Timed模型.ps1` | 两个正向配置加一个负向对照 | 三项结果符合预期时返回 0 |

运行完整定时回归：

```powershell
& '.\outputs\formal\回归Timed模型.ps1'
```

定时模型将一次有界重传的结果抽象为：I→R 的到达/处理延迟非确定地取 `1..HIR`，R→I 取 `1..HRI`；对应物理尝试数分别取 `1..BIR+1` 和 `1..BRI+1`。它覆盖界内的早到和最坏到达，但不逐个表示每次无线发送。
