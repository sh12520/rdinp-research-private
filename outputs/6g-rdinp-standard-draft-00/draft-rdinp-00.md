# Resource-aware Deterministic Intent Negotiation Protocol（RDINP）

```text
Network Working Group                                     Research Draft
Internet-Draft: draft-rdinp-00                    Intended status: Standards Track
Protocol version: 1.0                                  Expires: 15 February 2027
Date: 15 August 2026
```

## Status of This Memo

本文档采用 Internet-Draft/Standards Track 风格编写，是用于研究、互操作实现和标准组织提交的**候选标准草案**。它未经 IETF、3GPP、ETSI、ITU-T 或其他标准组织批准，不得宣称为正式国际、国家或行业标准。

本草案的机器可读组成部分为：

- [rdinp-v1.0.schema.json](./rdinp-v1.0.schema.json)：JSON Schema Draft 2020-12；
- [openapi.yaml](./openapi.yaml)：OpenAPI 3.1.1 HTTP 绑定；
- [REGISTRIES.md](./REGISTRIES.md)：初始协议注册表；
- [CONFORMANCE.md](./CONFORMANCE.md)：一致性测试要求。

## Abstract

RDINP 定义一种在有界不可靠网络中运行的双边智能体意图协商协议。意图发起方和资源提供方在声明的截止时间、轮次、逻辑消息和物理发送预算内，就无线、网络、计算、存储、能量或感知资源形成一个可验证结果。协议通过资源容量下界、版本化快照、原子暂态预留、fencing token、不可逆 COMMIT、双签名提交证书和权威失败决定，在协议假设成立时提供安全性、一致性、有界终止和资源可行性保证。

RDINP 可以独立运行在 HTTP/2 或 HTTP/3 上，也可作为 A2A、ACP 或 ADP 的结构化扩展负载。动态智能体发现、多资源权威方原子提交和拜占庭共识不属于版本 1.0。

## 1. Introduction

现有智能体通信协议主要解决能力描述、任务提交、消息交换、异步执行和结果返回。它们通常不规定无线网络连续丢包边界、协商轮次上界、运行时资源预留、不可逆提交点或双方一致终止证据。因此，外层 Task、Run 或 Transaction 的完成状态无法单独证明：双方同意了同一提议、该提议引用的资源仍然有效、协议在截止时间内结束、或资源没有被并发协商重复分配。

RDINP 在现有协议外壳之上定义一个窄而可证明的协商层。版本 1.0 仅包含两个参与者和一个资源权威域，从而可以明确资源串行化点和终局决定者。多参与者协议应在后续版本中通过组合多个 RDINP 子事务或新的多方提交机制定义，不能通过简单扩展 participants 数组宣称兼容。

## 2. Conventions and Requirements Language

本文档中的英文关键词 **MUST**、**MUST NOT**、**REQUIRED**、**SHALL**、**SHALL NOT**、**SHOULD**、**SHOULD NOT**、**RECOMMENDED**、**NOT RECOMMENDED**、**MAY** 和 **OPTIONAL** 按 BCP 14（RFC 2119 与 RFC 8174）解释，且仅在全部大写时具有规范性。

中文“必须”“不得”“应”“不应”“可以”分别对应 MUST、MUST NOT、SHOULD、SHOULD NOT 和 MAY。若中英文解释冲突，以大写英文规范关键词所在条款为准。

本文档正文规范协议语义，[rdinp-v1.0.schema.json](./rdinp-v1.0.schema.json) 规范 JSON 结构，[openapi.yaml](./openapi.yaml) 规范 HTTP 绑定。Schema/OpenAPI 不能放宽正文的状态、时间、资源或安全要求；正文没有规定的接口结构以机器文件为准。草案组件出现无法同时满足的冲突时，实现不得自行选择较宽松解释，必须报告规范缺陷并停止声明该路径合规。

符号：

| 符号 | 含义 |
|---|---|
| I | Initiator，意图发起方 |
| R | Responder，资源提供与权威决定方 |
| Δ | 未丢失消息的最大单向网络时延 |
| B | 每个方向同一逻辑消息的最大连续丢失次数 |
| Π | 单个协议动作的最大本地处理与持久化时间 |
| ρ | 应用层物理重传间隔 |
| ε | 任一参与者与参考时钟的最大绝对偏差 |
| H | 一条关键逻辑消息的最坏送达并处理上界 |
| D | 协商全局 deadline |
| Rmax | I 可提交的最大提议轮数 |

