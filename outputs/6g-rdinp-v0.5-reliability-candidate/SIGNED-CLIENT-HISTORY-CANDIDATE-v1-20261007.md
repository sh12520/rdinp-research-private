# 签名客户端前缀与所给请求历史关联 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。本入口将
[签名前缀模型](SIGNED-CLIENT-PREFIX-CANDIDATE-v1-20261007.md)连接到每阶段
调用方提供的请求原字节序列，不改变[既有线缆合同](NEGOTIATION-WIRE-INTERFACE.md)、
生产 Schema/枚举或旧审计器。这里只检查输入内部的一致性，**不证明历史来自
实际完整捕获、不证明发送顺序或响应到达**。

## 七参数接口

Python `signed_client_history_v1.audit_signed_client_history_bytes` 与独立 Node
`signed_client_history_node_v1.auditSignedClientHistory`：

```text
plan bytes, ordered selected phase pairs, per-phase request histories,
caller key-roster bytes, expected negotiation id, initiator id, responder id
```

前缀、计划、身份、roster 的输入合同继承前缀模型：0–4 个选中阶段、只有
末尾响应可为 None/null、两种 ES256 承载、integer/scalar-Unicode JCS、调用方
public SPKI P-256 的精确 agentId/role/kid/alg/format 绑定。Python 使用 list/
tuple 与 bytes，Node 使用 Array 与 Buffer。不会接受调用方给出的 `valid=true`
对象代替实际原字节。

`histories` 与 `pairs` 恰好等长，每项是非空请求原字节列表。空前缀只能与空
histories 对应，仍须验证计划和 roster；允许合法但未被使用的未来 key 项。
每份请求上限 2 MiB，每阶段列表预限制 289 项，总历史按**每个条目**累计上限
16 MiB；随后应用计划的更小 `maxAttempts`。这些是本地工具输入上限，不是
协议 MTU、网络界、资源运行域或允许运行资格。重复原字节也计入总字节上限。

Python 十二/Node 十一个直接依赖 pin，包含既有前缀入口的确切源码。前缀
入口检查计划/roster，继而每条历史请求重新经过已签名请求入口；Node 使用
精确 pinned Schema 的固定闭合模板，不声称通用 Schema 引擎或形式等价。
依赖 pin 不证明加载模块、进程、构建来源或运行域资格。

## 历史与选中消息的绑定规则

每阶段分别检查：

1. 选中请求的**完全相同原字节**须存在于本阶段历史；相同签名逻辑对象但
   不同 JSON 排版的条目不能替代它。末尾无响应的选中请求必须是本阶段
   最后一个所给条目；这沿用既有待确认请求关联规则，不是时钟裁决。
2. 所给条目数不得超过该阶段 `maxAttempts`。相同 attempt 的重复条目也
   消耗一份请求数据报预算，不能仅计 distinctAttempts 后声称 `2ΣA_i`。
3. 首次出现的 attempt 必须从 1 连续递增，出现顺序不得回退。同一 attempt
   再次出现必须逐字节相同；不同 attempt 必须有不同 messageId、nonce、
   signature value。每个原字节条目均重新验签，包含字节相同的重复项。
4. 每条请求须符合该**模型预期**的 family/phase、绑定计划上限及双方身份。
   其全部稳定业务字段须与选中请求相同。借由已验证前缀，这也把非选中
   COMMIT 绑定到两次确认的同一个 OFFER，并约束跨阶段意图/Profile/操作身份。
5. 不同请求 attempt 与各选中响应之间，跨全部阶段不得复用 messageId/nonce。
   同一 attempt 的原字节重复只在唯一性集合中登记一次，但每次都计费。
   响应已由前缀入口验签；本接口未接收非选中响应历史，不能宣称覆盖了它们。

允许有完整响应的选中消息引用较早 attempt，同时历史包含后续非选中请求；
仅凭无时钟序列不能断言它们发生在响应收到前或后。末尾无响应请求使用上面
明确的 final-occurrence 约束。遗漏捕获、顺序伪造、未到达请求/响应、额外的
实际发送、传输重发/分片等都不由这个输入序列自动发现。

若另一格式/密钥的非选中请求与 roster 精确匹配且验签通过，入口只证明它
符合所给公钥输入；`senderKeyOwnershipAuthenticated` 与
`keyValidityAndRevocationVerified` 仍 false，不批准密钥轮换或可信来源。

## 输出、局部失败与终态范围

`prefixAudit` 是选中前缀的**嵌套诊断**。它可以 valid=true 且导出本地候选，
而外层历史关联因非选中请求失败而 valid=false。不能以嵌套成功替代外层门禁。
外层仅在全部所给历史检查通过时设置：

- `suppliedHistoryBindingVerified=true`、所给消息 ID/nonce 唯一性通过；
- 非空历史的 `suppliedHistoryRequestsSignatureVerified=true`；空历史不称已验签；
- `localPrefixCandidateTerminal` 和 `localCandidateTerminalDerived` 从前缀导出。

失败时外层 candidate 恒为 null、localCandidateTerminalDerived=false；已经完成
的 `historyChecks` 和计数仅是诊断快照。各阶段 summary 包含原字节条目数、
distinctAttempts、重复条目数、selectedAttempt、每 attempt SHA-256 和有序
occurrence SHA-256；它们是所给输入的摘要，不是捕获证明。

INTENT/COMMIT 回复冲突与 COMMIT_NOT_APPLIED 仍只导出 RECOVERY_REQUIRED
候选，不成为 RESOURCE_REJECTED 或准时完成。只收到首决定/首提交回执或
末尾响应缺失时也不产生已知终态，不引入超时、原计划延长或新在线恢复阶段。

`remoteResourceOutcome` 恒 UNKNOWN。22 项来源/身份/发送/路由/时间/资源/
出版/跨主机资格仍 false，尤其 `requestAttemptHistoryVerified` 指**真实历史资格**，
不同于 `suppliedHistoryBindingVerified` 的局部输入关系。签名不证明 createdAt/
epoch/资源陈述的真实性；没有 PCAP、真实客户端、持久 nonce、资源效果或时钟。

## 验证与剩余要求

[本地报告](signed-client-history-test-report-v1-20261007.json)记录最终专项、
Python/Node 负例一致性、pin 变更哨兵、完整目录回归与历史证据保持。
[索引 v7](PROTOCOL-CONFORMANCE-INDEX-v7-20261007.md)是导航增量，不覆盖旧版本。

后续可在版本化本地合同中连接**所有**所给到达请求与逐次响应，再与已有
资源账本/trace 关联，区分响应计数、资源幂等和有效签名三层。调用方提供
drop/arrival 标签不自动是真实丢包证据。`A=(Bq+1)(Br+1)` 和 `2ΣA_i` 仍需
真实合法操作/阶段/方向流、一到达请求一及时响应及硬界资格；Day60 的单向
初始丢包证据不能外推双向连续丢包。D1–D11、时间合同前像、过期 INTENT、
在线冲突错误、信任/nonce、真实 D/Rmax 与正式跨主机证据的待决分支继续停止。
最终目标未完成，不把这一纯输入关联层当作最终发布协议。
