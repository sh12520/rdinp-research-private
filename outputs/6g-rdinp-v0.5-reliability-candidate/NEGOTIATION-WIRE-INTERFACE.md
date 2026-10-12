# RDINP V0.5 候选消息与接口约束

状态：**未冻结、未完成跨主机/无线资格验证**。本文只定义已知对端之间的意图协商消息；动态发现不是本阶段范围。`negotiation-message.schema.json` 是封闭结构约束，不能代替签名验真、资源状态查询或时延证明。

## 协商序列和标识

一个成功提交的协商依次执行 `INTENT_INITIAL`、`INTENT_REPLAY`、`COMMIT_INITIAL`、`COMMIT_REPLAY`。同一阶段内，发起者以 `messageAttempt=1..A` 发出请求；响应者在响应中填写 `responseToAttempt` 和 `requestPayloadSha256 = SHA-256(JCS(完整已签名请求逻辑对象))`。哈希输入**包括 `signature` 对象**，但不依赖 HTTP JSON 排版或紧凑 CBOR 承载字节。收到结构正确但不能匹配已发送请求的响应，必须丢弃，不得推进阶段。若需证明实际线缆字节，必须在 PCAP/承载证据中另外记录 wire SHA-256；不得把逻辑消息哈希冒称线缆哈希。资源拒绝在两次相符的 INTENT 决定后终止，不发送 COMMIT。每阶段最大尝试数来自已绑定的 phase plan，Schema 中的 289 仅是全局上限，不能替代该计划的更小限额。

`negotiationId` 标识整体协商，`intentId` 标识同一资源意图。`requestId`、`operationId` 在同一逻辑 INTENT 的 INITIAL/REPLAY 间保持相同；COMMIT 使用另一对标识，其 INITIAL/REPLAY 也保持相同。`phaseId` 和 `messageAttempt` 区分实际发送。所有消息都绑定同一 `compositionProfileDigest` 和 `phasePlanSha256`。`messageId` 标识一条具体签名消息；同一尝试的逐字节重发必须保留完全相同的已签名字节与 `messageId`，新尝试必须有新的 `messageId`、`nonce` 和签名。

候选资源账本现持久约束同一 attempt 的完整已签名 JCS 逻辑对象，并拒绝跨 attempt 复用 `messageId`/发起者 nonce；另按绑定计划逐阶段检查尝试上限。这是本地处理门禁，不验证原始线缆字节相等、密码学签名或生产身份，也不擅自规定 attempt 冲突时对端收到哪一种线上拒绝消息；该互操作选择仍待负责人决定。

另有独立的候选 `audit_request_attempt_wire_history_bytes`，接受调用方提供的**同一阶段、按发起端发送顺序排列的完整请求原始字节序列**。它要求首次出现的 attempt 从 1 连续递增，同一 attempt 的重复条目逐字节相同，新 attempt 使用不同的 `messageId`、nonce 与签名值，同时检查稳定业务字段、计划 SHA-256 和阶段上限；返回每个 attempt 的原始字节 SHA-256。**相同 attempt 的额外原字节发送也占用一次请求数据报预算**；只按不同 attempt 数计费会使 `2ΣA_i` 上限失真。它不从 PCAP 读取数据，不能证明所给序列完整、顺序可信、实际已发送或已到达；结果恒标记 `captureProvenanceVerified=false`、`signatureVerified=false`、`fullProtocolQualified=false`。未来正式证据必须另外绑定端点捕获来源、包身份和独立验签，不能仅凭此本地审计宣称线缆资格。

候选 `audit_complete_transcript_attempt_histories_bytes` 进一步把成功或拒绝分支的 2/4 个终态消息对，与逐阶段请求字节序列联合审计：每一条用于裁决终态的请求必须逐字节出现在对应阶段序列中。即使消息对和字节序列单独都结构有效，缺少该请求或只提供语义相同、排版不同的请求也失败关闭。`negotiation_trace_transcript.py` 另提供 `audit_trace_transcript_attempt_histories_bytes`，将同样检查应用到终态 trace、冲突 INTENT 恢复和无回执 COMMIT 恢复；其候选计数约定为 `requestAttemptsSent` 等于所给发起端原字节发送条目数，包括相同 attempt 的额外发送，并检查非选中请求的跨阶段 ID/nonce 唯一性。两项关联都不验证序列是否来自独立 PCAP、是否覆盖所有发包、响应是否真实到达、签名是否有效，也不检查真实时间界；所有资格标志继续为 false。该计数约定在正式运行前还需与调度器和捕获点的去重规则逐一核对。