## 3. Protocol Scope

### 3.1 In Scope

版本 1.0 规定：

1. I 与 R 之间的双边意图协商；
2. 结构化硬约束和软偏好；
3. 动态资源容量下界、快照、预留和租约；
4. 有界时延、连续丢包、处理时间和时钟偏差；
5. 有界轮次、逻辑消息、物理发送和 deadline；
6. 消息签名、幂等、顺序、抗重放和恢复；
7. 成功提交证书和失败终局决定；
8. HTTP+JSON 核心绑定及 A2A/ACP/ADP 封装规则。

### 3.2 Out of Scope

版本 1.0 不规定：

- Agent 动态发现、目录同步或路由；
- 自然语言意图解析；
- 多个独立资源权威方之间的原子提交；
- 拜占庭参与者下的一致性；
- 无界网络分区或无界节点宕机；
- 支付、结算、信誉或业务执行控制。

### 3.3 Roles and Authority

一个 negotiationId **MUST** 绑定恰好一个 I、一个 R 和一个 intentId。角色在协商生命周期内 **MUST NOT** 改变。

R 是资源账本和终局决定的唯一权威方：

- 只有 R 可以创建、提交、释放或到期处理 Reservation；
- 只有 R 可以签发 TERMINATE；
- I 的 ABORT_REQUEST 不是失败决定；
- 成功必须由同时绑定 I 的 COMMIT 与 R 的 COMMIT_ACK 的 CommitCertificate 证明。

## 4. Conformance Profiles

RDINP 定义三个一致性角色：

| Profile | 必须实现 |
|---|---|
| RDINP-Initiator-1.0 | I 状态机、十种消息的发送/接收子集、签名、重传、状态恢复、证书验证 |
| RDINP-Responder-1.0 | R 状态机、资源账本、容量下界、预留/租约、唯一决定、签名、恢复 |
| RDINP-HTTP-Binding-1.0 | HTTP/2 或 HTTP/3 API、TLS、媒体类型、幂等和错误映射 |

声明完整 `RDINP/1.0` 支持的部署 **MUST** 同时包含 Initiator 或 Responder 至少一个角色以及一个合规绑定。仅解析 JSON Schema 不构成协议合规。

## 5. Operating Assumptions and Admission

### 5.1 Assumptions

确定性保证仅在下列条件同时成立时适用：

| ID | REQUIRED assumption |
|---|---|
| A1 | 每个未丢失发送在 Δ 内到达 |
| A2 | 同一逻辑消息在每个方向连续丢失不超过 B 次 |
| A3 | 验证、持久化、资源检查和下一动作生成不超过 Π |
| A4 | 参与者时钟偏差不超过 ε |
| A5 | 重传间隔不大于已声明 ρ，且最多发送 B+1 次 |
| A6 | 从准入到 D，A1—A5 持续成立 |
| A7 | 任何节点恢复时间计入 Π，且副作用先持久化后响应 |
| A8 | 身份—公钥绑定可信，签名不可伪造，哈希抗碰撞，nonce 唯一 |
| A9 | R 是所涉资源的唯一可串行化分配入口 |
| A10 | 执行窗口内存在已知资源容量下界 C⁻r(t) |
| A11 | 暂态和已提交分配与其他协商隔离 |
| A12 | 成功租约覆盖完整执行窗口 |

### 5.2 Time Bound

实现 **MUST** 使用以下保守上界，或使用一个可证明不大于该值的本地上界：

```text
H = Bρ + Δ + Π + 2ε
Lcore = 2Rmax + 2
```

协商准入 **MUST** 验证：

```text
maxLogicalMessages >= Lcore
maxPhysicalTransmissions >= maxLogicalMessages * (B + 1)
t0 + maxLogicalMessages * H <= D
```

若为 STATUS_QUERY/STATUS_RESPONSE 预留恢复路径，每次恢复 **MUST** 额外保留 2 条逻辑消息、`2H` 时间和对应物理发送预算。

无法满足准入条件时，R **MUST NOT** 创建协商或资源预留，并 **MUST** 返回 `DEADLINE_UNSATISFIABLE` 或 `PROFILE_MISMATCH`。

### 5.3 Runtime Guards

以下条件是规范性前置条件：

```text
commitBy <= D - 2H
reservation.validUntil >= commitBy + H
latestResponderTerminateSend <= D - H
latestInitiatorAbortRequestSend <= D - 2H
```

