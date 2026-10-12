# A2A Protocol Specification v1.0 第三遍精读：6G扩展需求与协议缺口

## 0. 目的、范围与结论边界

本轮精读覆盖：

- 3.3：幂等性、错误、异步处理和能力校验；
- 4.6：扩展声明、扩展点、版本与兼容性；
- 5.2：协议选择与回退；
- 7：认证与授权；
- 8.4：Agent Card签名；
- 12：自定义绑定；
- 13：安全考虑。

研究目标是分析A2A v1.0相对于以下问题的规范缺口：

> 在有界时延、有界连续丢包、时钟误差有界和资源动态变化条件下，两个或多个智能体如何在限定轮次、限定消息开销和截止时间内达成资源可行、结果一致的意图协商；无法满足时，必须在截止时间前确定性拒绝或终止。

这里的“缺口”是**A2A v1.0规范相对于本课题目标的能力缺口**，不等价于“学术界从未研究”。论文创新性还需继续对照分布式一致性、实时系统、无线可靠传输、资源预留和安全协议文献验证。

官方来源：

- https://a2a-protocol.org/latest/specification/
- https://a2a-protocol.org/latest/definitions/
- https://github.com/a2aproject/A2A/blob/main/specification/a2a.proto

---

## 1. 阅读思考过程

### 1.1 先把规范词强度转化为保证等级

阅读时把每项机制分成三类：

| 规范词 | 解释 | 能否用于确定性保证 |
|---|---|---|
| `MUST` | 所有兼容实现必须满足 | 可以构成协议保证，但仍需检查故障条件和作用范围 |
| `SHOULD` | 原则上应满足，但允许有理由偏离 | 不能单独构成严格确定性保证 |
| `MAY` | 实现可选 | 不能作为跨实现的保证 |

例如，`SendMessage`只被规定为**MAY幂等**，所以不能由`messageId`推导出“任意兼容服务器必然去重”。推送要求至少尝试一次，但重试是MAY/SHOULD，因而不能推出固定时间内必达。

### 1.2 不问“有没有机制”，而问“机制覆盖到哪一级”

对每项功能连续追问：

1. 是否有字段？
2. 是否有明确语义？
3. 是否有状态迁移规则？
4. 是否有故障下行为？
5. 是否有时间或次数上界？
6. 是否能由对端验证？

例如A2A有`REJECTED`状态，但没有规定“截止时间到达时必须转入REJECTED”、谁负责计时、时钟误差如何处理、拒绝是否同步给全部参与方。这说明“有拒绝状态”不等于“有确定性拒绝机制”。

### 1.3 沿完整保证链查找断点

对资源协商，完整链条应当是：

```text
请求已发送
→ 请求已收到并去重
→ 资源状态足够新鲜
→ 提议在当前资源上可行
→ 资源已暂态预留
→ 所有参与方对同一版本准备完成
→ 同一决定已提交
→ 提交结果已确认或在截止时间前确定终止
```

A2A主要覆盖“请求传递—Task执行—结果返回”，没有定义中间的资源预留和分布式提交语义。因此研究重点不是增加几个JSON字段，而是补齐这条保证链。

### 1.4 分别检查控制面、消息面、决定面和绑定面

- 控制面：Agent Card能否声明6G协商能力和保证等级；
- 消息面：提议、确认、序号、轮次和截止时间如何携带；
- 决定面：最终接受/拒绝是否可验证、是否对所有参与者一致；
- 绑定面：不同传输或无线自定义绑定是否保持相同保证。

这使扩展设计形成四层映射：

```text
AgentCard.params       → 宣告支持哪些保证
Message extension     → 携带协商控制信息
Part.data              → 携带结构化资源提议
Artifact extension    → 携带最终决定和提交证据
Custom binding/profile→ 规定传输、重传、顺序和安全映射
```

### 1.5 将安全问题从“通道安全”提升为“决定安全”

A2A依赖HTTPS/TLS、OAuth、API Key、OIDC和mTLS等Web安全机制，并允许对Agent Card进行JWS签名。但本课题还需要问：

