# RDINP V0.4 资源感知确定性意图协商核心规范

状态：研究候选规范（2026-09-20）。本文中的 MUST、MUST NOT、SHOULD、MAY 按 RFC 2119/RFC 8174 理解。

## 1. 范围

本规范定义两个智能体在有界连续丢包、有限时延、有限本地调度抖动和一次资源 epoch 变化条件下的意图协商核心。目标不是保证总能接受，而是保证在已声明前提内，于有限轮次和截止时间内得到以下之一：

1. `RESOURCE_COMMITTED`：双方通过绑定的提交回执确认同一资源决定；
2. `RESOURCE_REJECTED`：发起方收到并确认权威资源拒绝；
3. `ASSUMPTION_BOUND_EXCEEDED`：无法确认决定，协议在截止时间内安全终止且不得虚构拒绝或接受；
4. `RECOVERY_REQUIRED`：提交效果可能已发生但未确认，必须查询持久决定，禁止本地回滚推断。

动态智能体发现、任意拜占庭故障和无界网络分区不在本阶段范围内。

## 2. 角色和对象

- **Initiator**：提出资源意图、执行绝对重试计划、验证决定并提交。
- **Responder**：基于当前资源 epoch 原子拒绝或创建暂态预约，持久化幂等回执，并应用绑定提交。
- **Composition Profile**：协商开始前固定的时序、丢包、消息大小、时钟和安全合同。
- **Intent decision**：`RESOURCE_OFFER` 或 `RESOURCE_REJECTED`，必须带稳定 `decisionDigest`。
- **Reservation**：Responder 上的暂态资源效果，受 lease、epoch 和 fencing token 约束。
- **Terminal record**：本地可持久化的最终观察结论；它不得把未知远端效果改写为拒绝。

## 3. Profile 与时间公式

令：

- `B` = `lossBurstBound`，单方向最大连续丢包数；
- `R` = `retryIntervalMs`；
- `C` = `cleanExchangeBudgetMs`，一次无额外注入丢包的请求—响应交换上界，已包含网络、处理和签名预算；
- `G` = `guardDispatchJitterBoundMs`；
- `A` = `maxAttempts`。

Profile 还 MUST 固定 `signatureFormat`。冻结的1400字节受限UDP Profile 使用
`COSE-SIGN1-DETACHED`；HTTP/JSON互操作 Profile 可使用
`JWS-COMPACT-DETACHED`，但不得在未通过大小门禁时沿用UDP确定性声明。

Profile MUST 满足：

```text
A = B + 1
firstResponseGuardMs       = B × R + C
resourceLeaseMs            = firstResponseGuardMs + 2 × C
resourceReleaseDeadlineMs  = resourceLeaseMs + G
terminalDeadlineMs         = firstResponseGuardMs + 3 × C + G
```

三个后续 `C` 分别预算给：INTENT 决定重放、COMMIT、COMMIT 回执重放。若省略任一交换，不能声称与本规范等价。

发送计划 MUST 使用相对本地单调时钟的绝对时刻 `t0 + kR`，不得把每次调度延迟累积到下一次。若发送抖动超过 `sendJitterBoundMs`，实现 MUST 进入 `RECOVERY_REQUIRED` 或本地失败路径，不能把它归因于网络丢包。

`SHARED_MONOTONIC_DOMAIN` 已由 Day60 内核实验覆盖，其offset、drift、certificate-age
和timestamp-error字段 MUST 全为0。`BOUNDED_OFFSET`实现 MUST 提供新鲜的
`BOUNDED_OFFSET_INTERVAL`证书，并把证书的偏差区间、相对漂移和时间戳误差纳入所有
跨主机窗口；计算规范见`clock-sync/`。Day60不能单独证明该绑定。

## 4. 消息和方向

| 消息 | 方向 | 幂等键 | 规范性作用 |
|---|---|---|---|
| `INTENT_REQUEST` | Initiator → Responder | `(negotiationId, requestId)` | 请求资源决定；前 `B+1` 次传输的规范字段必须一致 |
| `INTENT_DECISION` | Responder → Initiator | 对应 INTENT 幂等键 | 原子拒绝或创建一次暂态预约；重复请求返回字节等价决定 |
| `COMMIT_REQUEST` | Initiator → Responder | `(negotiationId, requestId)` | 绑定 reservation、epoch、fencing token 和 decision digest |
| `COMMIT_RECEIPT` | Responder → Initiator | 对应 COMMIT 幂等键 | 证明提交已持久应用；重放不得产生第二次资源效果 |

所有消息 MUST：

