# 6G 资源感知确定性意图协商协议（6G-RDINP）

**版本：** 0.2.0 研究草案  
**英文名称：** 6G Resource-aware Deterministic Intent Negotiation Protocol  
**协议标识：** `6G-RDINP`  
**媒体类型：** `application/vnd.6g-rdinp+json;version=0.2`  
**Schema：** [6g-rdinp-v0.2.schema.json](./6g-rdinp-v0.2.schema.json)  
**HTTP 接口：** [openapi.yaml](./openapi.yaml)

## 摘要

6G-RDINP 定义一种面向不可靠无线网络的双边智能体意图协商协议。协议在显式的有界单向时延、有界连续丢包、有界处理时间和有界时钟偏差假设下，通过不可变提议、动态资源快照、暂态资源预留、有界轮次与重传、不可逆提交点、对象级签名和可恢复状态查询，实现以下条件性确定性保证：

1. 在全局截止时间前确认同一个资源可行方案，或者共同终止；
2. 任一协商至多提交一个提议；
3. 成功结果具有双边可验证的提交证书；
4. 失败结果具有由资源权威方签发的唯一终止决定；
5. 已确认分配在租约有效期内满足硬资源约束且不超售。

本版只规定一个意图发起方与一个资源提供方之间的协商。动态智能体发现、多资源权威方原子提交、拜占庭参与者和无界网络分区不在本版范围内。

## 1. 规范状态与关键词

本文档是研究型协议草案，可用于原型实现、形式化验证和实验评估，不代表已注册的行业标准。

关键词“必须”“不得”“应”“不应”“可以”分别表示强制要求、禁止要求、推荐要求、推荐禁止和可选能力。只有满足第 15 节全部强制要求的实现才能声明符合 `6G-RDINP/0.2`。

## 2. 设计来源与兼容定位

本规范基于以下本地固定版本抽取可复用机制：

| 协议 | 复用内容 | 本规范补充内容 |
|---|---|---|
| A2A v1.0 | Agent Card/Extension、Message/Part、Task 容器、Artifact、查询/流式绑定、安全方案声明 | 协商专用状态机、资源快照与预留、deadline、轮次与重传预算、运行时对象签名、提交证书 |
| ACP OpenAPI 0.2.0 | REST/OpenAPI 风格、MessagePart MIME 内容、Run/Session、事件枚举 | 资源语义、顺序/幂等/抗重放、确定性时间模型、显式安全方案和冲突错误 |
| ADP v2 | Consumer—Provider 角色、Discover→Negotiate→Transact 阶段划分 | 可执行的协商消息、报价版本、预留租约、提交/终止证据和故障恢复 |

6G-RDINP 是协商 Profile，不替代完整智能体通信协议。它可以：

- 作为 A2A Extension 的结构化消息负载；
- 作为 ACP `MessagePart` 的专用 MIME 内容；
- 作为 ADP `negotiate` 阶段的规范化交互与 `transact` 阶段的提交条件；
- 独立运行在本文规定的 HTTP+JSON 接口上。

外层 A2A Task、ACP Run 或 ADP Transaction 的“完成/接受”状态不得替代 6G-RDINP 的 `CommitCertificate`。

## 3. 目标与非目标

### 3.1 目标

- 感知无线、网络、算力、存储、能量与感知资源的动态可用性；
- 在声明的网络边界和消息预算内给出可计算的最坏协商时延；
- 对重复、乱序和有限连续丢包提供幂等恢复；
- 在 COMMIT 前安全拒绝不可满足的意图；
- 对成功与失败结果分别生成可验证证据；
- 与 A2A、ACP、ADP 的消息/任务外壳兼容。

### 3.2 非目标

- 不提供智能体动态发现或全网目录；
- 不规定自然语言意图到结构化约束的解析算法；
- 不保证软偏好达到全局最优；
- 不处理无界宕机、无界分区或拜占庭资源方；
- 不处理多个独立资源所有者之间的原子提交；
- 不规定业务执行阶段的完整控制协议。

## 4. 参与者与信任模型

每个协商恰好包含两个参与者：

- **发起方 I（Initiator）**：构造结构化意图、提交不可变提议、选择是否接受资源报价并签发 `COMMIT`；
- **资源方 R（Responder）**：拥有资源账本的唯一写权限，计算资源可行性，创建暂态预留，提交/释放资源并签发终局决定。