参与者在每次状态迁移前 **MUST** 重新计算剩余关键路径。若剩余时间不足，COMMIT 前 **MUST** 进入终止路径；COMMIT 后 **MUST NOT** 回滚。

## 6. Wire Format

### 6.1 Media Type and Character Encoding

核心 JSON 表示的拟注册媒体类型为：

```text
application/rdinp+json;version=1.0
```

发送方 **MUST** 使用 UTF-8，且 **MUST NOT** 发送 BOM。对象成员名称区分大小写。接收方 **MUST** 拒绝重复 JSON 成员名、非有限数值、超出 IEEE 754 安全整数范围的整数以及 Schema 未允许的成员。

所有时间戳 **MUST** 使用 RFC 3339 UTC 形式并以大写 `Z` 结尾；小数秒精度 **MUST NOT** 高于毫秒。UUID **MUST** 使用小写、连字符分隔的规范文本形式。

### 6.2 Common Envelope

每条消息 **MUST** 包含下列成员：

```text
protocol, version, messageType, messageId, negotiationId, intentId,
sender, recipient, senderSequence, roundNumber, createdAt, expiresAt,
deadline, idempotencyKey, nonce, previousMessageDigest, payloadDigest,
signature, payload
```

`protocol` 必须为 `6G-RDINP`，`version` 必须为 `1.0`。未知主版本 **MUST** 被拒绝；同主版本未知可选扩展按第 16 节处理。

### 6.3 Identifiers

messageId、negotiationId、intentId、proposalId、reservationId、decisionId 和 certificateId **MUST** 是 UUID。一个 UUID **MUST NOT** 绑定到多个不同摘要对象。

idempotencyKey **MUST** 在 `(sender, negotiationId)` 范围唯一，并至少保持到 `deadline + 2ε`。

### 6.4 Sequence and Causal Digest

senderSequence 在每个 `(sender, negotiationId)` 内从 0 开始，对新逻辑消息严格递增。物理重传 **MUST NOT** 改变 senderSequence 或请求体。

初始 PROPOSE 的 previousMessageDigest **MUST** 为 null。状态改变消息的 previousMessageDigest **MUST** 引用产生该动作的已接受因果前序。STATUS 消息可以引用历史已知节点，但 **MUST NOT** 改变终局决定。

### 6.5 Payload Digest

payloadDigest 的计算步骤为：

1. 取 payload JSON 值；
2. 按 RFC 8785 JCS 规范化；
3. 对 UTF-8 字节计算 SHA-256；
4. 使用无填充 base64url 编码。

接收方 **MUST** 在执行任何副作用前重新计算并比较摘要。

### 6.6 Object Signature

版本 1.0 的对象签名 Profile 为 `JCS-JWS-AUTHENTICATED-V1`。nonce 是顶层信封成员，因此包含在签名覆盖范围内。

发送方 **MUST** 构造一个 detached JWS。受保护头至少包含：

```json
{
  "alg": "ES256 or EdDSA",
  "kid": "sender key identifier",
  "typ": "rdinp+jws",
  "cty": "application/rdinp+json",
  "rdinp-v": "1.0",
  "canon": "JCS",
  "crit": ["rdinp-v", "canon"]
}
```

设 `M` 为移除顶层 signature 后的完整消息，签名输入 **MUST** 为：

```text
BASE64URL(UTF8(JCS(protected-header))) || "." || BASE64URL(UTF8(JCS(M)))
```

消息中的 `signature.protected` 保存第一个 base64url 段，`signature.signature` 保存 JWS 签名段；payload 段不在对象中重复传输。接收方必须按相同算法重建签名输入。

签名 **MUST** 绑定发送方、接收方、全部 ID、序号、轮次、时间、幂等键、前序摘要和 payload。接收方 **MUST** 验证 kid 属于 sender.agentId 当前授权的密钥。

## 7. Intent and Resource Model

### 7.1 Intent

Intent **MUST** 包含 objective、executionWindow 和至少一个 hardConstraint。preferences 是 OPTIONAL，不参与资源安全性证明。

约束使用 resourceType、metric、operator、Quantity 和可选 window/location 表达。实现 **MUST** 维护单位注册表并验证单位可转换性。不能解释的硬约束 **MUST** 导致拒绝，不得忽略。

### 7.2 Proposal Immutability

Proposal 是不可变对象。相同 proposalId 不同 payloadDigest **MUST** 产生 VERSION_CONFLICT。I 每次采用新提议时 **MUST** 增加 roundNumber 与 intentVersion，并生成新 proposalId。

