# 协议候选导航 v6：签名客户端阶段前缀

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。最终目标仍为
[最终目标](../rdinp-final-goal-v1-20260924.md)；完整逐项缺口见
[索引 v3](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)。本导航增量替代
[索引 v5](PROTOCOL-CONFORMANCE-INDEX-v5-20261007.md)，不覆盖历史。

新增 Python `signed_client_prefix_v1.audit_signed_client_prefix_bytes` 与独立
Node `signed_client_prefix_node_v1.auditSignedClientPrefix`，六参数纯输入
序列模型。详见 [前缀合同](SIGNED-CLIENT-PREFIX-CANDIDATE-v1-20261007.md)及
[本轮报告](signed-client-prefix-test-report-v1-20261007.json)。它复用并重新
核验签名请求/消息对，禁止首个响应发布候选终态、禁止未确认 OFFER 的
COMMIT、禁止重放冲突转为资源拒绝；缺失末尾响应只保留等待/UNKNOWN。

四阶段仍为 INTENT_INITIAL→INTENT_REPLAY→COMMIT_INITIAL→COMMIT_REPLAY；
两相同 REJECT 在第二阶段导出本地拒绝候选，两相同提交回执在第四阶段
导出本地提交候选。模型不是实际客户端或已发布协议，所有真实资格及
knownTerminal/publication/effect 门禁仍为 false。它没有 clock/deadline/
send/response-arrival/资源事务证据，不选择 D11 退休/裁决/发布端点。

选中的两条或四条消息对也不是完整实际 request/response 发送流。
`A=(Bq+1)(Br+1)`、`G=(A−1)R+C`、严格阶段截止及 `2ΣA` 只能在相关操作/
阶段/方向真实合法流与一到达请求一及时响应等条件满足时使用。V0.4
Day60 的单方向初始丢包不能证明一般双向保证；真实 D/Rmax、发布转换/
lease 清理界没有本轮证据。本地下一层可连接完整所给 attempt 历史与
选中前缀，不假定来源/完整性、不把样本最大值当硬界。

D7 `claimId/operationClassId/stratumId/runtimeStratumId/faultStratumId/
claimMetric/independentBlockId` 的 registry→plan→evaluation 本地链保留；
v2/v3 未批准冻结，真实 builder/ledger/aggregator、独立 block、统计参数
未关闭。[负责人输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)
仍 approved/frozen/formalHostRunAllowed=false。线上冲突回复、失效 INTENT、
时间合同前像、信任/nonce、恢复窗口、多方拓扑及 D1–D11 尚待决议。

本轮只增加本地参考模型与验证，没有改生产 Schema/枚举、远程部署、
端点/relay/正式矩阵、sudo、network namespace 或实验重跑。完整目标保持
active，不能以 localCandidateTerminalDerived 或更多绿色测试冒称完成。