每个 `negotiationId` 必须绑定唯一的 `(I, R, intentId)`。参与者在协商期间不得更换。R 是资源处置和终局结果的权威方：

- 成功结果由包含 I 与 R 两个签名的 `CommitCertificate` 表示；
- 失败结果由 R 签名的 `TERMINATE` 表示；
- I 的 `ABORT_REQUEST` 只是一项请求，不是终局决定；
- 已进入 `COMMITTING` 的 I 不得再发送 `ABORT_REQUEST`。

本版假设 I 与 R 遵循协议但网络可能丢弃、重复、延迟、乱序或篡改消息。密码机制负责检测伪造与篡改，但不防止持有合法密钥的拜占庭参与者主动签发冲突消息；该问题属于后续扩展。

## 5. 数据模型

### 5.1 标识符

`negotiationId`、`intentId`、`proposalId`、`messageId`、`reservationId`、`decisionId` 和 `certificateId` 必须使用 UUID。标识符一经使用不得绑定到其他语义对象。

### 5.2 意图

`Intent` 至少包括：

- `objective`：机器可读约束之外的人类可理解目标；
- `executionWindow`：业务执行的起止时间；
- `hardConstraints`：必须满足的资源约束；
- `preferences`：可选的软优化目标；
- `applicationContext`：不影响协议正确性的应用扩展数据。

确定性保证只覆盖 `hardConstraints`。实现可以用软偏好排序多个可行方案，但不得为了提高效用违反任一硬约束。

### 5.3 提议

`Proposal` 是不可变对象，包含 `proposalId`、严格递增的 `intentVersion`、完整 `Intent` 和 `validUntil`。

- I 的初始 `PROPOSE` 使用 `roundNumber=1`；
- R 的 `COUNTER` 对同一轮给出建议方案；
- I 接受或修改建议时，必须发送新 `PROPOSE`，将轮次加一；
- 新提议必须使用新 `proposalId`，不得原地覆盖旧提议；
- 相同 `proposalId` 对应不同摘要时必须报 `VERSION_CONFLICT`。

### 5.4 动态资源快照

`ResourceSnapshot` 由 R 生成，至少包含：

- `resourceVersion`；
- `observedAt`、`validUntil` 和 `guaranteedUntil`；
- 每种资源的总容量、已提交量、暂态预留量和保证可用量；
- 若采用变化率模型，包含最大下降速率和安全余量。

静态 Agent Card、Agent Manifest、平均负载或能力描述不得被当作实时资源可行性证据。

### 5.5 预留与租约

`Reservation` 具有以下状态：

```text
TENTATIVE → COMMITTED
TENTATIVE → RELEASED
TENTATIVE → EXPIRED
```

R 必须通过可串行化事务或等价原子机制执行“检查容量—创建预留”。预留必须包含单调或唯一 `fencingToken`，用于拒绝旧资源版本或旧租约上的延迟 COMMIT。

`validUntil` 表示暂态预留最晚保持时间；`leaseValidUntil` 表示提交成功后资源保证的最晚时间。成功租约必须覆盖意图执行窗口。

### 5.6 Schema 之外的语义约束

JSON Schema 只验证结构。实现还必须验证以下跨字段关系：

1. `createdAt ≤ expiresAt ≤ deadline`；
2. 消息中的 sender/recipient 及 role 必须与协商绑定参与者和消息方向一致；
3. 初始 PROPOSE 的 previousMessageDigest 必须为 null，后续状态改变消息必须引用有效因果前序；
4. `payloadDigest` 必须与实际 payload 一致，对象签名必须覆盖完整逻辑信封；
5. 相同发送方的新逻辑消息必须严格增加 senderSequence；物理重传不得改变请求体；
6. 新 PROPOSE 的 roundNumber 和 intentVersion 必须递增，并使用新 proposalId；
7. OFFER 的 acceptedProposalId、intentDigest、reservation.proposalId 和持久化提议必须一致；
8. `commitBy ≤ deadline−2H`，且 `reservation.validUntil ≥ commitBy+H`；
9. COMMIT 的 offerDigest、proposalId、reservationId、fencingToken 和 intentDigest 必须与 OFFER 完全一致；
10. COMMIT_ACK 中 Reservation 必须为 COMMITTED，证书必须恰好含 I/R 两个有效参与者签名；
11. TerminalDecision.decidedBy 必须是 R，且 resourceDisposition 与资源账本一致；
12. 同一资源约束和快照中的单位必须可转换，数值关系必须符合 operator 语义。