- 使用 `protocol=6G-RDINP`、`version=0.4-draft`；
- 绑定相同 `negotiationId`、`intentId` 和 Profile 三元组；
- 在验证业务语义前完成 Schema、大小、签名、nonce 和 Profile digest 检查；
- 使用 RFC 8785 JCS 后的确定性字节串计算 digest/签名；
- 小于等于 `maxDatagramBytes`，否则先选择另一种已注册传输绑定，禁止 IP 分片后仍声称本 Profile 的数据报保证。

## 5. Initiator 状态机

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> INTENT_SENDING: pin Profile; start t0
    INTENT_SENDING --> DECISION_CONFIRMED: valid decision by firstResponseGuard
    INTENT_SENDING --> ASSUMPTION_BOUND_EXCEEDED: no confirmed decision after B+1 attempts
    INTENT_SENDING --> RECOVERY_REQUIRED: local/security failure
    DECISION_CONFIRMED --> RESOURCE_REJECTED: identical replay confirms rejection
    DECISION_CONFIRMED --> COMMITTING: identical replay confirms offer
    COMMITTING --> RESOURCE_COMMITTED: bound receipt + identical replay
    COMMITTING --> RECOVERY_REQUIRED: commit may have crossed boundary but receipt unconfirmed
```

关键守卫：

1. 首个决定不足以终结；Initiator MUST 重放 INTENT 并要求相同决定。
2. `RESOURCE_REJECTED` 只能来自验证通过且重放一致的拒绝决定。沉默、超时和解析失败 MUST NOT 映射为拒绝。
3. `RESOURCE_COMMITTED` 只能来自 `COMMIT_RECEIPT`，且 reservation、accepted epoch、fencing token 与 `decisionDigest` 全部匹配。
4. COMMIT 发送后若回执无法确认，Initiator MUST 输出 `RECOVERY_REQUIRED/UNCONFIRMED_COMMIT_EFFECT`，不得本地宣告拒绝或重新分配冲突资源。

## 6. Responder 资源状态机

```mermaid
stateDiagram-v2
    [*] --> AVAILABLE
    AVAILABLE --> REJECTED: epoch/capacity makes request infeasible
    AVAILABLE --> REVOKE_PENDING: reserve once; persist INTENT receipt
    REVOKE_PENDING --> CONFIRMED: valid bound COMMIT before lease
    REVOKE_PENDING --> EXPIRED: lease reached without valid COMMIT
    REJECTED --> REJECTED: identical INTENT replay
    CONFIRMED --> CONFIRMED: identical COMMIT replay
    EXPIRED --> EXPIRED: late/replayed INTENT or COMMIT fails closed
