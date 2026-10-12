# 第5天成果：JSON Schema 审计与样例 V0.2

**课题：** 面向 6G 智能体网络的意图协商协议与机制设计  
**日期：** 2026-09-08  
**审计对象：** V0.1 Schema、PROPOSE 示例、第2—4天冻结的消息/状态/时间规则  
**状态：** V0.2 结构合同与Schema一致性测试已完成

## 1. 本日交付

| 文件 | 用途 |
|---|---|
| `6G-RDINP_V0.2.schema.json` | 十类消息的 JSON Schema Draft 2020-12 结构合同 |
| `6G-RDINP_V0.2.valid-examples.json` | 12个结构合法样例；ABORT、EXPIRE分别含REQUEST和DECISION |
| `6G-RDINP_V0.2.invalid-cases.json` | 45个可复现负例定义，其中32个Schema负例、13个语义负例 |
| `验证RDINP_V0.2_Schema样例.ps1` | 自动应用负例变异并核对实际/预期Schema结果 |
| `语义约束清单_V0.2.csv` | 44条不能只依靠Schema完成的运行时约束 |

## 2. 验证结果

在本机使用 PowerShell `Test-Json -SchemaFile` 执行结构验证：

```text
结构合法消息样例                    12 / 12 PASS
预期被Schema拒绝的结构负例          32 / 32 PASS
预期通过Schema、交给语义层拒绝的负例 13 / 13 PASS
Schema预期不一致                     0
```

12个正例覆盖：

```text
PROPOSE
COUNTER
OFFER
COMMIT
COMMIT_ACK
REJECT
ABORT/REQUEST
ABORT/DECISION
EXPIRE/REQUEST
EXPIRE/DECISION
STATUS_QUERY
STATUS_REPLY
```

这里的“结构合法”表示消息满足JSON Schema。示例中的摘要和签名值是格式正确的测试占位符，不应被当作密码学测试向量。真正的JCS摘要、JWS签名和独立实现互验将在接口与安全测试阶段生成。

复验命令：

```powershell
& '.\outputs\验证RDINP_V0.2_Schema样例.ps1'
```

## 3. V0.1 到 V0.2 的主要变化

| 维度 | V0.1 | V0.2决定 |
|---|---|---|
| 版本 | `0.1` | `0.2`，V0.1文件保持不变用于追溯 |
| 消息方向 | 文本描述，Schema没有强制 | 每种消息强制INITIATOR/RESPONDER方向 |
| ABORT/EXPIRE | 请求和决定共用一套决定字段 | 用 `mode: REQUEST/DECISION` 形成互斥结构 |
| REJECT | I也可发“拒绝请求” | 只允许R→I权威决定 |
| COUNTER | 携带名为`proposal`的完整候选 | 携带无proposalId/version的`suggestedProposal` |
| 轮次 | `roundNumber≥0` | `roundNumber≥1`；最终轮禁止COUNTER由语义层检查 |
| 前序引用 | `previousMessageDigest`语义不清 | 改为因果引用`causedByMessageDigest` |
| 时间字段 | `sentAt/deadline/expiresAt` | `sentAt/deadline/actionableUntil`，证据另有`evidenceValidUntil` |
| 网络Profile | 一个对称的Δ/B/ρ/Π | I→R和R→I两组DirectionalNetworkBound |
| 恢复预算 | STATUS消耗预算但没有显式Qmax | 增加`maxRecoveryExchanges` |
| 物理发送预算 | 只有总预算 | 增加I→R、R→I和总预算 |
| OFFER预留 | Reservation可取任意状态 | Schema强制`TENTATIVE` |
| COMMIT_ACK预留 | Reservation可取任意状态 | Schema强制`COMMITTED` |
| ACK绑定 | `ackFor`可选 | COMMIT_ACK和STATUS_REPLY必须包含 |
| 失败负载 | 三类消息重复字段 | 复用结构化`FailureDecision`并固定outcome |
| STATUS_REPLY | 状态和证据组合较松 | CONFIRMED必须带证书/COMMITTED预留；失败状态必须带FailureDecision |
| 签名 | JCS/JWS描述，但缺少版本化范围 | 增加固定`scope=RDINP-LOGICAL-MESSAGE-V0.2` |