- 谁提出了这个资源报价？
- 报价是否属于这个`negotiationId`和这一轮？
- 签名是否覆盖资源版本、截止时间和参与者集合？
- 中间网关重新建立TLS后，端到端决定是否仍可验证？
- 旧的接受消息能否被重放到新的协商？

因此需要的不是简单“再加TLS”，而是对协商消息和最终决定做对象级保护。

### 1.6 用可验证性筛选研究需求

每项6G需求最终都应对应测试或证明：

- 安全性：不会出现两个诚实参与方提交互相冲突的结果；
- 活性：在故障模型成立时，截止时间前完成或终止；
- 资源可行性：提交结果满足资源约束且引用未过期的资源版本；
- 有界性：轮次、消息数、重传次数和完成时间都有上界；
- 可审计性：最终决定及其参与者确认能够被验证。

---

## 2. A2A已有基础与可复用位置

| A2A已有机制 | 可复用之处 | 不能直接推出的保证 |
|---|---|---|
| `messageId` | 可作为消息去重键的组成部分 | SendMessage只MAY幂等；没有强制去重窗口和冲突检测 |
| 标准错误模型 | 可扩展机器可读错误和跨绑定映射 | 没有协商超时、轮次耗尽、资源过期、提交冲突等错误 |
| Agent Card扩展 | 可声明6G扩展URI、是否必需和参数 | 没有保证等级的标准语义和参数选择算法 |
| Message/Artifact扩展 | 可承载协商控制字段和最终决定 | 自由metadata本身不提供状态机、签名和一致性 |
| 扩展URI版本化 | 可通过新URI处理破坏性升级 | 不自动协商参数，也不自动阻止安全/确定性降级 |
| 接口有序选择 | 可选择JSON-RPC、gRPC、HTTP或自定义绑定 | 选择的是传输绑定，不是资源方案或确定性等级 |
| Task终态 | 可把完成、失败、取消、拒绝作为外层结果 | 不能证明多参与者对同一资源决定达成一致 |
| HTTPS/TLS和认证方案 | 可复用企业身份和通道机密性 | 不等于端到端协商消息签名和抗重放 |
| Agent Card JWS签名 | 可验证能力声明来源和完整性 | 签名是可选的，且只覆盖Agent Card，不覆盖运行时消息/Artifact |
| 自定义绑定指南 | 允许设计6G无线绑定或无线传输Profile | 只要求文档化重连/顺序，没有给出丢包和时延上界 |
| 推送至少尝试一次 | 明确允许重复并要求客户端幂等处理 | 没有固定重试次数、固定截止时间或Exactly-once |

---

## 3. 产出一：6G扩展总体需求

### 3.1 建议的扩展结构

建议定义一个版本化扩展URI，例如：

```text
https://example.org/a2a/extensions/6g-intent-negotiation/v1
```

破坏性变更使用新URI：

```text
.../v1 → .../v2
```

第一阶段建议仍使用A2A标准绑定实现扩展语义；当需要直接适配无线链路、QUIC、专用控制信道或轻量二进制编码时，再定义自定义绑定URI。这样能先验证科学机制，再验证传输优化。

### 3.2 Agent Card中的能力声明

服务器应在`AgentCard.capabilities.extensions`中声明：

```json
{
  "uri": "https://example.org/a2a/extensions/6g-intent-negotiation/v1",
  "description": "Bounded resource-aware intent negotiation",
  "required": true,
  "params": {
    "maxParticipants": 8,
    "maxRounds": 4,
    "maxMessageBytes": 4096,
    "supportedResourceTypes": ["radio", "compute", "energy"],
    "decisionModes": ["two-party", "coordinator-based-multiparty"],
    "reliabilityProfiles": ["bounded-loss-v1"],
    "securityProfiles": ["jcs-jws-es256-v1"],
    "supportsReservation": true,
    "supportsCommitCertificate": true
  }
}
```

`required: true`的作用是让不理解扩展的客户端失败关闭，避免回退为普通A2A后误以为仍具有确定性保障。

### 3.3 协商消息的控制信封

每条协商Message应具有结构化扩展控制信封，至少包括：