## 6. 网络、时钟、节点和资源假设

确定性保证是以下假设成立时的条件保证。

| 编号 | 假设 | 规范含义 |
|---|---|---|
| A1 | 有界单向时延 | 任一未丢失发送在 `Δ` 内到达 |
| A2 | 有界连续丢包 | 同一逻辑消息每个方向最多连续丢失 `B` 次 |
| A3 | 有界本地处理 | 验签、持久化、资源检查和生成下一动作总计不超过 `Π` |
| A4 | 有界时钟偏差 | 参与者与参考时钟偏差不超过 `ε` |
| A5 | 有界重传间隔 | 同一逻辑消息按间隔 `ρ` 重传，最多重传 B 次 |
| A6 | 稳定期 | 从准入到 deadline，A1—A5 持续成立 |
| A7 | 有界节点恢复 | 状态先持久化后响应；若发生恢复，其上界计入 Π |
| A8 | 密码假设 | 身份—公钥绑定可信，签名不可伪造，哈希抗碰撞，nonce 不重复 |
| A9 | 单一资源权威 | R 是涉及资源的唯一可串行化分配入口 |
| A10 | 有界资源变化 | 执行窗口存在已知容量下界 `C⁻_r(t)` |
| A11 | 预留隔离 | 暂态/已提交分配不会被其他协商重复使用 |
| A12 | 租约覆盖 | leaseValidUntil 不早于执行窗口结束 |

若任一假设在运行时被证实不成立，实现必须停止承诺本次确定性保证，记录 `NETWORK_ASSUMPTION_VIOLATED`，且不得通过回滚已提交资源来伪造一致终止。

## 7. 时间与消息预算

定义一条关键逻辑消息的最坏送达并处理上界：

```text
H = Bρ + Δ + Π + 2ε
```

同一逻辑消息的最多物理发送次数为 `B+1`。重传必须保持请求体字节等价，只有绑定层 `X-RDINP-Attempt` 可以变化。

若 `Rmax` 是 I 最多提交的提议轮数，则成功路径的顺序逻辑消息上界为：

```text
Lsuccess = 2Rmax + 2
```

对应初始 PROPOSE、最多 `Rmax−1` 组 COUNTER/新 PROPOSE，以及 OFFER、COMMIT、COMMIT_ACK。失败路径包含 TERMINATE/TERMINATE_ACK，不超过同一保守上界。

准入必须满足：

```text
maxLogicalMessages ≥ 2Rmax + 2
maxPhysicalTransmissions ≥ maxLogicalMessages × (B + 1)
t0 + maxLogicalMessages × H ≤ deadline
```

若实现允许在核心流程外使用 STATUS_QUERY/STATUS_RESPONSE，必须为每组恢复查询额外预留两条逻辑消息、`2H` 时间和相应物理发送预算。

关键时间守卫：

```text
commitBy ≤ deadline − 2H
reservation.validUntil ≥ commitBy + H
latestResponderTerminateSend ≤ deadline − H
latestInitiatorAbortRequestSend ≤ deadline − 2H
```

任一守卫不满足时，参与者不得进入新的乐观阶段。

## 8. 消息信封与签名

所有协议消息共用 `BaseEnvelope`，必须包含：协议版本、消息类型、各类 ID、参与者、发送方序号、轮次、创建/过期/截止时间、幂等键、前序摘要、负载摘要和对象签名。

### 8.1 顺序与因果链

- `senderSequence` 对每个 `(negotiationId, sender)` 从 0 开始严格递增；
- 物理重传不得增加 senderSequence；
- `previousMessageDigest` 指向产生当前动作的最近已接受协议消息；初始 PROPOSE 为 null；
- 会改变业务状态的消息必须以当前主链头为前序；
- STATUS 消息可以引用已知历史节点，但不得改变已持久化终局决定。

### 8.2 摘要与签名

`payloadDigest` 必须等于 payload 的 RFC 8785 JCS 规范化字节的 SHA-256 摘要。对象签名覆盖移除 `signature` 字段后的完整逻辑消息，再进行 JCS 规范化。

必选安全 Profile 为 `JCS-JWS-AUTHENTICATED-V1`：