## 4. Schema 当前能够保证什么

### 4.1 互斥消息联合类型

顶层使用 `oneOf` 枚举十个消息类型；`messageType` 与 payload 结构必须匹配。例如：

- `messageType=OFFER` 不能携带 CommitPayload；
- `ABORT/REQUEST` 不能夹带 decision；
- `ABORT/DECISION` 不能由 INITIATOR 发送；
- `EXPIRE/DECISION` 的 outcome 只能是 EXPIRED。

### 4.2 角色和方向

Schema已强制：

```text
I→R: PROPOSE, COMMIT, ABORT/REQUEST, EXPIRE/REQUEST, STATUS_QUERY
R→I: COUNTER, OFFER, COMMIT_ACK, REJECT,
     ABORT/DECISION, EXPIRE/DECISION, STATUS_REPLY
```

这消除了V0.1中“由谁发送”和“谁有权形成失败终局”的结构歧义。

### 4.3 副作用相关结构

- OFFER只能包含`status=TENTATIVE`的Reservation；
- COMMIT_ACK只能包含`status=COMMITTED`的Reservation；
- 失败决定必须说明资源处置和释放的reservationId；
- COMMIT_ACK必须携带ackFor、commitMessageId和CommitCertificate；
- 响应请求的ABORT/EXPIRE决定必须带ackFor；R主动决定可没有requestId和ackFor。

### 4.4 严格字段集

核心对象使用`additionalProperties:false`，最终消息使用`unevaluatedProperties:false`。因此拼写错误、私自夹带字段和版本间字段混用会在结构层被拒绝。

## 5. Schema不能单独保证什么

JSON Schema适合检查“这个对象长什么样”，不适合证明“它在当前执行中是否正确”。以下内容必须由语义验证器、状态机、资源账本或密码模块完成：

| 类别 | Schema无法完成的判断 | 所需上下文 |
|---|---|---|
| 时间顺序 | `sentAt≤actionableUntil≤deadline`、commitBy和预留区间公式 | 时钟、网络Profile、关联OFFER |
| 摘要 | payloadDigest是否真等于payload的JCS SHA-256 | 规范化与哈希实现 |
| 签名 | 签名值是否正确、kid是否可信、nonce是否重复 | 公钥、信任库、nonce缓存 |
| 因果关系 | causedBy是否确实引用合法前驱 | 持久化消息轨迹 |
| 状态合法性 | 当前状态能否接收该消息 | 第3天状态转移矩阵 |
| 轮次 | 新proposal是否严格加1、最后一轮是否COUNTER | 初始预算与历史提议 |
| 消息预算 | 声明值是否满足第4天公式、实际使用是否超限 | NetworkProfile与运行计数器 |
| 幂等 | 同一幂等键是否绑定了另一份负载 | 持久化幂等缓存 |
| 资源可行性 | 是否满足硬约束、容量下界和不超售 | Proposal、快照、原子账本 |
| COMMIT绑定 | 是否接受了当前OFFER、预留是否仍有效 | Proposal/OFFER/Reservation存储 |
| 证书一致性 | 两个角色是否各出现一次、摘要是否全部一致 | 参与者记录和完整轨迹 |
| 终局唯一性 | 是否已经存在另一个成功或失败决定 | 唯一终局数据库约束 |
| 状态回复 | 回复是否只重放事实、序号是否单调 | R持久化状态与I本地状态 |

完整的44条规则及其执行位置见`语义约束清单_V0.2.csv`。

## 6. 负例设计

### 6.1 Schema负例：应该在解析层拒绝

32个结构负例覆盖：