```text
negotiationId        协商实例
intentId             业务意图
proposalId           当前提议版本
participantId        消息发送者
participantSetHash   固定参与者集合摘要
phase                PROPOSE/COUNTER/PREPARE/COMMIT/ACK/ABORT等
round                当前轮次
sequenceNumber       当前发送者单调递增序号
inReplyTo            被响应的消息或提议
createdAt            创建时间
deadline             整个协商的绝对截止时间
expiresAt            本消息/提议过期时间
resourceVersion      使用的资源快照版本
ackRequired          是否必须显式确认
payloadDigest        资源负载摘要
securityProfile      对象级安全Profile
```

资源意图本体建议放在`Part.data`中，并声明专用MIME类型，例如：

```text
application/vnd.example.6g-intent+json;version=1
```

### 3.4 最终决定Artifact

最终Artifact不应只有自然语言“协商成功”，至少需要：

```text
decision             ACCEPT / REJECT / ABORT / EXPIRE
negotiationId
intentId
committedProposalId
resourceAllocation
resourceVersion
reservationId
validFrom / validUntil
participantSet
participantAcknowledgements
decisionDigest
commitCertificate
reasonCode
```

---

## 4. 产出二：可靠性缺口

### 4.1 缺口矩阵

| A2A现状 | 缺口 | 在无线网络中的风险 | 6G扩展要求 |
|---|---|---|---|
| SendMessage仅MAY幂等 | 去重不是强制能力 | 重传可能创建多个Task、重复预留或重复提交 | 强制幂等键、去重窗口、相同ID不同内容冲突检测 |
| `messageId`可用于重复检测 | 无序号、确认号和确认语义 | 无法判断丢失、重复、延迟还是乱序 | `sequenceNumber`、`ackFor`、累计/选择确认 |
| 流事件要求保持生成顺序 | 顺序不等于完整交付 | 断线后不知道缺失了哪些事件 | 事件序号、缺口检测、重放起点、最终快照校验 |
| 推送至少尝试一次 | 重试次数和截止时间不是强制上界 | 到截止时间仍可能没有确定结果 | 固定最大尝试次数、退避表和绝对停止时间 |
| 客户端SHOULD幂等处理推送 | 幂等处理不是统一协议 | 不同实现对重复COMMIT处理不一致 | 所有决定消息必须幂等；重复提交返回同一结果 |
| Custom binding要求描述重连 | 没有规定如何恢复一致状态 | 重连后可能使用过期提议或错过终态 | Resume Token、最后确认序号、状态摘要和重新同步 |
| 标准错误可给Retry-After | 是否返回及如何遵守均可选 | 重试不可预测，可能突破消息预算 | 规范化可重试/不可重试错误和确定重试日程 |
| Part支持raw/url/data | 没有无线MTU、分片和重组规则 | 大消息增加丢包和截止时间失效概率 | 最大消息大小、分片ID、片序号、重组截止时间或禁止分片 |

### 4.2 可靠性规范需求

| 编号 | 规范需求 |
|---|---|
| `REL-01` | 每条协商消息必须携带`negotiationId`、发送者`participantId`和单调递增`sequenceNumber`。 |
| `REL-02` | 接收者必须按`(negotiationId, participantId, sequenceNumber)`去重，并在可配置但有下界的窗口内保存结果。 |
| `REL-03` | 相同幂等键但负载摘要不同必须作为`DuplicateConflict`拒绝，不能覆盖原消息。 |
| `REL-04` | 关键消息`PREPARE/COMMIT/ABORT`必须显式确认；确认必须引用被确认消息的摘要。 |
| `REL-05` | 协议必须给出最大连续丢包数`B`、最大有效传输时延`Δ`和最大时钟误差`ε`的系统假设。 |
| `REL-06` | 重传次数、各次重传时刻和最后允许发送时间必须可计算，不能使用无上界重试。 |
| `REL-07` | 所有重试必须受总消息预算`Mmax`约束；预算耗尽时立即进入确定终止流程。 |
| `REL-08` | 流/连接恢复必须携带最后确认序号或状态摘要，支持缺口检测和确定性重同步。 |
| `REL-09` | 重组后的消息必须在`expiresAt`前完整且验证通过，否则丢弃并返回确定错误。 |
| `REL-10` | 协议必须区分暂时不可达、永久不支持、负载无效、资源不可行和安全验证失败。 |

