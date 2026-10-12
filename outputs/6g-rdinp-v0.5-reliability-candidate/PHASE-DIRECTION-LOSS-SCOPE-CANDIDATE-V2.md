# 四阶段方向流损失作用域诊断 v2（候选）

日期：2026-09-28。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。本文件是 [v1](PHASE-DIRECTION-LOSS-SCOPE-CANDIDATE.md) 的增量，不修改生产 Schema、消息枚举或原始实验材料。

只用 `operationId` 筛选会把不同 `negotiationId` 下复用该标识的报文混成一个流；只检查不同 attempt 的最大序号，也无法阻止同一 attempt 重发超过阶段的实际发送预算。v2 因此要求每条调用方提供的事件具有封闭字段 `negotiationId / operationId / phasePlanSha256 / phaseId / direction / attemptOrdinal / dropped`。目标流用协商、操作、阶段、方向共同筛选；目标协商/操作/方向的事件若携带不同计划摘要则拒绝，不通过筛掉冲突条目来改善 loss-run。除逐 attempt 上限外，目标流**实际发送条数**不得大于阶段 `maxAttempts`，同一 attempt 的重复发送也消耗条数。

合成负例证明：另一个协商的成功请求可使物理聚合方向流看似最大一连丢，而目标协商仍三连丢、超过注册的 `Bq=2`；目标流计划摘要冲突和十次相同 attempt 的实际发送也均失败关闭。聚焦测试 10/10、V0.5 Python 本地套件 171/171 通过，详见 v2 测试报告。

这些身份仍是调用者声称的字段，代码未核对签名消息、独立端点 egress、PCAP 捕获完整性、响应生成/关联或时间界；输入中未出现的发送不能被本地诊断发现。`planTrustVerified`、`captureProvenanceVerified`、`requestResponseCorrelationVerified`、`futureLossBoundQualified`、`hostQualified` 仍为 false。有限轨迹里的 `phaseDirectionBoundHeldInGivenTrace=true` 不构成真实有界连续丢包或未来执行的确定性资格。