- 签名算法必须为 ES256 或 EdDSA；
- `kid` 必须解析到已认证参与者的有效公钥；
- 每个新逻辑消息必须使用未见过的 nonce；
- 接收方必须检查身份、角色、签名、nonce、序号、deadline、expiresAt 和摘要链；
- 重放缓存至少保持到 `deadline + 2ε`；
- 相同幂等键绑定不同 payloadDigest 时必须拒绝并审计。

## 9. 消息类型

| 类型 | 方向 | 语义 | 副作用 |
|---|---|---|---|
| PROPOSE | I→R | 提交一个由 I 签名的完整候选意图 | 创建/推进协商轮次 |
| COUNTER | R→I | 返回资源或约束修改建议 | 不创建预留 |
| OFFER | R→I | 接受指定提议并附带暂态预留 | 已原子创建 TENTATIVE Reservation |
| COMMIT | I→R | 在 commitBy 前不可逆地接受 OFFER | I 进入 COMMITTING |
| COMMIT_ACK | R→I | 返回已提交资源和双签名证书 | Reservation 已变为 COMMITTED |
| ABORT_REQUEST | I→R | 请求在 COMMIT 前终止 | 本身不是终局决定 |
| TERMINATE | R→I | 权威失败决定 | R 已释放/到期处理资源 |
| TERMINATE_ACK | I→R | 确认保存同一失败决定 | 不改变决定 |
| STATUS_QUERY | 任一方→对方 | 请求持久化状态 | 无业务副作用 |
| STATUS_RESPONSE | 任一方→对方 | 返回快照、终止决定或证书 | 只重放已持久化事实 |

方向错误、角色错误或在非法状态收到消息时必须返回 `INVALID_MESSAGE`、`AUTHORIZATION_FAILED` 或 `COMMIT_CONFLICT`，不得静默执行副作用。

## 10. 状态机

### 10.1 抽象协商状态机

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> PROPOSED: 接受初始PROPOSE
    PROPOSED --> NEGOTIATING: COUNTER
    NEGOTIATING --> NEGOTIATING: 新PROPOSE/COUNTER
    PROPOSED --> RESERVED: 原子预留并发送OFFER
    NEGOTIATING --> RESERVED: 原子预留并发送OFFER
    RESERVED --> COMMITTING: I持久化并发送COMMIT
    COMMITTING --> CONFIRMED: R原子提交并发送COMMIT_ACK

    CREATED --> TERMINATING: 准入失败
    PROPOSED --> TERMINATING: 不可行/请求中止/时间不足
    NEGOTIATING --> TERMINATING: 轮次或预算耗尽
    RESERVED --> TERMINATING: COMMIT前预留失效/请求中止
    TERMINATING --> REJECTED: TERMINATE(REJECTED)
    TERMINATING --> ABORTED: TERMINATE(ABORTED)
    TERMINATING --> EXPIRED: TERMINATE(EXPIRED)

    CONFIRMED --> [*]
    REJECTED --> [*]
    ABORTED --> [*]
    EXPIRED --> [*]
```

### 10.2 发起方状态规则

1. I 在发送任何状态改变消息前必须持久化消息和下一状态；
2. I 收到 COUNTER 后，只能拒绝、请求终止或用新 PROPOSE 进入下一轮；
3. I 收到 OFFER 后必须验证资源版本、预留、fencingToken、租约覆盖和时间守卫；
4. I 发送 COMMIT 后进入不可逆 `COMMITTING`，只能重传 COMMIT 或查询状态；
5. I 仅在验证 COMMIT_ACK 的双签名证书后进入 CONFIRMED；
6. I 仅在验证 R 的 TERMINATE 后进入失败终态，并返回 TERMINATE_ACK。

### 10.3 资源方状态规则

1. R 接收 PROPOSE 后重新计算剩余时间和消息预算；
2. 可行但需要修改时返回 COUNTER，不得为 COUNTER 创建预留；
3. 生成 OFFER 前必须原子创建暂态预留并先持久化 OFFER；
4. 收到合法 COMMIT 时，必须在同一原子边界内验证 fencingToken、提交预留、写入唯一决定并记录可重放 COMMIT_ACK；
5. 重复 COMMIT 必须返回相同决定和同一语义证书；
6. COMMIT 前拒绝或响应 ABORT_REQUEST 时，必须先持久化终止决定并释放资源，再发送 TERMINATE；
7. 一个 negotiationId 至多存在一个权威终局 decisionDigest。

### 10.4 非法迁移

终态不可退出。向终态协商提交新 PROPOSE、COUNTER、OFFER、COMMIT 或 ABORT_REQUEST 必须返回 HTTP 410 和协议错误。向已确认协商提交冲突 COMMIT 必须返回 `COMMIT_CONFLICT`，保留原决定并触发审计。

## 11. 正常流程

### 11.1 一轮成功

```mermaid
sequenceDiagram
    participant I as Initiator I
    participant R as Responder R
    I->>I: 准入、签名、持久化PROPOSE
    I->>R: PROPOSE（最多B+1次）
    R->>R: 验证、资源下界检查、原子暂态预留
    R->>I: OFFER（最多B+1次）
    I->>I: 验证报价与commitBy，持久化COMMIT
    I->>R: COMMIT（最多B+1次）
    R->>R: 原子提交Reservation与唯一决定
    R->>I: COMMIT_ACK + CommitCertificate（最多B+1次）
    I->>I: 验证双签名证书，进入CONFIRMED