### 4.3 可证明的时间上界示例

若每一轮最多发生`B`次连续丢失，每次尝试及确认的有效往返上界为`2Δ`，处理上界为`P`，安全裕量为`G`，则单轮可保守预算为：

```text
T_round ≤ (B + 1) × (2Δ + P) + G
```

若最多`Rmax`轮，则协议必须检查：

```text
now + Rremaining × T_round + T_commit ≤ deadline - ε
```

若不满足，应立即拒绝或终止，而不是继续发送大概率来不及完成的提议。

---

## 5. 产出三：确定性缺口

### 5.1 缺口矩阵

| A2A现状 | 缺口 | 后果 | 6G扩展要求 |
|---|---|---|---|
| 有Task状态枚举 | 没有完整合法迁移表、守卫条件和非法迁移处理 | 不同实现可能采用不同迁移 | 定义独立协商状态机和规范性转移矩阵 |
| 有`COMPLETED/REJECTED/FAILED` | 无截止时间驱动的强制转移 | Task可长期停留在WORKING或INPUT_REQUIRED | 每个非终态设置最晚退出时间 |
| 支持多轮Message | 无最大轮数 | 反提议可能无限循环 | `maxRounds`和每轮固定动作集合 |
| 有Task结果Artifact | 无多方提交语义 | 一方COMPLETED不代表其他方接受同一方案 | PREPARE/COMMIT/CONFIRM或等价原子提交机制 |
| 支持Cancel | 取消不保证成功 | 截止时间到达时资源可能仍被占用 | ABORT/EXPIRE必须规定资源释放和幂等确认 |
| 协议选择支持回退 | 回退可能降低保证 | 从可靠绑定回退后仍被误认为确定性协商 | 保证感知选择和禁止静默降级 |
| 当前Task可被GetTask查询 | 单服务器快照不是一致性证据 | 多参与方可能观察到不同最终决定 | 决定摘要、参与者确认和Commit Certificate |
| 错误有机器可读代码 | 无协商终止原因分类 | 无法区分资源不可行和协议未完成 | 确定性终止原因枚举 |

### 5.2 建议的协商状态机

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> COUNTERED: 对方给出反提议且轮次未耗尽
    COUNTERED --> PROPOSED: 发起方提交新版本

    PROPOSED --> RESERVED: 资源可行并建立暂态预留
    COUNTERED --> RESERVED: 接受反提议并预留
    RESERVED --> PREPARED: 全部校验完成
    PREPARED --> COMMITTED: 收到要求的准备确认
    COMMITTED --> CONFIRMED: 收到最终确认或生成提交证书

    PROPOSED --> REJECTED: 资源不可行或保证不足
    COUNTERED --> REJECTED: 轮次耗尽或无可接受方案
    RESERVED --> ABORTED: 参与方失败或预留冲突
    PREPARED --> ABORTED: 截止时间不足或确认缺失

    PROPOSED --> EXPIRED: deadline到达
    COUNTERED --> EXPIRED: deadline到达
    RESERVED --> EXPIRED: reservation过期
    PREPARED --> EXPIRED: commit截止时间到达

    CONFIRMED --> [*]
    REJECTED --> [*]
    ABORTED --> [*]
    EXPIRED --> [*]
