# 协议候选导航 v19：D7 独立 Node 原始账本→block

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)与
[索引 v18](PROTOCOL-CONFORMANCE-INDEX-v18-20261007.md)保留，不覆盖旧证据。

[D7 Node 候选说明](../rdinp-v3b0-d7-identity-node-candidate-v1/README.md)：
从新七字段原始 JSONL bytes 独立验证 SHA 链、来源/完整 claim/原始 event IDs、
endpoint payload 内容配对、retry/RTO、BigInt D/R 指标，输出完整 canonical block。
不调用 Python，不投影旧 DTO；上下文复用固定摘要的旧 Node registry→plan 检查器。

[最终报告](../rdinp-v3b0-d7-identity-node-candidate-v1/test-report-v1-20261007.json)：
**17 项 / 48.957 秒（runner 外部 48.958038 秒）/ exit 0 / OK**。
[完整本地调用记录](../rdinp-v3b0-d7-identity-node-candidate-v1/local-run-v1-20261007.json)
保存 91 次顶层 Node 调用的输入/输出 SHA 与实际返回状态；
其中 89 次 raw-block CLI、2 次 Node inline controls。
23 个 valid block，22 次与 Python 完整 bytes 相等、1 次不带候选的独立重建；
18 个指标 SYNTHETIC_PASS、5 个 SYNTHETIC_FAIL；66 个非法输入拒绝，
其中 4 个 typed missingEvidence。inline 为九项 source-byte pin 漂移负控、
13 个 JSON/Schema 子集检查；不是科学样本。
子 Node 身份上下文进程不在 91 个顶层计数中。

12 个库存消息族明确映射并做相同合成时序形状的跨实现对照，
不据此声明 12 个操作在线语义、网络消息验签、真实执行或完整四阶段一致性。
[首轮失败](../rdinp-v3b0-d7-identity-node-candidate-v1/development-failure-v1-20261007.json)
保留 16 项中的 1 failure 及三个完整源码快照。
修复的是 Unicode surrogate 负例 byte 构造；未放宽验证器。

旧 Profile semanticDecisionMonoNs / Schema completionMonoNs 常量冲突仍保留；
本轮两种实现只消费隔离 Schema，oldProfileSchemaCompatible=false。
“semantic 指标通过、terminal 晚于总截止”仍可 SYNTHETIC_PASS，
**不是** D11 原子 latch/发布/端到端截止证明。
[R2+L2 待决项](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)不擅自关闭。

下一步：新 block 与原始 bytes bundle 的七字段 evaluation 聚合，保留完整分母/
MISSING_EVIDENCE，并重验跨实现结果；当前尚未整合。
[历史 513](cross-runtime-signed-trace-resource-test-report-v4-20261007.json)、
D7 22/execution 10/raw 11/block 13/Node 17 是独立快照，不能加为一次 suite。
本轮复核 132/7/34/12/16 个历史 report pins 均未变。

[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)的批准、冻结、正式主机授权仍 false。
D7 v2/v3 未获批冻结；D1–D11、真实 D/Rmax/clock/capture/trust/resource/多方及跨主机资格仍缺失。
[V0.4 单方向初始丢包勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)保持有效。
无远端、正式矩阵、实验重跑、部署、生产 Schema/线上枚举、sudo/namespace。
全目标未完成，保持 active。