候选 `audit_arrival_response_mapping_bytes` 接受调用方给出的单阶段 `(请求原始字节, [响应原始字节])` 到达事件列表；即使两次到达的请求字节完全相同，也分别要求恰好一条通过请求—响应绑定校验的回复。缺失、额外、错阶段回复以及到达事件数超过阶段数据报预算均失败关闭。其 `valid=true` 只证明**所给合成映射**的形状；`captureProvenanceVerified`、`responseEgressVerified`、`signatureVerified`、`deadlineVerified` 和 `fullProtocolQualified` 恒为 false。正式证据还必须分别证明入站事件完整性、真实逐次响应 egress、签名和 `C_i` 硬界；本地列表不能证明服务端没有静默吞包。

这里对 V0.4 的“重放字节等价”作明确收窄：不同 attempt 的响应必须保持**权威资源决定的语义体与 `decisionDigest` 不变**；因为 `responseToAttempt`、`requestPayloadSha256`、`messageId` 和签名不同，完整响应字节通常不会相同。两次 INTENT 决定的 `status`、`reason`、epoch、reservation/fencing/expiration（若 OFFER）和 `decisionDigest` 必须一致。两次 COMMIT 回执的 `status`、资源效果和 `receiptDigest` 必须一致。两个摘要的候选规范计算输入已写入 [security/README.md](security/README.md)；本地消息对校验器现按同一稳定字段和域分离前像独立复算，错误摘要即拒绝。该复算不验证数字签名，仍不能用本地测试代替双端互操作与生产密钥归属验证。

## 处理规则

HTTP 绑定额外要求路由器无歧义解码出的 `negotiationId`、`phaseId` 与请求及响应的对应已签名字段逐一相等，且 `/intents/` 只能承载 INTENT 阶段、`/commits/` 只能承载 COMMIT 阶段。路径与消息不一致须在任何资源副作用前失败关闭；不得仅凭消息体通过 Schema 或签名就忽略 URL 目标。候选本地 `audit_http_request_route_bytes` 可在尚无响应时检查入站请求、绑定计划与路径；它的 `valid=true` **只表示结构门禁通过**。`audit_signed_http_request_bytes` 进一步使用调用方提供的临时公钥/KID 与预期双方身份，对受限 ASCII/安全整数 JWS 样例执行 ES256 验签；即使它的 `valid=true`，`safeToApplyResourceEffect` 仍恒为 `false`，因为生产信任根/密钥归属、持久 nonce 门禁、真实端点和资源事务尚未连接。`audit_http_binding_bytes` 另核对完整请求—响应对。这些候选函数不负责 URL 解析或网络资格。

结构合法但消息方向错误的输入也必须得到明确的失败结果：响应不能占据 HTTP 请求入口，请求不能占据成对校验器的响应位置。候选入口和消息对审计在读取 `messageAttempt`、`responseToAttempt` 等单方向字段前先检查消息族；错误方向返回 `valid=false`，不依赖 Python 缺字段异常作为拒绝机制。此负例只验证本地校验器的可用性和失败关闭行为，不证明实际 HTTP 服务器已使用该入口。

1. 发送端先验证本地 phase plan、绑定 Profile、签名算法与信任根，再开始不可变绝对截止时间。接收端先检验版本、严格 Schema、完整字节哈希关联、签名、身份、nonce 防重放和计划摘要；失败时不得产生资源副作用。
2. 响应者只对首次有效 INTENT 建立一次持久化决定，且在发送 OFFER/REJECT 前完成持久化。同一逻辑 INTENT 的重放只读取该决定，不再预留或拒绝第二次。观察的资源 epoch 已变时可返回签名 `RESOURCE_EPOCH_CHANGED` 拒绝，不能把未验证的新容量误称为资源不可行。资源状态变化不能使已确认 OFFER 被悄然替换；若租约失效，应有可审计的非成功终态。[多智能体资源账本合同](RESOURCE-LEDGER-CONTRACT.md)限定了当前参考实现的安全范围。
   对每条实际到达且通过认证与绑定检查的有效请求，重放原决定也必须产生一条与该 attempt 可关联的响应；幂等仅排除重复资源副作用，**不允许静默吞掉重试请求**。这既是 `(Bq+1)(Br+1)` 保证的必要实现前提，也是需要正式端点响应计数和最坏时延证据验证的门禁。