```

Responder MUST 在一个可串行化持久事务中完成：资源检查、状态转换、审计记录和幂等回执写入。相同幂等键但规范字段不同 MUST 返回 `IDEMPOTENCY_CONFLICT`。缓存回执重放 MUST NOT 增加 `intentEffects`、`commitEffects` 或 `releaseEffects`。

资源 epoch 更新可以限制新准入，但不得撤销已被有效 fencing token 保护且仍在 lease 内的预约。过期动作必须至多生效一次，并在 `resourceReleaseDeadlineMs` 前把 tentative 资源归零。

## 7. 终态语义

| 终态 | 是否是资源决定 | remoteEffectKnown | 允许的资源处置 |
|---|---:|---:|---|
| `RESOURCE_COMMITTED` | 是 | true | `CONFIRMED` |
| `RESOURCE_REJECTED` | 是 | true | `REJECTED` |
| `ASSUMPTION_BOUND_EXCEEDED` | 否；是协议安全终止 | 可为 false | `AVAILABLE`、`EXPIRED` 或 `UNKNOWN` |
| `RECOVERY_REQUIRED` | 否 | false | `UNKNOWN` |

`ASSUMPTION_BOUND_EXCEEDED` 表示观测前提被突破，不说明原因必然是丢包；延迟、处理、时钟或本地调度也可能造成相同观测。实现 MAY 在服务器清理证据可用后把 `resourceDisposition` 从 `UNKNOWN` 补充为 `AVAILABLE` 或 `EXPIRED`，但不得更改原始终态。

## 8. 安全与活性不变量

### 8.1 无条件安全规则

- **S1 No false commit**：没有验证通过的绑定回执，不得输出 `RESOURCE_COMMITTED`。
- **S2 Unknown is not rejection**：沉默和不确定效果不得输出 `RESOURCE_REJECTED`。
- **S3 At-most-once effects**：每个 intent/commit/release 的持久资源效果至多一次。
- **S4 Digest agreement**：提交双方必须引用同一 `decisionDigest`。
- **S5 Epoch fencing**：过期或错误 epoch/fencing token 的 COMMIT 不得改变资源。
- **S6 No orphan tentative resource**：暂态预约必须提交或在释放截止前归零。
- **S7 Capacity preservation**：`committed + tentative` 不得超过 Profile 允许的受保护容量。

### 8.2 条件活性保证

若签名/Schema/Profile 有效、双方进程在窗口内运行、消息处理和调度满足 Profile、相关方向的连续丢包不超过 `B`，则 Initiator MUST 在 `terminalDeadlineMs` 内到达 `RESOURCE_COMMITTED` 或 `RESOURCE_REJECTED`。

若在首个决定路径观察不到可确认响应，则 Initiator MUST 在同一 terminal deadline 内到达 `ASSUMPTION_BOUND_EXCEEDED`。该保证不承诺远端效果已知；远端暂态资源的清理由 S6 单独保证。

## 9. 错误分类

| 错误 | 协议处理 |
|---|---|
| `SCHEMA_VALIDATION_FAILED` / `SECURITY_VALIDATION_FAILED` | 不执行资源副作用；记录并拒绝输入 |
| `PROFILE_MISMATCH` | 不开始或停止当前协商；不得隐式降级 Profile |
| `IDEMPOTENCY_CONFLICT` | 冻结该幂等键，进入人工/恢复处理 |
| `RESOURCE_EPOCH_CHANGED_INFEASIBLE` | 可形成经确认的 `RESOURCE_REJECTED` |
| `RESERVATION_EXPIRED` / `COMMIT_BINDING_MISMATCH` | 不提交；若 COMMIT 是否已生效不确定则进入恢复 |
| `LOCAL_SCHEDULER_OVERRUN` | 不归因于网络；本地运行不具备本 Profile 的确定性资格 |
| `ASSUMPTION_BOUND_EXCEEDED` | 安全终止，不是拒绝决定 |

## 10. HTTP、UDP 与 A2A 兼容

### 10.1 绑定等价性

HTTP 绑定见 `rdinp-composition.openapi.yaml`，默认使用 detached JWS ES256。
受限UDP绑定使用 detached COSE_Sign1 ES256，其base64url值放入相同的`signature.value`
字段，每个数据报承载一个完整的JCS JSON消息。同一request的重传必须保持规范字段、
`requestId`和签名输入不变。不同绑定 MUST 保持相同的状态、幂等键、错误和终态语义。
若任一签名后的完整消息超过`maxDatagramBytes`，实现 MUST 在产生资源副作用前以
`MESSAGE_SIZE_LIMIT_EXCEEDED`失败，不能依赖IP分片继续声称本Profile保证。

### 10.2 A2A v1.0 映射

- 机器可校验的扩展封装见 `a2a-composition-extension.schema.json`；它是 A2A 结构化 data Part 的内容约束，不重定义 A2A `Message` 或 `Task`。
- Agent Card 声明扩展 URI `urn:6g-rdinp:composition:0.4-draft`；不支持者不得声称确定性 RDINP 能力。
- RDINP 消息放入 A2A `Message` 的结构化 data Part；`negotiationId` 与服务器生成的 `taskId` 建立持久映射，但二者不是同一个命名空间。
- A2A `SUBMITTED/WORKING` 仅表示任务生命周期，不能替代 RDINP 的预约/提交状态机。
- `RESOURCE_COMMITTED` 可映射为 A2A `COMPLETED`，终态记录作为 Artifact。
- `RESOURCE_REJECTED` 可映射为 A2A `REJECTED`。
- `ASSUMPTION_BOUND_EXCEEDED` 映射为 A2A `FAILED` 并携带 RDINP 原因码，MUST NOT 映射为 `REJECTED`。
- `RECOVERY_REQUIRED` 在恢复完成前保持非成功状态；不得产生表示资源成功的 Artifact。

## 11. 证据边界

Day60 内核实验在一个 Ubuntu 主机、三个 namespace、双向 5 ms netem、`B={0,1,2}`、72 个预注册 trial 上验证了本规范的核心消息序列和资源效果：72/72 valid、648/648 PCAP、108/108 注入丢包、零内核抓包丢失，最小 deadline slack 224.114 ms。该证据支持冻结场景内的机制一致性，不构成对真实 6G 空口、跨主机时钟、任意丢包或拜占庭行为的普遍证明。

后续composition安全门禁生成了14个真实ES256公开验证向量并全部通过。冻结样例中，
COSE签名后的完整JCS对象最大为1330字节；JWS的`INTENT_DECISION`和
`COMMIT_RECEIPT`分别为1494和1475字节，不能进入1400字节UDP Profile。
这些是精确线长证据，不是密码处理WCET或无线链路头部测量。

## 12. 规范文件

- `rdinp-composition-profile.schema.json`
- `rdinp-composition-message.schema.json`
- `rdinp-terminal-record.schema.json`
- `rdinp-composition-error.schema.json`
- `rdinp-composition.openapi.yaml`
- `examples/`
- `conformance/`
