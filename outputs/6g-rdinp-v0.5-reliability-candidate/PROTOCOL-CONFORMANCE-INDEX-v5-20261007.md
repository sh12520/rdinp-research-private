# 协议候选导航 v5：双格式签名消息对增量

2026-10-07。状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
最终目标仍为 [最终目标](../rdinp-final-goal-v1-20260924.md)。本轮替代
[索引 v4](PROTOCOL-CONFORMANCE-INDEX-v4-20261007.md) 的当前导航，但保留其
历史；最终目标逐项覆盖与缺口仍见 [索引 v3](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)。

新增 Python `signed_http_pair_v1.audit_signed_http_pair_bytes` 与独立 Node
`signed_http_pair_node_v1.auditSignedHttpPair`。它们组合双格式请求入口、双方
签名、响应 Schema/方向/identity/attempt、完整签名请求摘要、稳定决定/
回执摘要和 COMMIT 跨 body 字段绑定。十二参数及详细范围见
[消息对合同](SIGNED-HTTP-PAIR-CANDIDATE-v1-20261007.md)，结果见
[本轮报告](signed-http-pair-test-report-v1-20261007.json)。旧消息/请求/归档
入口不覆盖或回溯升级。

四阶段仍依次 `INTENT_INITIAL/INTENT_REPLAY/COMMIT_INITIAL/COMMIT_REPLAY`，
拒绝分支只执行前两阶段。一次局部有签名消息对不是四阶段终态，首个决定/
回执不能直接宣布已知结果。恢复回执只是有效签名陈述，不证明真实 lease
到期或未发生资源效果；UNKNOWN 不转为资源拒绝。新入口无网络/时钟/事务，
`knownTerminalVerified=false / responseArrivalVerified=false /
safeToApplyResourceEffect=false / fullProtocolQualified=false`。

本轮增加局部响应关联真值，但未增加信任根、密钥归属、持久 nonce、attempt
历史、可信计划/时间合同、实际资源前置条件或真实网络资格。Base64url
别名、同 attempt 冲突拒绝、失效 INTENT、独立恢复请求/窗口、多方拓扑仍
需要负责人选择；签名有效不构成默示授权或规范冻结。

D7 七字段 `claimId/operationClassId/stratumId/runtimeStratumId/faultStratumId/
claimMetric/independentBlockId` 的 registry→plan→evaluation 历史本地链保留。
v2/v3 未获批冻结；真实 builder/ledger/aggregator、独立 block 与统计参数
资格未关闭。[负责人输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)
仍未 approved/frozen/formalHostRunAllowed；D1–D11 没有本轮选择。

V0.4 Day60 的单方向初始丢包证据不可泛化；V0.5 条件界
`A=(Bq+1)(Br+1)`、`G=(A−1)R+C` 和严格截止仍需要每操作/阶段/方向的合法
实际流及一到达请求一及时响应。真实 D/Rmax、转换/终态发布/lease 清理硬界
没有新证据。未进行端点、relay、正式矩阵、远程或重跑实验。

下一本地推进可将签名消息对连接到无效果的客户端阶段转换参考模型，
检查首个响应、重放一致/冲突与 UNKNOWN 边界。需科学选择或真实证据的分支
继续停止；完整目标保持 active，不以本地通过项冒称最终交付完成。