3. COMMIT 必须携带两次相符 OFFER 的 `reservationId`、`resourceEpoch`、`fencingToken` 和 `decisionDigest`。响应者原子地检查该绑定与租约，提交一次，并将回执持久化后回复。重放 COMMIT 只读取该回执。资源副作用跨崩溃恢复仍需独立数据库证据。
4. 各方向连续丢包均不超过其注册上界，且每个到达请求在 `cleanExchangeBudgetMs` 内产生可关联响应、处理/排队有界、计时域与资源租约条件成立时，每阶段尝试预算才可取 `(B_request+1)(B_response+1)`。四阶段截止时间、拒绝分支、lease 和消息开销以绑定的 phase plan 为准。仅有单向初始突发丢包的 Day60 实验不能证明这个双向条件。
5. 截止时间到达且未获权威响应时，发起者报告 `ASSUMPTION_BOUND_EXCEEDED` 或 `RECOVERY_REQUIRED`，不得伪造 `RESOURCE_REJECTED`。尤其 COMMIT 已可能送达而回执未知时，必须经持久化查询/恢复判定，不能盲目重新分配。截止前“确定性拒绝”只指收到并确认两次一致的权威拒绝；其余是确定性终止或恢复中的未知远端效果。
   在 `RECOVERY_REQUIRED` 后，账本对已失效且与原 OFFER 精确绑定的预约可以构造 `COMMIT_RECEIPT` 的 `COMMIT_NOT_APPLIED / RESERVATION_EXPIRED` 变体。若作为在线权威证据使用，该回执必须与普通响应一样完成 Schema、签名、摘要、身份和请求关联校验；它不能被计为原计划 `RESOURCE_REJECTED` 或准时完成的四阶段终态。未知预约或冲突绑定只报错误，不给“未提交”权威结论。当前示例的资源租约 2100 ms 晚于终态截止 2000 ms，原 `COMMIT_INITIAL/REPLAY` 阶段不能被隐式延长；独立恢复请求、签名响应及恢复窗口尚未定义。
6. HTTP `4xx/5xx`、超时及传输连接失败都不是上述权威资源决定。错误响应不消耗协议的“已确认决定”阶段，但实际发送的数据报与时间仍须计入相应预算；具体 HTTP 与无线承载的时延、重试和 MTU 映射需分别资格验证。

## 安全与兼容边界

V0.5 候选签名信封暂时只接受 `ES256`，采用 JCS-RFC8785 与 JWS/COSE detached 两种承载，并升级签名域分离常量；`phaseId`、attempt 关联、Profile/plan 摘要都必须包含在实际签名覆盖范围内。旧 V0.4 共用实现把 COSE Ed25519 的算法编号设为 `-19`，与 RFC 9053 的 EdDSA `-8` 不符，故 Ed25519 不能在本候选中宣称互操作，待独立修正和双端测试后另行版本化引入。`signature.value` 的 Schema 正则仅验证外形，**不验证签名**。未知字段、未知版本、Profile/plan 摘要不匹配均 fail closed。V0.4 与 V0.5 不能通过只改 `version` 字段互通；必须协商显式映射和重验保证。密钥轮换、撤销、完整 RFC 8785/COSE 互操作及跨主机时钟证明仍为开放义务。

`negotiation.openapi.yaml` 是已知对端的 HTTP 绑定候选，不是正式 6G 空口或 A2A/ACP/ADP 兼容性证书。UDP、HTTP、A2A 适配器必须保留同一完整签名逻辑消息、错误语义与时间预算，分别验证报文大小/分片和重试行为。`negotiation-terminal-trace.schema.json` 只记录合成账本一致性；不能由其 `valid=true` 推出完整协议合格。

无线/UDP 承载当前另有[紧凑 CBOR 实验映射](security/README.md)：它传输可逆编码后的同一 COSE 签名逻辑消息，并在发包前实施报文长度门禁。普通 JSON 消息已在本地样例中超过旧 1400 字节阈值；紧凑样例低于阈值不等于任意 ID 长度、实际路径 MTU 或真实无线链路都合格。