COUNTER 中的 suggestedProposal 是 R 的建议；只有 I 以新 PROPOSE 签名提交后，才成为可报价候选。

### 7.3 Resource Snapshot

R **MUST** 为 OFFER 生成版本化 ResourceSnapshot。快照必须包含 observedAt、validUntil、guaranteedUntil，以及 capacity、committed、tentative、guaranteedAvailable。

guaranteedAvailable **MUST** 是执行窗口容量下界扣除现有分配后的值，不得直接使用瞬时空闲量。

### 7.4 Reservation and Fencing

R **MUST** 以可串行化事务或等价原子操作执行容量检查和 TENTATIVE Reservation 创建。Reservation **MUST** 含不可复用 fencingToken。

合法状态迁移只有：

```text
TENTATIVE -> COMMITTED
TENTATIVE -> RELEASED
TENTATIVE -> EXPIRED
```

旧 resourceVersion、旧 fencingToken、过期 Reservation 或不匹配 proposalId 的 COMMIT **MUST NOT** 提交资源。

### 7.5 Feasibility Predicate

对每个资源 r 和执行窗口 W，R 只有在下式对所有 `t in W` 成立时才可以发送 OFFER：

```text
Committed_r(t) + Tentative_r(t) + allocation_r <= Cminus_r(t)
reservation.leaseValidUntil >= W.notAfter
```

若采用变化率界：

```text
Cminus_r(t) = observedCapacity_r
              - maxDecreaseRate_r * (t - observedAt)
              - safetyMargin_r
```

资源快照过期或谓词不成立时，R **MUST** 返回 COUNTER 或 TERMINATE，**MUST NOT** 发送 OFFER。

## 8. Message Types

版本 1.0 定义十种消息。方向是规范性要求。

| Type | Direction | Preconditions | Required effect |
|---|---|---|---|
| PROPOSE | I→R | 非终态；轮次和预算可用 | 保存不可变提议；评估或响应 |
| COUNTER | R→I | PROPOSE 不可直接接受；仍有轮次/时间 | 保存建议；不得创建预留 |
| OFFER | R→I | 提议可行；预留已原子创建 | 保存 TENTATIVE Reservation |
| COMMIT | I→R | OFFER 有效；时间守卫成立 | I 先持久化并进入 COMMITTING |
| COMMIT_ACK | R→I | COMMIT 全部绑定值有效 | 原子提交；返回 CommitCertificate |
| ABORT_REQUEST | I→R | I 尚未发送 COMMIT | 请求 R 终止；本身非终局 |
| TERMINATE | R→I | 尚无合法 COMMIT；终止决定已持久化 | 释放/到期处理；发送权威决定 |
| TERMINATE_ACK | I→R | 已验证 TERMINATE | 保存相同决定；无新副作用 |
| STATUS_QUERY | 任一方 | 有恢复预算 | 请求已持久化事实 |
| STATUS_RESPONSE | 任一方 | 收到查询 | 只返回快照/决定/证书 |

## 9. Normative State Machines

### 9.1 Initiator State Transition Table

| Current | Input/local event | Guard | Atomic action | Next |
|---|---|---|---|---|
| CREATED | submit initial intent | admission passes | persist PROPOSE; send | PROPOSED |
| PROPOSED/NEGOTIATING | COUNTER | signature/sequence valid; round remains | persist COUNTER | NEGOTIATING |
| NEGOTIATING | choose revision | time/round/budget remain | persist new PROPOSE; send | NEGOTIATING |
| PROPOSED/NEGOTIATING | OFFER | proposal/resource/lease/time valid | persist OFFER | RESERVED |
| RESERVED | choose commit | now ≤ commitBy and remaining path ≥2H | persist COMMIT before send | COMMITTING |
| COMMITTING | COMMIT_ACK | certificate and reservation valid | persist certificate | CONFIRMED |
| pre-COMMIT | local abort/insufficient time | abort request cutoff valid | persist ABORT_REQUEST; send | TERMINATING |
| nonterminal | TERMINATE | signed by R; decision consistent | persist decision; send ACK | REJECTED/ABORTED/EXPIRED |
| any | valid duplicate | same idempotencyKey and digest | replay cached result | unchanged |
| COMMITTING | timeout | recovery budget available | retransmit COMMIT or STATUS_QUERY | COMMITTING |
| COMMITTING | assumptions violated | detected bound violation | preserve commit record; alarm | RECOVERY_REQUIRED |

