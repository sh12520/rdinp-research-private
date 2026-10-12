# V0.5 逐操作/阶段丢包流作用域合同（隔离候选）

状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。此目录把[流作用域勘误](../rdinp-v05-loss-stream-scope-erratum-v1-20260926.md)写成可检查的候选侧车，不修改现有 V0.5 生产或候选线上 Schema/枚举，也不冻结故障运行域。它是论文规范可审阅的接口草案，非正式资格报告。

文件：

- [`loss-scope-contract-v1-candidate.schema.json`](loss-scope-contract-v1-candidate.schema.json) 封闭记录结构，固定候选 `PER_NEGOTIATION_OPERATION_PHASE_ELIGIBLE_EGRESS` 规则、请求—响应关联规则，并禁止把 `approved` 或 `hardBoundQualified` 设为 true。
- [`example-b2-loss-scope-candidate.json`](example-b2-loss-scope-candidate.json) 将四个阶段绑定到现有合成 phase plan 的**原始字节** SHA-256；两个 INTENT 阶段共享 operation ID，两个 COMMIT 阶段共享另一 ID。
- [`loss_scope_contract.py`](loss_scope_contract.py) 严格解析两份 JSON，校验源计划的现有闭合 Schema 与算术、侧车闭合 Schema、字节摘要、四阶段顺序/参数及 operation/主体身份。结果中的 `compatible=true` 仅表示合同与给定计划自洽；资格标志恒为 false。
- [`scoped_message_events.py`](scoped_message_events.py) 将调用方提供的 V0.5 消息原始字节与合同逐条关联，检查目标协商/操作/阶段/主体身份、同一 attempt 字节一致性、响应对已送达请求的 attempt 与 JCS 摘要绑定，并分别计算请求和响应的候选目标流最长连续丢失。任一目标身份不符都拒绝，不能把它静默算作其它流。

目标流以 `(negotiationId, operationId, phaseId)` 和**方向性角色/主体对**确定：请求从 initiator→responder，响应从 responder→initiator。请求方向只纳入此流中通过版本、角色、签名、计划、attempt 和完整身份校验的实际发送；响应方向只纳入由这些已到达请求实际生成、且 `responseToAttempt` 与 `requestPayloadSha256` 可关联并可裁决的响应。其它流报文不进入目标 loss-run，但须在全接口开销中单独计数。**过滤不能事后按成败改写**；未生成响应是实现前提失败，不是网络丢失。实际捕获证据还需有可信、完整的端点 egress/ingress 账本和事件时序，此侧车不提供。

`networkDuplicationPolicy=OPEN_UNQUALIFIED` 明确阻断 `2ΣA` 被当作无条件物理数据报上界。此版本只冻结“这个问题尚未资格化”的候选表达；未来须由研究负责人选择并预注册无额外复制运行域、可辩护复制上界及修正公式，或收窄消息开销主张。端点是否验签、主机/无线是否有真实 D/Rmax 硬界、时钟/资源事务/签名信任根均未由此检查。

消息事件审计输入是非空数组，每项为 `{"messageRaw": bytes, "delivered": bool}`。数组顺序仅被**调用方断言**为每个方向内的 egress 顺序；`delivered` 也仅是调用方断言。`globalMaximumLossRun` 仅覆盖输入中的闭合 V0.5 消息，**不是物理接口全部报文**；其它协议包、缺失记录、复制包及 IP 分片都不在这个集合内。`phaseStreams` 同样只是结构匹配的候选子序列，不是已证实的 eligible egress：签名真实性、请求实际到达、响应实际生成/发送、捕获完整性、方向内顺序与丢包来源都未验证，输出明确保持 `eligibleEgressVerified=false`、`captureProvenanceVerified=false`、`hardBoundQualified=false`。因此即使 `candidateBoundHeldOnSuppliedEvents=true`，也不能宣称真实网络满足 B、端到端 deadline 或协议资格。

局部一致性门禁拒绝目标请求 attempt 跳号/倒退及同一 attempt 改写原始字节；目标请求或响应的给定数据报数超过阶段 `maxAttempts` 也拒绝。但输入仍可能漏记起始之外的事件，且这些门禁不能证明网络没有复制、响应按到达一一生成或记录真实完整。

合成反例：目标响应连续丢失两次，中间插入另一协商的成功响应，则调用方提供的混合响应序列最长丢失为 1，而目标响应子序列为 2；请求方向同理。这个结果只检验作用域定义是否能避免“无关成功包掩盖目标流失败”的算术错误，不是实测网络损失。

本地测试：在本目录运行 `D:\Anaconda3\python.exe -B -m unittest -v test_loss_scope_contract test_scoped_message_events`。合同测试覆盖有效例、原始计划 pin、阶段参数、同一/不同 operation 配对、主体冲突、重新哈希的非法计划、重复 JSON key、额外字段及伪资格；消息事件测试覆盖双方向插流反例、响应关联、目标身份逃逸、同 attempt 改写、跳号/超预算和缺失/伪资格。前者详见 [`test-report-v1-20260926.json`](test-report-v1-20260926.json)，后者详见 [`scoped-message-events-test-report-v1-20260926.json`](scoped-message-events-test-report-v1-20260926.json)。

## 2026-09-27 候选消息事件门禁补强

同一阶段/attempt 的有效响应条数现在不得超过输入中标为已到达的对应请求发送条数；否则直接拒绝，避免重复响应在只有一次给定到达的情况下被误当作独立、已关联的响应。缺失响应仍不会被改写成“网络丢失”：该方向无观测时 `candidateBoundHeldOnSuppliedEvents=null`。该必要条件依赖调用方提供的记录和 `delivered` 标记，并不证明实际到达次数、网络无复制或“每次到达恰好一条响应”；`responseGenerationCoverageVerified` 始终为 false。历史 v1 报告保留，新结果见 [`scoped-message-events-test-report-v2-20260927.json`](scoped-message-events-test-report-v2-20260927.json)。