```

### 5.3 确定性规范需求

| 编号 | 规范需求 |
|---|---|
| `DET-01` | 必须定义协商状态、合法迁移、触发事件、守卫条件和动作。 |
| `DET-02` | 每个非终态必须存在绝对截止时间或由总截止时间推导的阶段截止时间。 |
| `DET-03` | 协商必须声明`maxRounds`、`maxMessages`和`maxRetransmissions`。 |
| `DET-04` | 当剩余时间不足以完成最坏情况下的后续阶段时，必须提前拒绝或终止。 |
| `DET-05` | 同一`negotiationId`最多只能提交一个`proposalId`；冲突提交必须被检测。 |
| `DET-06` | 最终接受必须绑定固定参与者集合、固定资源版本和固定提议摘要。 |
| `DET-07` | 协议必须定义参与者失联、协调者崩溃和重连后的恢复或终止规则。 |
| `DET-08` | `ABORT/REJECT/EXPIRE`必须幂等，并明确释放所有暂态预留。 |
| `DET-09` | 必须定义可机读终止原因，不允许只有自然语言说明。 |
| `DET-10` | 规范应明确安全性和活性性质，并通过模型检查或定理证明验证。 |

### 5.4 建议证明的性质

```text
Agreement：任意两个诚实参与者不会确认不同proposalId。
Validity：只有满足资源约束且资源版本有效的提议才能提交。
Termination：在假设Δ、B、ε成立时，所有参与者在deadline前确认或终止。
Boundedness：轮次≤Rmax，消息数≤Mmax，重传数≤Kmax。
Reservation Safety：同一排他资源不会被两个冲突协商同时提交。
```

---

## 6. 产出四：资源感知缺口

### 6.1 首先澄清“Resource Error”不是无线资源模型

A2A第3.3节中的“Resource Errors”指Task或配置等API资源不存在/不可访问，不是频谱、计算、能量等6G资源不可行。因此不能把`TaskNotFoundError`等同于“无线资源不足”。

### 6.2 缺口矩阵

| A2A现状 | 缺口 | 风险 | 6G扩展要求 |
|---|---|---|---|
| Agent Card描述技能和静态能力 | 没有实时可用容量和负载 | 依据过时Card发起不可行请求 | 动态资源快照、版本和新鲜度 |
| Part.data可承载任意JSON | 没有统一资源类型、单位和约束语义 | 相同字段被不同Agent解释不同 | 标准资源Schema和单位体系 |
| Extended Agent Card可含配额 | 配额不等于瞬时可用资源，也无一致更新语义 | 不能用于确定性可行性判断 | 区分静态能力、准静态配额和动态可用量 |
| Artifact可返回任意结果 | 没有预留、租约和释放语义 | 返回“接受”时资源可能已被他人占用 | `reservationId`、TTL、租约状态和原子提交 |
| 错误模型可扩展详情 | 无资源不可行、资源过期、预留冲突代码 | 客户端无法采取确定动作 | 资源类错误和可替代方案结构 |
| 支持metadata | 缺乏新鲜度、置信度和来源要求 | 预测资源状态被当作确定状态 | timestamp、validUntil、confidence、provenance |
| 支持多Agent交互 | 没有跨域资源依赖表达 | 无线、算力、能量分别可行但联合不可行 | 多资源向量、联合约束和原子资源组 |

### 6.3 资源模型至少需要哪些字段

```text
resourceType          radio / compute / storage / energy / sensing
resourceId            资源标识或资源池标识
domainId              所属管理域
quantity              数量
unit                  Hz, PRB, Mbps, cycle/s, byte, joule等
direction             uplink / downlink / bidirectional
location              空间范围或覆盖区
timeWindow            validFrom / validUntil
constraints           delay, jitter, loss, reliability, energy等
priority              优先级
preemptible           是否允许抢占
resourceVersion       资源快照版本
observedAt            观测时间
freshnessBound        最大允许陈旧度
confidence            预测资源的置信度
reservationId         暂态预留ID
reservationExpiry     预留到期时间
alternativeSet        可接受替代方案
```

### 6.4 资源感知规范需求

| 编号 | 规范需求 |
|---|---|
| `RES-01` | 必须定义类型化资源向量、单位、上下限、时间窗和约束方向。 |
| `RES-02` | 每次报价必须引用`resourceVersion`、`observedAt`和`validUntil`。 |
| `RES-03` | 接收方必须在提交前再次检查资源版本和新鲜度；过期报价不得提交。 |
| `RES-04` | 资源可行性结果必须区分`FEASIBLE/INFEASIBLE/STALE/CONFLICT/UNKNOWN`。 |
| `RES-05` | 暂态接受必须创建有TTL的`reservationId`，不能直接等同于最终提交。 |
| `RES-06` | 协商失败、取消、过期或安全验证失败时必须幂等释放预留。 |
| `RES-07` | 多种资源存在耦合时，必须表示联合约束和原子资源组。 |
| `RES-08` | 替代方案必须具有独立`proposalId`和资源版本，不能覆盖旧提议。 |
| `RES-09` | 对预测性资源信息必须声明置信度、预测区间和来源。 |
| `RES-10` | 资源Schema必须定义规范化表示，使摘要、签名和跨绑定比较一致。 |

---

## 7. 产出五：安全缺口

### 7.1 A2A已经提供什么

- 生产部署必须使用HTTPS或gRPC TLS，推荐现代TLS；
- 客户端应验证服务器TLS证书；
- Agent Card可声明API Key、HTTP Auth、OAuth2、OIDC和mTLS等方案；
- 服务器必须认证每个请求，并对每个操作执行授权检查；
- Task可通过`AUTH_REQUIRED`请求任务内授权；
- Agent Card可选使用JWS签名，签名前使用JCS规范化；
- Agent Card签名支持`alg`、`kid`、可选`jku`和多签名以便密钥轮换；
- 自定义绑定必须说明凭证传输、认证挑战和安全措施。

### 7.2 缺口矩阵

| A2A现状 | 缺口 | 攻击/错误后果 | 6G扩展要求 |
|---|---|---|---|
| TLS保护传输通道 | 经代理、网关或跨域转发后缺乏端到端对象完整性 | 中间节点可改变提议而下游无法验证原发送者 | Message/Artifact对象级签名 |
| Agent Card签名为MAY | 能力声明可能未签名 | 攻击者篡改绑定、扩展或安全能力 | 确定性Profile中要求签名和验证失败关闭 |
| JWS只规范Agent Card | 运行时Message、Task更新、Artifact没有统一签名规则 | 接受、拒绝和资源报价无法独立举证 | 定义运行时签名对象及规范化规则 |
| 有`messageId` | 无强制nonce、序号窗口和过期校验 | 旧的ACCEPT/COMMIT可被重放 | sequence、nonce、deadline和抗重放缓存 |
| 授权模型由实现定义 | 资源预留/提交权限没有标准权限语义 | 有调用权限不代表有占用资源权限 | 标准协商动作权限和资源作用域 |
| `AUTH_REQUIRED`可请求授权 | 授权凭证与具体协商动作绑定未定义 | 一个凭证被复用于其他Task或后续消息 | 将凭证绑定agent、negotiationId、action、resource和有效期 |
| Agent Card签名支持密钥轮换 | 运行时消息的吊销、轮换和历史验证未定义 | 已撤销密钥仍可能被接受 | 密钥状态、验证时间、吊销和算法Profile |
| Webhook有认证建议 | 重复和伪造通知仍需客户端自行处理 | 伪造终态或提交确认 | 签名的事件、任务绑定和确认摘要 |
| 自定义绑定要求“保持安全” | 没有无线链路的统一安全保证等级 | 不同绑定安全能力不可比较 | 保证感知安全Profile和禁止降级 |

### 7.3 消息签名应覆盖哪些字段

签名载荷至少应绑定：

```text
A2A protocol version
6G extension URI/version
sender participantId
receiver/participant set hash
contextId
taskId
messageId
negotiationId
intentId
proposalId
phase
round
sequenceNumber
inReplyTo
createdAt
deadline / expiresAt
resourceVersion
payloadDigest
previousDecisionDigest（如使用哈希链）
```

否则攻击者可能把一个真实签名的资源报价搬到另一个Task、另一轮或另一个参与者集合中使用。

### 7.4 安全规范需求

| 编号 | 规范需求 |
|---|---|
| `SEC-01` | 使用确定性协商Profile时，Agent Card及扩展能力声明必须签名并验证。 |
| `SEC-02` | `PROPOSE/PREPARE/COMMIT/ABORT/DECISION`等关键对象必须具有端到端签名。 |
| `SEC-03` | JSON Profile必须规定JCS规范化和JWS签名；二进制Profile可定义等价COSE方案，但语义必须一致。 |
| `SEC-04` | 签名必须绑定身份、协商ID、Task/Message ID、轮次、阶段、截止时间、资源版本和负载摘要。 |
| `SEC-05` | 接收方必须实施nonce/序号抗重放窗口，并拒绝过期消息。 |
| `SEC-06` | 同一签名消息只能在其声明的参与者集合、资源域和动作作用域内有效。 |
| `SEC-07` | 协议必须定义密钥发现、信任锚、轮换、撤销、算法允许列表和验证失败行为。 |
| `SEC-08` | 安全Profile协商失败或发生降级时必须拒绝，不能回退到未签名模式。 |
| `SEC-09` | 最终提交证书必须包含所需参与者对同一决定摘要的有效确认。 |
| `SEC-10` | 日志和审计记录不得泄露凭证或敏感资源拓扑，但应保留决定验证所需的摘要和签名。 |

---

## 8. 协议选择和自定义绑定的关键缺口

### 8.1 A2A中的“协议协商”不是意图协商

A2A第5.2节的Protocol Selection and Negotiation实际解决：

```text
在Agent Card声明的JSON-RPC、gRPC、HTTP+JSON或自定义绑定中选择一个。
```

它不解决：

- 接受哪个资源方案；
- 采用几轮协商；
- 选择何种可靠性保证；
- 选择何种提交算法；
- 选择何种安全Profile。

### 8.2 需要增加保证感知选择

| 编号 | 规范需求 |
|---|---|
| `COMP-01` | Client必须根据deadline、消息大小、可靠性Profile和安全Profile筛选接口，而不只是选择首个支持的传输。 |
| `COMP-02` | 所选绑定必须声明可提供的最大消息、顺序、重连、时延和丢包处理能力。 |
| `COMP-03` | 若绑定不能满足所请求保证，必须返回`GuaranteeNotSupported`，不能尽力而为后仍声称确定性。 |
| `COMP-04` | Fallback不得降低`required`扩展、安全Profile或确定性等级；任何降级都必须显式重新协商。 |
| `COMP-05` | 不同绑定对同一协商必须保持ID、状态、截止时间、错误和签名载荷语义等价。 |
| `COMP-06` | 自定义无线绑定必须定义服务参数传输、错误映射、事件顺序、重连恢复、流终止和认证集成。 |
| `COMP-07` | 自定义绑定必须提供与至少一个标准绑定的互操作一致性测试。 |

### 8.3 第一阶段是否需要自定义无线绑定

推荐顺序：

1. 先定义绑定无关的协商状态机、资源Schema和保证；
2. 在A2A HTTP+JSON或gRPC上实现参考原型；
3. 注入有界时延、连续丢包和资源变化进行实验；
4. 再定义轻量无线自定义绑定，证明它与标准绑定语义等价且开销更低。

这样可以把“协商机制贡献”和“传输优化贡献”分开评价。

---

## 9. 建议新增的错误类型

| 错误 | 含义 | 建议外层Task结果 |
|---|---|---|
| `DeadlineExceeded` | 无法在截止时间前完成 | `REJECTED`或`FAILED`，需在Profile中固定 |
| `RoundLimitExceeded` | 已达到最大协商轮数 | `REJECTED` |
| `MessageBudgetExceeded` | 达到消息/重传预算 | `FAILED`或`REJECTED` |
| `ResourceInfeasible` | 当前资源无法满足硬约束 | `REJECTED` |
| `ResourceStateStale` | 资源快照超过新鲜度上限 | 可重试但不得提交 |
| `ReservationConflict` | 资源已被其他协商占用 | `REJECTED`或返回替代方案 |
| `ReservationExpired` | 暂态预留到期 | `EXPIRED`映射到外层`FAILED/REJECTED` |
| `CommitConflict` | 同一协商检测到冲突提交 | `FAILED`并触发安全审计 |
| `ParticipantUnreachable` | 在有界重试内无法联系参与者 | 确定中止 |
| `DuplicateConflict` | 相同幂等键具有不同负载 | `FAILED`并触发安全审计 |
| `ReplayDetected` | 消息过期、nonce或序号重复 | 拒绝消息并记录 |
| `SecurityProfileMismatch` | 无共同安全Profile | `REJECTED` |
| `GuaranteeNotSupported` | 绑定或Agent无法提供所请求保证 | `REJECTED` |

这些错误还需映射到JSON-RPC、gRPC、HTTP和未来无线绑定的原生错误码。

---

## 10. 最小可行的第一阶段6G扩展

建议第一阶段只实现以下闭环：

### 10.1 故障模型

- 非拜占庭智能体；
- 消息可能丢失、重复、延迟或乱序；
- 最大有效时延`Δ`已知；
- 最大连续丢包数`B`已知；
- 时钟误差`ε`有界；
- 资源状态会变化，但通过版本和有效期管理；
- 第一版不研究动态发现和移动切换。

### 10.2 协商范围

- 先完成双智能体协商；
- 再扩展为单协调者的多智能体协商；
- 固定参与者集合；
- 固定最大轮数`Rmax`；
- 固定消息预算`Mmax`；
- 固定绝对截止时间`deadline`。

### 10.3 必须实现的协议机制

```text
类型化资源提议
+ 资源快照版本与有效期
+ 提议/反提议有限状态机
+ 暂态资源预留
+ 显式ACK与强制幂等
+ 有界重传
+ PREPARE/COMMIT/ABORT
+ 截止时间前拒绝/终止
+ 关键消息签名
+ 最终提交证书
```

### 10.4 推荐的评估指标

| 维度 | 指标 |
|---|---|
| 正确性 | 不一致提交次数、重复资源提交次数、过期资源提交次数 |
| 确定性 | 截止时间满足率、最坏完成时间、最坏终止时间 |
| 开销 | 总消息数、总字节数、重传数、签名验证开销 |
| 可靠性 | 不同`B`和`Δ`下的完成/拒绝比例 |
| 资源性 | 资源可行率、预留冲突率、资源利用率、资源浪费时间 |
| 安全性 | 重放、篡改、身份错绑、降级攻击检测率 |
| 兼容性 | 标准A2A客户端行为、自定义扩展失败关闭、跨绑定结果一致性 |

---

## 11. 空白的价值与可行性评估

| 空白 | 重要性 | 新颖性初评 | 第一阶段可行性 | 建议优先级 |
|---|---|---|---|---|
| 有界丢包下强制幂等与有界重传 | 高 | 中；需对照可靠传输/实时协议 | 高 | 1 |
| 截止时间和有限轮次协商状态机 | 高 | 中高；需对照实时协商/分布式提交 | 高 | 1 |
| 动态资源版本、预留与提交耦合 | 高 | 高潜力；需对照网络切片/资源编排 | 中高 | 1 |
| 多方一致提交证书 | 高 | 中；需对照2PC、Paxos/Raft及拜占庭协议 | 中 | 2 |
| 运行时对象签名与抗重放 | 高 | 中；密码原语成熟，协议绑定有创新空间 | 高 | 2 |
| 保证感知的绑定选择与禁止降级 | 中高 | 中高 | 高 | 2 |
| 轻量无线自定义A2A绑定 | 中高 | 中高 | 中 | 3 |
| 动态发现与移动性 | 中高 | 潜力高但范围过大 | 低于前述任务 | 后续 |

---

## 12. 第三遍结束后最重要的结论

1. A2A的幂等性不足以支持重复资源操作，因为SendMessage只MAY幂等。
2. A2A错误模型可扩展，但目前没有确定性协商和资源可行性错误语义。
3. A2A扩展URI、Agent Card params、Message/Artifact metadata为6G扩展提供了兼容入口。
4. `required: true`可用于失败关闭，但不能替代协商状态机和可靠传输规则。
5. A2A第5.2节选择的是通信绑定，不是业务意图或资源方案。
6. A2A主要提供通道安全与请求认证，运行时协商对象缺少统一端到端签名。
7. Agent Card签名使用JCS+JWS且是可选的，只能证明能力声明，不能证明运行时资源决定。
8. 自定义绑定被要求说明重连和顺序，但没有给出时延、丢包、重试和完成上界。
9. A2A Task完成只代表服务器任务完成，不代表多个参与者对同一资源版本一致提交。
10. 第一阶段真正的贡献应是“资源版本化预留 + 有界可靠交互 + 截止时间状态机 + 可验证提交”的组合机制。

