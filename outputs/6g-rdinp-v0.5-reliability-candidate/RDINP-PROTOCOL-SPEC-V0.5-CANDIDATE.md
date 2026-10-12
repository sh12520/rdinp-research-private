# 6G-RDINP V0.5 意图协商协议与接口总规范（候选）

状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`，2026-09-25。本文将已实现的候选合同收束在同一阅读入口，**不冻结生产 Schema、不批准真实运行域确定性主张**。若本文与冻结前决策项冲突，必须先由研究负责人决议并整套版本化更新，不能由某个参考实现暗中覆盖规范。当前已建模的是已知对端之间的**单次双边协商**，以及多个独立双边协商并发竞争同一资源权威；这不等于三个以上智能体对**同一个意图**的原子共同终态。[多方范围缺口](../rdinp-v05-multiparty-scope-gap-v1-20260925.md)待用户确认。动态发现、跨资源权威原子提交和任意网络分区共识不在当前候选范围内。

## 1. 角色、消息与操作

发起者 `INITIATOR` 请求资源向量；响应者 `RESPONDER` 是该资源保护池的唯一权威。不同发起者可并发竞争，但每个 `negotiationId` 只有一对本次参与者和一个已固定 Profile/phase plan。四类签名逻辑消息如下；每行的“重放”是**新的有界交换阶段**，不是无约束地重试到成功。

| 阶段 | 请求→响应 | HTTP 候选操作 | 推进条件 |
| --- | --- | --- | --- |
| `INTENT_INITIAL` | `INTENT_REQUEST → INTENT_DECISION` | `POST /rdinp/v0.5/negotiations/{negotiationId}/intents/INTENT_INITIAL` | 首次权威 OFFER/REJECT 只作暂定决定 |
| `INTENT_REPLAY` | 同一逻辑 INTENT → 同一语义决定 | `POST .../intents/INTENT_REPLAY` | 两次决定的状态、绑定字段和 `decisionDigest` 一致；REJECT 在此终结 |
| `COMMIT_INITIAL` | `COMMIT_REQUEST → COMMIT_RECEIPT` | `POST .../commits/COMMIT_INITIAL` | COMMIT 精确绑定已确认 OFFER；首回执暂定 |
| `COMMIT_REPLAY` | 同一逻辑 COMMIT → 同一语义回执 | `POST .../commits/COMMIT_REPLAY` | 两次回执与持久效果身份一致后才宣布提交 |

获取计划的 `GET /rdinp/v0.5/plans/{planId}` 必须有可信的计划来源和原始字节绑定；当前 OpenAPI 仅描述结构，**未提供信任根**。`GET .../terminal` 当前只返回合成诊断轨迹，不是远端资源状态共识或权威恢复接口。HTTP `4xx/5xx`、连接失败和超时均不是签名 `RESOURCE_REJECTED`，也不能证明 COMMIT 未生效。精确 API 形状见 [OpenAPI 候选](negotiation.openapi.yaml)，消息形状见[闭合 JSON Schema](negotiation-message.schema.json)。UDP/CBOR 与 A2A 适配必须保留同一逻辑身份、签名与终态语义，不能仅更换承载名即宣称互操作。

各操作的输入、可推进输出及错误的非权威含义见[操作—输入—输出—错误矩阵](NEGOTIATION-OPERATION-ERROR-MATRIX.md)。尤其 `COMMIT_RECEIPT` 的 `COMMIT_NOT_APPLIED` 变体与 HTTP `410` 不同：前者需要签名和持久账本证明，后者单独出现时没有远端效果结论。

## 2. 身份、关联与签名

`negotiationId` 标识整体协商，`intentId` 标识不可变资源意图；`requestId` 与 `operationId` 在同一逻辑 INTENT 的两个阶段不变，COMMIT 使用另一对不变 ID。`phaseId` 区分四个阶段；`messageAttempt` 是该阶段实际请求的 1 基序号。`messageId`、签名 nonce 与签名对每个新 attempt 唯一；同一 attempt 的逐字节重发必须保持完全相同的已签名字节。响应中的 `responseToAttempt` 必须等于一条已发送请求的 attempt，`requestPayloadSha256` 为该完整**已签名逻辑请求对象**的 JCS SHA-256；它不是 PCAP 中线缆字节哈希。

每条消息绑定 `compositionProfileDigest` 与 `phasePlanSha256`，计划摘要取确切原始字节；Profile/plan、双方身份、角色、操作 ID、资源向量、阶段和请求关联不得在协商中漂移。候选签名是 JCS-RFC8785 上的 ES256、detached JWS/COSE，决定与回执另有域分离的稳定语义摘要；候选 Schema 的 `signature.value` 正则只检查外形，不构成验签。接收者必须在任何资源事务前完成严格 Schema、版本、签名、信任根、授权主体、nonce、防降级、请求关联及报文长度门禁；签名失败或未登记承载失败关闭。当前本地验签用临时密钥，不具生产信任根资格。[签名/摘要前像](security/README.md)和[线缆合同](NEGOTIATION-WIRE-INTERFACE.md)为具体定义。

`INTENT_REQUEST.body.timingContractDigest` 目前**仅有形状和签名对象绑定**，缺少规范化前像与对计划/可信时间合同的复算规则；不能把该字段出现或验签成功当作时间界已获双方认证。[待决方案](../rdinp-v05-timing-contract-digest-open-v1-20260925.md)要求负责人选择移除、赋予独立前像或显式降级。即便未来定义了前像，参数一致性也不同于真实 D/Rmax 硬界资格。

## 3. 资源决定、租约和终态

响应者对首次有效 INTENT 在可串行化持久事务内按 CPU/带宽容量、`observedResourceEpoch` 和当前准入 epoch 裁决；不可行或 epoch 已变，产生签名、可重放的 `RESOURCE_REJECTED`；可行则至多一次持久预约，返回 `RESOURCE_OFFER`，其中 reservation/epoch/fencing/expiry/`decisionDigest` 被绑定。准入容量不能超过物理保护池；降低新准入容量不得静默取消尚有效的预约或已确认分配。COMMIT 仅在原预约、epoch、fencing、决定摘要、主体与租约均匹配时原子生效并持久回执；重复提交不重复资源副作用。

客户端只有在两次相符 REJECT 后报告 `RESOURCE_REJECTED`，或两次相符 COMMIT 成功回执后报告 `RESOURCE_COMMITTED`。INTENT 沉默/超界只能报告本地 `ASSUMPTION_BOUND_EXCEEDED`；COMMIT 可能已送达而回执不明、决定/回执冲突时须报告 `RECOVERY_REQUIRED`，保留幂等键和证据，不得推断双方都已拒绝。失效预约的 `COMMIT_NOT_APPLIED / RESERVATION_EXPIRED` 只能在持久账本证明原提交未生效且绑定精确时构造；示例计划中它属于原截止时间**之后**的恢复证据，不可倒填为按时拒绝。当前没有可互操作的在线恢复阶段或已资格的周期清理器。

**Tentative lease release bound (candidate proof obligation).** Let `t_a` be the server-local monotonic lease anchor, sampled no later than the tentative reservation becomes externally visible or held; `L=resourceLeaseMs`, `G=resourceReleaseBudgetMs`, `J` the maximum time from lease expiry until the cleanup transaction starts, and `X` the maximum duration until the authoritative release transition is complete. The candidate release deadline is `t_a+L+G`; deterministic timely cleanup requires `J+X<=G`. `J` must include polling phase, scheduler/run-queue delay, process wake/restart pause and other pre-dispatch delay; `X` must include durable release and any external resource controller whose release is claimed. An unbounded outage means no finite `J`, so the timely-release claim remains open. The arithmetic-only Python/Node sidecar in [`lease-expiry-scheduler-candidate-v1.md`](../rdinp-v05-lease-expiry-scheduler-candidate-v1.md) checks declared values but does not schedule work or qualify them. This condition applies only to still-tentative reservations; committed allocations follow their separately specified resource lifecycle. The plan schema, message fields, and enums are unchanged.

**开放矛盾**：状态机要求相同 INTENT 永远重放原决定，但参考账本在预约 `EXPIRED` 后返回 `RESERVATION_EXPIRED` 错误；[A/B/C 决策卡](../rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)尚未获批。此总规范不选择例外或新增状态，不把该错误视为权威拒绝。资源参考实现及其精确限制见[账本合同](RESOURCE-LEDGER-CONTRACT.md)。

## 4. 条件式确定性 Profile

每阶段分别固定请求/响应方向的最多连续丢包 `Bq_i/Br_i`、间隔 `R_i`、已到达请求到已裁决响应的完整硬界 `C_i`、尝试上限 `A_i` 和绝对截止。仅在每个到达请求恰产生一条及时、可关联响应且两个方向的界作用于**实际发送序列**时，有单次往返紧界：

这里的序列还必须先按**本次操作、阶段、合法 attempt 与关联响应**筛选：混有其它流的全接口 loss-run 上界不够。现有 Profile Schema 尚未固定此筛选/复制政策，故 `valid=true` 不能单独放行确定性运行域。[流作用域勘误与反例](../rdinp-v05-loss-stream-scope-erratum-v1-20260926.md)列出这一额外前提。

```text
A_i = (Bq_i + 1) × (Br_i + 1)
G_i = (A_i - 1) × R_i + C_i
phaseDeadline_i > G_i
```

四阶段按 `INTENT_INITIAL → INTENT_REPLAY → COMMIT_INITIAL → COMMIT_REPLAY` 顺序执行；拒绝分支只需前两阶段。`terminalDeadline` 必须大于四阶段 deadline 与转换预算之和；拒绝分支亦有独立总截止。最多请求/响应数据报为 `2ΣA_i`，不含额外控制包或 IP 分片；**同一 attempt 的额外实际发送不能免费排除在请求数据报数外**，否则消息开销主张无效。示例 `Bq=Br=2` 的每阶段 `A=9`、`G=470 ms`；拒绝/提交响应裁决界为 950/1910 ms，而非真实主机时间证书。最后裁决到终态发布的最坏成本若未计入 `C_i`，还须独立证明 `V_R/V_C` 落在总截止余量内；当前计划未资格验证。保守数学论证见[四阶段证明稿](../rdinp-v05-four-stage-conditional-proof-v1-20260925.md)，计划 Schema/算术见[阶段计划](negotiation-phase-plan.schema.json)。

阶段计划数值合同在本候选中限于 `0..9007199254740991` 的安全整数；不仅每个 JSON 数值字段必须在界内，尝试守卫、阶段预算、累计截止预算和租约释放期限等派生中间结果也必须在界内，否则失败关闭。`V_R/V_C` 终态发布 sidecar 与 timing-contract B 候选对加入发布预算后的总和也施加同一界，越界时不输出数值余量。该限制与消息的整数-only JCS 候选一致，避免 Python 大整数与 JavaScript binary64 的解析/算术分歧；它不意味着这些数值是可实现的时间上界。

资源账本内部另用服务器单调**纳秒**时刻；安全整数的毫秒计划本身不保证 `nowNs + resourceLeaseMs×10^6` 可表示。候选账本现于预约前检查该派生值和时钟读数，失败时不生成 OFFER/资源效果，见[纳秒范围门禁](RESOURCE-LEASE-NS-RANGE-CANDIDATE.md)。这仍不是已冻结的线上时间单位或真实运行时钟资格。

该条件定理还依赖服务器持久资源事务、实际服务器预约起点的 lease、受界的释放调度、签名与安全处理时间、跨主机时钟换算和非分片线长。任何一项失效，不得把本地超时升级为全局一致拒绝；有限样本最大值不是 D/Rmax 硬界。动态资源变化只有在 epoch/fencing/物理保护池规则成立时才在命题内。

## 5. 验收证据与版本边界

本地检查分层为：单次双向丢包有限状态反例；四阶段计划算术；消息 Schema/关联/稳定摘要；完整消息序列与合成终态轨迹的跨产物绑定；SQLite 并发/重启/到期有限交错；Node↔Python 临时密钥签名向量。这些均不提供真实无线界、生产身份或外部资源控制器资格。V0.4/Day60 的单主机、单方向初始丢包实验不能证明 V0.5 双向一般保证；V3-A2 的应用网关跨主机资格也不是内核丢包或时钟硬界。当前 D1–D11 仍待负责人决定，D7 `faultStratumId` registry→plan→evaluation 仅是独立候选审计，不是获批冻结统计 claim。正式规范、生产 Schema、双端实现和预注册计划必须在决议后同版本更新。

本候选不得被单独标记为可发布协议。下一道明确放行顺序是：研究负责人选择主张层级与未决语义；取得可辩护硬界或明确统计运行域；统一 Schema/API/双端实现；完成有来源的签名/资源/时间/线长资格；由用户协调后执行预注册真实故障和资源实验；再做逐项证据评审。不能以本地 `valid=true` 替代这些门禁。