```

### 11.2 多轮反提议

COUNTER 只是 R 的建议。I 若接受建议，必须将建议转化为自己签名的新 PROPOSE，使用新 proposalId、递增 intentVersion 和 `roundNumber+1`。达到 maxRounds 后，R 必须签发 `TERMINATE(REJECTED, ROUND_LIMIT_EXCEEDED)`，不得继续议价。

### 11.3 主动终止

I 在 COMMIT 前发送 ABORT_REQUEST。R 若尚未接收合法 COMMIT，则原子释放暂态预留、持久化 `ABORTED` 决定并发送 TERMINATE；I 保存相同决定并返回 TERMINATE_ACK。若 R 已接收 COMMIT，则必须拒绝 ABORT_REQUEST 并重放 COMMIT_ACK。

## 12. 资源可行性判定

对资源 r 和执行窗口 `W=[ts,te]`，令：

- `a_r`：当前协商请求的分配；
- `Committed_r(t)`：其他已提交分配；
- `Tentative_r(t)`：其他暂态预留；
- `C⁻_r(t)`：资源在 W 上的保证容量下界。

R 只有在以下条件对所有硬约束和所有 `t∈W` 成立时才能生成 OFFER：

```text
Committed_r(t) + Tentative_r(t) + a_r ≤ C⁻_r(t)
leaseValidUntil ≥ te
```

若采用变化率模型：

```text
C⁻_r(t) = Cobs_r − γ_r(t−observedAt) − safetyMargin_r
```

`guaranteedAvailable` 必须基于容量下界计算，不能直接等于瞬时空闲量。所有 Quantity 的单位必须可比；JSON Schema 无法验证单位换算和跨字段不等式，实现必须执行语义校验。

资源状态陈旧、下界不足或原子预留冲突时，R 可以在轮次/时间预算内返回 COUNTER，否则必须 TERMINATE。R 不得在没有有效 Reservation 的情况下发送 OFFER。

## 13. 可靠性、幂等与恢复

### 13.1 重传

- 关键消息在未收到下一阶段消息前按 ρ 重传；
- 最多执行 B 次重传，即最多 B+1 次物理发送；
- 请求体、签名、messageId、senderSequence 和 idempotencyKey 必须保持字节等价；
- HTTP 绑定只允许 `X-RDINP-Attempt` 从 0 递增；
- 达到界限仍未观察到预期消息时，在 COMMIT 前进入终止路径；COMMIT 后只能继续恢复，不能回滚。

### 13.2 幂等处理顺序

接收方应按以下顺序处理：

1. 检查消息大小、语法与媒体类型；
2. 验证通道身份与授权；
3. 验证 deadline/expiresAt；
4. 验证对象签名和 payloadDigest；
5. 查询 `(sender, negotiationId, idempotencyKey)`；
6. 已存在且摘要相同：返回缓存结果；
7. 已存在但摘要不同：返回 VERSION_CONFLICT 并审计；
8. 检查序号、前序摘要和状态迁移；
9. 持久化副作用与响应；
10. 发送响应。

### 13.3 乱序

会改变状态的消息若前序不是当前主链头，不得执行。实现可以在有界缓冲区暂存乱序消息，也可以返回 `SEQUENCE_GAP`。缓冲等待时间必须计入 deadline，不能突破消息预算。

### 13.4 状态恢复

STATUS_RESPONSE 与 GET snapshot 只能返回已持久化事实，不能产生新业务决定。若返回 CONFIRMED，必须附 CommitCertificate；若返回失败终态，必须附 TerminalDecision。

事件流只用于降低观察延迟。事件丢失、重复或断开不得影响协议正确性。

### 13.5 假设违反

若 COMMITTING 状态下观察到超过已声明边界的网络故障，实现进入 `RECOVERY_REQUIRED`，保持已提交资源和唯一决定不变，并持续对账。此状态表示本次条件性有界终止保证已失效，不得将其伪装成 REJECTED 或 EXPIRED。

## 14. HTTP+JSON 接口

完整接口见 [openapi.yaml](./openapi.yaml)。核心接口如下：

| 方法与路径 | 用途 | 关键输入 | 成功输出 |
|---|---|---|---|
| GET `/.well-known/6g-rdinp-profile` | 静态能力和上限 | 无 | ProtocolProfile |
| POST `/negotiations` | 用初始 PROPOSE 创建协商 | ProposeMessage | MessageReceipt，201/200 |
| POST `/negotiations/{id}/messages` | 提交后续签名消息 | ProtocolMessage | MessageReceipt，200/202 |
| GET `/negotiations/{id}` | 获取持久化快照 | If-None-Match 可选 | NegotiationSnapshot |
| GET `/negotiations/{id}/events` | 可选 SSE 事件 | Last-Event-ID 可选 | NegotiationEvent 流 |

### 14.1 绑定规则

- `Content-Type` 应为 `application/vnd.6g-rdinp+json;version=0.2`；
- `Idempotency-Key` 必须等于签名消息中的 idempotencyKey；
- `X-RDINP-Attempt` 是从 0 开始的绑定层重传计数，不进入对象签名；
- 路径 negotiationId 必须等于消息体中的已签名值；
- API 必须使用 TLS 1.3 或提供等价机密性与完整性的 QUIC 绑定；
- 推荐 mTLS；也可使用 OAuth2 客户端凭证，但对象签名始终强制；
- HTTP 2xx 只表示接口层已接受/持久化消息，不表示协商成功；
- HTTP 202 后必须通过响应位置、事件流或状态查询获取下一协议动作。

### 14.2 HTTP 状态映射

| HTTP | 含义 | 典型协议错误 |
|---|---|---|
| 400 | JSON/Schema/路径正文不一致 | INVALID_MESSAGE |
| 401 | 通道认证失败 | AUTHENTICATION_FAILED |
| 403 | 角色或资源授权失败 | AUTHORIZATION_FAILED |
| 404 | 协商不存在或被隐藏 | — |
| 409 | 幂等、版本、状态或提交冲突 | VERSION_CONFLICT、COMMIT_CONFLICT |
| 410 | 终态不再接受该操作 | INVALID_MESSAGE |
| 412 | 资源版本、预留、fencingToken 或时间前提失败 | RESOURCE_STATE_STALE、RESERVATION_EXPIRED |
| 413 | 超过 maxMessageBytes | MESSAGE_BUDGET_EXCEEDED |
| 422 | 语义无效或资源不可行 | RESOURCE_INFEASIBLE、DEADLINE_UNSATISFIABLE |
| 429 | 轮次/消息/发送预算耗尽 | ROUND_LIMIT_EXCEEDED、MESSAGE_BUDGET_EXCEEDED |
| 503 | 当前无法提供声明保证 | PROFILE_MISMATCH、NETWORK_ASSUMPTION_VIOLATED |

HTTP 错误响应不替代签名的 TERMINATE。只要仍处于协议稳定期，R 必须把业务失败终局化为 TERMINATE。

## 15. 安全要求

### 15.1 通道安全

除公开 Profile 端点外，所有接口必须经过认证和授权。实现不得仅依赖源 IP 识别 Agent。授权必须绑定 agentId、角色、negotiationId 和允许的消息类型。

### 15.2 对象安全

对象签名必须覆盖：协议/版本、消息类型、发送与接收方、所有 ID、序号、轮次、时间、幂等键、前序摘要和完整 payload。否则一个真实报价可能被搬移到另一协商或资源版本。

### 15.3 抗重放

接收方必须检查 nonce、senderSequence、expiresAt、deadline 和幂等键。过期消息不得产生副作用。重放缓存不得在 deadline 前清除。

### 15.4 密钥轮换与撤销

实现必须在验签时记录 kid、算法和验证时间。协商开始后如密钥被撤销，应根据本地策略终止未提交协商；已经签发的 CommitCertificate 是否继续有效由信任域的历史验证策略决定，但不得静默替换证书签名。

### 15.5 日志隐私

审计日志必须保存消息摘要、状态迁移、资源版本和签名元数据；不应默认记录完整业务载荷或敏感应用上下文。日志访问必须授权。

## 16. A2A、ACP、ADP 兼容映射

### 16.1 A2A

Agent Card 可声明：

```json
{
  "uri": "urn:6g-rdinp:extension:0.2",
  "description": "Bilateral resource-aware deterministic intent negotiation",
  "required": false,
  "params": {
    "mediaType": "application/vnd.6g-rdinp+json;version=0.2",
    "profileUrl": "https://agent.example.org/6g-rdinp/v0.2/.well-known/6g-rdinp-profile"
  }
}
```

RDINP 消息应放在结构化 Part 中；外层 A2A Task 仅作为生命周期容器。CommitCertificate 应作为最终 Artifact。映射建议：

| RDINP | A2A Task |
|---|---|
| CREATED/PROPOSED/NEGOTIATING/RESERVED/COMMITTING/TERMINATING | SUBMITTED 或 WORKING |
| CONFIRMED | COMPLETED，Artifact 含证书 |
| REJECTED | REJECTED |
| ABORTED | CANCELED 或 FAILED，并保留 TerminalDecision |
| EXPIRED/RECOVERY_REQUIRED | FAILED，并使用扩展错误码 |

### 16.2 ACP

RDINP JSON 可作为 `MessagePart.content`，`content_type` 设置为专用媒体类型。ACP Run/Session 用于承载和查询，RDINP 状态仍独立保存。ACP 的 `completed` 只有在输出含有效 CommitCertificate 时才能映射为 RDINP CONFIRMED。

### 16.3 ADP

ADP `negotiate` 可承载 PROPOSE/COUNTER/OFFER；只有 RDINP COMMIT_ACK 后才能创建或接受 ADP Transaction。ADP `accepted` 不得反向推导资源已提交。

## 17. 错误注册表

| 错误码 | 是否可重试 | COMMIT 前处置 | COMMIT 后处置 |
|---|---:|---|---|
| INVALID_MESSAGE | 否 | TERMINATE(REJECTED) | 保留原决定并审计 |
| AUTHENTICATION_FAILED | 否 | 不执行副作用；能认证上下文时终止 | 保留原决定 |
| AUTHORIZATION_FAILED | 否 | TERMINATE(REJECTED) | 保留原决定 |
| SIGNATURE_INVALID | 否 | 不执行副作用并审计 | 保留原决定 |
| REPLAY_DETECTED | 否/返回缓存 | 同摘要返回缓存，不同摘要终止 | 返回原决定 |
| SEQUENCE_GAP | 是 | 状态查询/有限缓冲 | 状态查询 |
| VERSION_CONFLICT | 条件可重试 | 新 proposalId/resourceVersion | 返回原决定 |
| PROFILE_MISMATCH | 否 | TERMINATE(REJECTED) | 不应发生 |
| DEADLINE_UNSATISFIABLE | 否 | TERMINATE(REJECTED) | 不应进入 COMMITTING |
| ROUND_LIMIT_EXCEEDED | 否 | TERMINATE(REJECTED) | 不应发生 |
| MESSAGE_BUDGET_EXCEEDED | 否 | TERMINATE(REJECTED/EXPIRED) | 进入恢复诊断，不回滚 |
| RESOURCE_INFEASIBLE | 条件可重试 | COUNTER 或 TERMINATE | 不得撤销证书 |
| RESOURCE_STATE_STALE | 是 | 新快照/新 OFFER | 返回原决定 |
| RESERVATION_CONFLICT | 是 | 重新预留或终止 | 不得修改已提交分配 |
| RESERVATION_EXPIRED | 否 | TERMINATE(EXPIRED) | 不应确认旧租约 |
| COMMIT_CONFLICT | 否 | 保留首次决定并审计 | 返回首次证书 |
| NETWORK_ASSUMPTION_VIOLATED | 否 | 终止未提交协商 | RECOVERY_REQUIRED |
| INTERNAL_ERROR | 取决于剩余预算 | 恢复或终止 | 保留持久化决定 |

## 18. 形式化性质与证明义务

### P1 认证安全性与抗重放

在签名不可伪造、哈希抗碰撞、身份绑定可信且 nonce 不重复的假设下，攻击者不能使诚实参与方把伪造、篡改、跨协商搬移或已处理消息接受为新的有副作用消息，成功概率除密码原语失效概率外可忽略。

### P2 结果一致性

对任一 negotiationId，至多存在一个权威终局 decisionDigest。若一方持有有效 CommitCertificate，则另一方最终只能确认同一 `(proposalId, reservationId, resourceVersion, decisionDigest)`；若协商失败，双方最终保存 R 签发的同一 TerminalDecision。成功与失败终态互斥。

### P3 有界终止

若 A1—A12 成立、准入不等式成立且实现遵守时间守卫，则 I 与 R 在 deadline 前进入 CONFIRMED 或相同失败终态，不会无限停留在非终态。证明应对顺序逻辑消息数归纳，并验证每条消息在 H 内完成。

### P4 资源可行性

若 R 的预留账本可串行化、所有 OFFER 均通过容量下界检查且租约覆盖执行窗口，则任何有效 CommitCertificate 的分配满足全部硬约束，且所有暂态与已提交分配总量在任意时刻不超过 `C⁻_r(t)`。

推荐验证组合：TLA+ 检查状态一致性与幂等不变量，UPPAAL 检查时钟守卫与 deadline，SMT/资源账本模型检查资源容量不变量。

## 19. 一致性要求与测试清单

### 19.1 Initiator 合规

I 必须：

- 生成唯一 ID、严格递增轮次/序号和不可变提议；
- 在发送前持久化状态；
- 验证 OFFER 的资源、租约、fencingToken 与时间守卫；
- COMMIT 后不回滚；
- 只接受有效 CommitCertificate 或 R 签发的 TerminalDecision；
- 按预算重传并支持 STATUS 恢复。

### 19.2 Responder 合规

R 必须：

- 实现原子资源预留/提交/释放和 fencingToken；
- 提供保守资源容量下界；
- 为 negotiationId 强制唯一终局决定；
- 对重复请求返回持久化的同一结果；
- 在业务失败时生成签名 TERMINATE；
- 在 COMMIT 后生成双签名证书并保持资源租约。

### 19.3 必测场景

1. 第 1…B 次发送分别丢失，第 B+1 次成功；
2. OFFER、COMMIT、COMMIT_ACK 各自丢失和重复；
3. 相同幂等键相同/不同摘要；
4. 乱序 COMMIT、旧 resourceVersion、旧 fencingToken；
5. 临近 commitBy 和 deadline 的边界时刻；
6. 并发预留冲突和资源变化达到 γ 上界；
7. COMMIT 后收到 ABORT_REQUEST；
8. 节点在预留后、提交前、提交后重启；
9. 签名篡改、nonce 重放和跨协商搬移；
10. 事件流断开后通过 snapshot/STATUS 恢复。

任何测试中都不得出现两个提交方案、提交与失败并存、资源超售或在假设成立时超过 deadline。

## 20. 版本与扩展

版本 0.2 的扩展标识为 `urn:6g-rdinp:extension:0.2`。实现遇到未知必需消息类型或安全 Profile 必须拒绝协商；未知可选应用字段只能出现在明确允许扩展的 `applicationContext` 或 `data` 中。

后续版本可以增加动态发现、多智能体/多资源方提交、移动性导致的资源所有权迁移和拜占庭问责，但不得在不变更主版本语义的情况下削弱本版的唯一提交、资源隔离或 deadline 守卫。

## 参考规范

- A2A Protocol Specification v1.0（本地固定副本）
- ACP OpenAPI Specification 0.2.0（本地固定副本）
- ADP v2 Formal Specification（本地固定副本）
- JSON Schema Draft 2020-12
- OpenAPI Specification 3.1.1
- RFC 7515: JSON Web Signature
- RFC 8785: JSON Canonicalization Scheme
- RFC 9110: HTTP Semantics
- RFC 8446: TLS 1.3