I **MUST NOT** transition from COMMITTING to any failure terminal state.

### 9.2 Responder State Transition Table

| Current | Input/local event | Guard | Atomic action | Next |
|---|---|---|---|---|
| CREATED | PROPOSE | admission and message valid | create negotiation; persist proposal | PROPOSED |
| PROPOSED/NEGOTIATING | PROPOSE | new valid round | persist proposal; evaluate | NEGOTIATING |
| PROPOSED/NEGOTIATING | evaluation needs revision | remaining budget valid | persist/send COUNTER | NEGOTIATING |
| PROPOSED/NEGOTIATING | evaluation feasible | feasibility predicate true | atomic reserve; persist/send OFFER | RESERVED |
| RESERVED | COMMIT | binding/time/fencing valid | atomic commit + unique decision + cached ACK | CONFIRMED |
| pre-COMMIT | ABORT_REQUEST | no accepted COMMIT | release; persist ABORTED; send TERMINATE | ABORTED |
| pre-COMMIT | infeasible/limit/cutoff | no accepted COMMIT | release; persist decision; send TERMINATE | REJECTED/EXPIRED |
| CONFIRMED | duplicate COMMIT | digest matches first COMMIT | replay identical semantic ACK/certificate | CONFIRMED |
| terminal | conflicting mutation | any | reject; preserve first decision; audit | unchanged |
| any | STATUS_QUERY | authorized | return persisted snapshot only | unchanged |

R **MUST** enforce a unique constraint equivalent to `(negotiationId -> decisionDigest)`.

### 9.3 Global State Diagram

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> PROPOSED: PROPOSE
    PROPOSED --> NEGOTIATING: COUNTER
    NEGOTIATING --> NEGOTIATING: PROPOSE / COUNTER
    PROPOSED --> RESERVED: OFFER after atomic reservation
    NEGOTIATING --> RESERVED: OFFER after atomic reservation
    RESERVED --> COMMITTING: COMMIT persisted and sent
    COMMITTING --> CONFIRMED: atomic commit + COMMIT_ACK
    CREATED --> TERMINATING: admission failure
    PROPOSED --> TERMINATING: reject / abort / cutoff
    NEGOTIATING --> TERMINATING: limit / abort / cutoff
    RESERVED --> TERMINATING: pre-COMMIT abort / expiry
    TERMINATING --> REJECTED: TERMINATE
    TERMINATING --> ABORTED: TERMINATE
    TERMINATING --> EXPIRED: TERMINATE
    CONFIRMED --> [*]
    REJECTED --> [*]
    ABORTED --> [*]
    EXPIRED --> [*]