- 必需字段缺失；
- 错误角色和消息方向；
- ABORT/EXPIRE模式与负载混用；
- COUNTER私自携带proposalId；
- OFFER带COMMITTED预留；
- ACK带TENTATIVE预留；
- REJECT/ABORT/EXPIRE outcome错误；
- ACK或终局证据缺少必要绑定字段；
- STATUS_REPLY处于CONFIRMED却没有证书。

### 6.2 语义负例：故意通过Schema

13个语义负例覆盖：

- 声明的逻辑/物理预算小于理论下界；
- 在最后一轮发送COUNTER；
- actionableUntil或triggeredAt越过deadline；
- COMMIT晚于关联OFFER的commitBy；
- 在错误接收状态发送COMMIT；
- CommitCertificate出现两个相同角色；
- decidedBy不是资源方；
- 状态查询预算耗尽后继续查询；
- STATUS_REPLY序号倒退；
- payloadDigest和causedBy摘要格式正确但内容错误。

这组负例非常重要：如果只运行Schema测试，它们会被错误地认为合法。后续语义验证器必须把13个全部拒绝。

## 7. 签名投影冻结

V0.2建议采用以下确定输入，避免不同实现对“签哪些字段”理解不同：

```text
PayloadBytes = JCS(payload)
payloadDigest = hex(SHA-256(PayloadBytes))

LogicalMessage = envelope removing:
  - signature
  - transmissionAttempt

SigningInput = UTF8(JCS(LogicalMessage))
LogicalMessageDigest = hex(SHA-256(SigningInput))
signature.value = Sign(alg, privateKey, SigningInput)
```

`causedByMessageDigest`引用前驱的`LogicalMessageDigest`，不是前驱的payloadDigest。`transmissionAttempt`必须由TLS、QUIC或自定义绑定完整性机制保护。

正式测试向量必须包含：

1. 原始JSON；
2. JCS后的精确UTF-8字节或十六进制；
3. payloadDigest和LogicalMessageDigest；
4. 公钥、kid、签名值；
5. 修改roundNumber、deadline、角色、resourceVersion后的验签失败样例。

## 8. Schema与实现的校验流水线

```text
JSON parse
  ↓
Draft 2020-12 Schema
  ↓
协议版本与角色绑定
  ↓
JCS摘要和对象签名
  ↓
nonce/sequence/idempotency
  ↓
时间、轮次和消息预算
  ↓
局部状态转移矩阵
  ↓
资源账本与唯一终局事务
```

只有前面所有层都通过，消息才可以触发资源或协议状态副作用。未认证消息不能通过构造非法输入迫使R释放预留或形成REJECT。

## 9. 仍未完成的部分

以下内容有意留到后续步骤，不伪装为已经完成：

- 当前正例的摘要和签名是格式占位符，不是密码学有效向量；
- 13个语义负例尚未由可执行语义验证器自动拒绝；
- Schema尚未生成Proto/OpenAPI和A2A Extension映射；
- V0.1协议正文尚未整体重构为V0.2；
- 尚未针对两个独立实现执行互操作测试。

## 10. V0.2 Schema使用原则

1. `6G-RDINP_V0.1.schema.json`保持不变，不进行覆盖式修改；
2. 所有新实现以V0.2 Schema为结构基线；
3. Schema通过只是处理前提，不是协议接受结论；
4. 任何Schema无法表达的MUST，都必须在`语义约束清单_V0.2.csv`有规则编号；
5. 每条语义规则最终必须关联正例、负例和自动测试；
6. 接口生成前必须决定JSON Schema还是Proto作为唯一权威数据源，避免双向手工维护。

## 11. 第5天验收

- 十类消息和两个双模式消息已经形成互斥Schema；
- 消息方向、请求/决定、预留状态、ACK和终局证据已在结构层收紧；
- 12个结构正例全部通过；
- 32个结构负例全部被Schema拒绝；
- 13个语义负例证明了Schema边界；
- 验证脚本可重复运行且当前不一致数为0；
- 下一步应建立TLA+最小模型，先验证唯一提交、终局互斥和资源不超售，再回写协议V0.2正文。