```

## 10. Protocol Procedures

### 10.1 Negotiation Creation

I 选择 negotiationId 和 intentId，构造初始 PROPOSE，验证本地准入预算，先持久化再发送。R 按第 13.2 节顺序验证。准入失败时，R 不得创建预留，并应产生可认证的 TERMINATE，或在尚未形成可信协商上下文时返回接口错误。

### 10.2 Counter-Proposal

R 可以发送 COUNTER 指出不可接受约束和建议替代值。COUNTER 与它所响应的 PROPOSE 使用同一 roundNumber。I 的新 PROPOSE 使用下一 roundNumber。达到 Rmax 后不得继续 COUNTER。

### 10.3 Offer and Reservation

R 必须先完成原子预留和日志持久化，再发送 OFFER。OFFER 必须绑定 acceptedProposalId、intentDigest、resourceVersion、reservationId、fencingToken、validUntil、leaseValidUntil 和 commitBy。

I 必须重新计算 H 和剩余关键路径。任何绑定值不匹配或时间不足时，I 不得发送 COMMIT。

### 10.4 Commit

I 在发送 COMMIT 前必须将其作为不可逆本地决定持久化。COMMIT 必须引用 OFFER 的 messageId 与 digest，并重复全部资源绑定值。

R 接收合法 COMMIT 后，必须在一个原子边界中：

1. 验证唯一终局决定尚不存在；
2. 验证 Reservation 为 TENTATIVE 且未过期；
3. 验证 proposal、resourceVersion 和 fencingToken；
4. 将 Reservation 置为 COMMITTED；
5. 写入唯一 decisionDigest；
6. 生成并持久化 COMMIT_ACK 与 CommitCertificate；
7. 在持久化成功后发送响应。

任一步失败不得部分提交。

### 10.5 Commit Certificate

CommitCertificate 必须绑定：

```text
negotiationId, intentId, proposalId, reservationId, resourceVersion,
intentDigest, offerDigest, commitDigest, decisionDigest, issuedAt
```

证书必须恰好包含 I 的 COMMIT 证明和 R 的决定证明。验证者必须检查两个签名来自协商绑定参与者、摘要链一致、Reservation 为 COMMITTED、租约覆盖执行窗口。

### 10.6 Termination

I 只能在发送 COMMIT 前请求中止。R 在处理 ABORT_REQUEST 或其他失败时，必须先释放/到期处理暂态资源并持久化唯一 TerminalDecision，再发送 TERMINATE。

TerminalDecision 必须包含 decisionId、outcome、reasonCode、decisionDigest、decidedBy、decidedAt 和 resourceDisposition。decidedBy 必须是 R。

I 验证 TERMINATE 后保存同一决定并发送 TERMINATE_ACK。ACK 丢失不改变决定；R 对重复 ABORT_REQUEST 或 ACK 只能重放已持久化事实。

## 11. Reliability and Recovery

### 11.1 Retransmission

发送方在未观察到下一阶段动作时按 ρ 重发同一逻辑消息，最多 B 次。HTTP 请求体必须字节等价；仅 RDINP-Delivery-Attempt 头可从 0 递增。

### 11.2 Idempotency Processing Order

接收方必须按以下顺序处理：

1. 大小和媒体类型；
2. JSON 语法、重复键和 Schema；
3. 通道身份和授权；
4. createdAt、expiresAt、deadline；
5. payloadDigest 与对象签名；
6. 幂等记录；
7. senderSequence、前序摘要和状态迁移；
8. 原子持久化副作用与缓存响应；
9. 发送响应。

相同幂等键和摘要必须返回缓存结果；相同键不同摘要必须返回 VERSION_CONFLICT。

### 11.3 Out-of-Order Messages

改变状态的消息若不延续当前主链，不得执行副作用。实现可以在有界缓冲区暂存，或返回 SEQUENCE_GAP。缓冲和恢复消耗声明的时间与消息预算。

### 11.4 Recovery

STATUS_RESPONSE 和 HTTP Snapshot 只能报告已持久化状态。CONFIRMED 快照必须带 CommitCertificate；失败终态必须带 TerminalDecision。

事件流是非权威优化。客户端不得仅凭事件流消息确认或终止。

### 11.5 Assumption Violation

若 COMMITTING 后检测到 A1—A12 违反，参与者进入 RECOVERY_REQUIRED，保留已持久化 COMMIT/资源决定并持续对账。它不得转为 REJECTED 或 EXPIRED。此时有界终止保证不再成立，但唯一提交安全性必须继续保持。

## 12. HTTP Binding

HTTP 绑定由 [openapi.yaml](./openapi.yaml) 规范性定义。

| Operation | Method and path |
|---|---|
| Static protocol profile | GET `/.well-known/rdinp` |
| Create negotiation | POST `/negotiations` |
| Submit protocol message | POST `/negotiations/{negotiationId}/messages` |
| Get persisted snapshot | GET `/negotiations/{negotiationId}` |
| Optional SSE events | GET `/negotiations/{negotiationId}/events` |

核心绑定必须使用 HTTP/2 或 HTTP/3 和 TLS 1.3 或等价安全通道。除公开 Profile 外，端点必须认证参与者。mTLS 是必选实现方案；部署可以协商额外认证方案。

Idempotency-Key 头必须等于签名正文中的 idempotencyKey。路径 negotiationId 必须等于签名正文值。RDINP-Delivery-Attempt 不进入对象签名，但必须受 TLS/QUIC 完整性保护。

HTTP 2xx 只表示接口层接受或持久化，不表示协商成功。只有 CommitCertificate 表示成功，只有 TerminalDecision 表示协议失败终局。

## 13. Error Handling

接口错误使用 Problem Details 兼容 ErrorResponse。协议错误码在 [REGISTRIES.md](./REGISTRIES.md) 注册。

HTTP 到协议错误的规范映射：

| HTTP | Class | Representative codes |
|---|---|---|
| 400 | malformed or path/body mismatch | INVALID_MESSAGE |
| 401 | transport authentication | AUTHENTICATION_FAILED |
| 403 | authorization/role | AUTHORIZATION_FAILED |
| 409 | idempotency/version/decision conflict | VERSION_CONFLICT, COMMIT_CONFLICT |
| 410 | mutation after terminal state | INVALID_MESSAGE |
| 412 | resource/time precondition | RESOURCE_STATE_STALE, RESERVATION_EXPIRED |
| 413 | message size | MESSAGE_BUDGET_EXCEEDED |
| 422 | semantic infeasibility | RESOURCE_INFEASIBLE, DEADLINE_UNSATISFIABLE |
| 429 | round/message/transmission budget | ROUND_LIMIT_EXCEEDED, MESSAGE_BUDGET_EXCEEDED |
| 503 | guarantee unavailable | PROFILE_MISMATCH, NETWORK_ASSUMPTION_VIOLATED |

只要可信协商上下文已经建立且仍处于稳定期，HTTP 业务错误不得替代 R 的签名 TERMINATE。

## 14. Compatibility Encapsulation

### 14.1 A2A

A2A Agent Card 可以声明扩展 `urn:rdinp:extension:1.0`。RDINP 消息放入结构化 Part，媒体类型为 `application/rdinp+json;version=1.0`。外层 Task 只作容器；成功 Artifact 必须包含 CommitCertificate。

### 14.2 ACP

ACP MessagePart.content 可以承载 RDINP JSON，content_type 使用 RDINP 媒体类型。Run/Session 不替代 RDINP 状态机。ACP Run completed 只有在输出含有效证书时才映射 CONFIRMED。

### 14.3 ADP

ADP negotiate 可封装 PROPOSE/COUNTER/OFFER。ADP Transaction 只有在 RDINP COMMIT_ACK 后才可以进入资源已接受语义。ADP accepted 本身不能证明资源提交。

## 15. Version Negotiation

静态 Profile 端点公布支持版本、绑定、安全 Profile、资源类型和上限。I 在创建协商前应检查 Profile。

版本字符串采用 `major.minor`：

- major 不同表示线协议不兼容，必须拒绝；
- minor 变更只能增加可忽略的可选字段或可选能力；
- 新的必需消息类型、状态、签名算法或终局语义必须增加 major；
- 发送方不得发送对方未声明支持的必需扩展。

## 16. Extensibility

扩展由稳定 URI 标识，并声明 `critical` 布尔值。版本 1.0 核心 Schema 默认拒绝未知成员；扩展数据只能位于明确的 applicationContext、event data 或后续注册的 extension 容器中。

接收方不理解 critical 扩展时必须以 PROFILE_MISMATCH 拒绝。不理解非 critical 扩展时可以忽略，但不得改变核心摘要、状态、资源或决定语义。

## 17. Security Considerations

### 17.1 Threat Model

网络攻击者可以观察、延迟、丢弃、重复、乱序和修改报文，但不能破解合规密码原语。持有合法参与者密钥的拜占庭行为不由版本 1.0 解决。

### 17.2 Authentication and Authorization

通道身份必须绑定 agentId。授权决定必须至少绑定角色、negotiationId、资源域和消息类型。禁止仅凭源 IP 或可修改的正文角色授权。

### 17.3 Replay and Cross-Context Substitution

签名覆盖全部上下文。接收方必须验证 nonce、序号、幂等键、expiresAt、deadline、参与者和资源版本。重放缓存至少保留到 `D+2ε`。

### 17.4 Key Rotation

验签记录必须保存 alg、kid 和验证时间。撤销策略必须明确未提交协商和历史证书的处理。实现不得静默替换已发布证书的签名。

### 17.5 Denial of Service

在昂贵验签或资源求解前，应先执行大小、媒体类型和基本语法限制。速率限制不得破坏已准入协商的确定性预算；资源必须为已准入会话隔离。

## 18. Privacy Considerations

意图可能泄露位置、业务优先级、算力需求、网络拓扑或能量状态。实现应最小化 applicationContext，日志默认只保存摘要和必要审计元数据。Profile 不应暴露实时资源余量；实时信息只在已认证协商中发送。

资源快照的精度应限制在完成可行性证明所需范围。跨域传输必须遵守数据最小化、保留期限和访问控制策略。

## 19. Operational and Manageability Considerations

实现必须暴露以下可观测指标，但不得把它们当作协议决定：

- 协商总数及各终态数；
- 每次协商逻辑消息、物理发送和轮次数；
- deadline 余量、H 估计值和假设违反次数；
- 暂态预留数量、冲突数、到期数和提交数；
- 幂等命中、序号缺口、签名失败和重放检测数；
- RECOVERY_REQUIRED 数量与持续时间。

时钟同步、密钥状态、资源账本健康和网络边界估计必须纳入运行前检查。

## 20. IANA Considerations

如果本草案进入正式标准流程，应请求：

1. 注册媒体类型 `application/rdinp+json`；
2. 注册 Well-Known URI 后缀 `rdinp`；
3. 建立 RDINP Message Type、Error Code、Resource Type、Security Profile 和 Extension URI 注册表；
4. 明确专家评审或 Standards Action 的分配策略。

本草案发布阶段的名称和 URI 均为临时使用，不代表 IANA 已完成注册。详细模板见 [REGISTRIES.md](./REGISTRIES.md)。

## 21. Formal Properties

### 21.1 Authenticated Safety

在密码与信任假设成立时，攻击者不能使诚实参与者将伪造、篡改、过期、跨协商搬移或已处理消息接受为新的有副作用消息，除非签名、哈希或 nonce 假设失效。

### 21.2 Agreement

每个 negotiationId 至多存在一个权威 decisionDigest。若任一诚实参与者确认 CommitCertificate，则另一方只能确认相同 proposalId、reservationId、resourceVersion 和 decisionDigest；失败时双方保存 R 签发的同一 TerminalDecision。成功和失败互斥。

### 21.3 Bounded Termination

若 A1—A12、准入不等式和运行时守卫成立，I 与 R 在 D 前进入 CONFIRMED 或同一失败终态。非终态不会无限持续。

### 21.4 Resource Feasibility

若资源账本可串行化且容量下界有效，则任何 CommitCertificate 中的分配满足全部硬约束，且所有已提交与暂态分配之和不超过资源保证容量下界。

## 22. Conformance

一致性测试必须使用 [CONFORMANCE.md](./CONFORMANCE.md) 中的基础套件。实现声明必须列出：角色、绑定、协议版本、安全 Profile、资源类型、maxRounds、maxMessageBytes、可保证 B/Δ/Π/ε 上界和未实现的可选能力。

实现必须通过所有适用的 MUST 测试，且不得出现：

- 两个不同提交证书；
- 成功和失败终态并存；
- COMMIT 后回滚；
- 相同幂等键重复副作用；
- 超售或租约不覆盖执行窗口；
- 假设成立时超过 deadline。

## 23. References

### 23.1 Normative References

- RFC 2119, Key words for use in RFCs to Indicate Requirement Levels
- RFC 8174, Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words
- RFC 3339, Date and Time on the Internet
- RFC 7515, JSON Web Signature
- RFC 8785, JSON Canonicalization Scheme
- RFC 9110, HTTP Semantics
- RFC 8446, TLS 1.3
- JSON Schema Draft 2020-12
- OpenAPI Specification 3.1.1

### 23.2 Informative References

- A2A Protocol Specification v1.0
- ACP OpenAPI Specification 0.2.0
- ADP v2 Formal Specification
- Deterministic Networking Architecture and Network Calculus literature
- Partial synchrony, leases, distributed transaction and formal verification literature

## Appendix A. Minimal Successful Exchange

```text
I -> R: PROPOSE(round=1, proposal=p1)
R -> I: OFFER(p1, reservation=x, resourceVersion=v, commitBy=t)
I -> R: COMMIT(p1, reservation=x, fencingToken=f)
R -> I: COMMIT_ACK(certificate=c, reservation.status=COMMITTED)
```

任一物理报文可以在不超过 B 次连续丢失后重传；重传不产生新逻辑消息。

## Appendix B. Minimal Failure Exchange

```text
I -> R: PROPOSE(round=1, proposal=p1)
R -> I: TERMINATE(outcome=REJECTED, reason=RESOURCE_INFEASIBLE)
I -> R: TERMINATE_ACK(decisionDigest=d)
```

R 在发送 TERMINATE 前必须完成所有暂态资源处置。

## Appendix C. Changes from Research Specification 0.2

- 明确区分 draft 修订号与线协议版本；
- 增加 BCP 14 规范关键词；
- 固定 UTF-8、重复键、时间戳、UUID 和 JCS/JWS 线格式；
- 增加角色一致性 Profile 和规范性状态转移表；
- 规定错误、消息、资源、安全和扩展注册表；
- 增加版本协商、隐私、运维、DoS 和 IANA 考量；
- 将媒体类型改为拟注册 `application/rdinp+json`；
- 将重传头改为 `RDINP-Delivery-Attempt`；
- 将 Schema/OpenAPI 作为规范性机器附件。
