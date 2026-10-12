# 协议候选导航 v18：D7 原始账本到 block

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[目标](../rdinp-final-goal-v1-20260924.md)和
[索引 v17](PROTOCOL-CONFORMANCE-INDEX-v17-20261007.md)保持原样。

[D7 block 候选](../rdinp-v3b0-d7-identity-block-candidate-v1/README.md)
直接消费新七字段原始 bytes，保留新 event IDs、完整 claim 与 11 个来源摘要，
完成本地内容配对、重试/RTO 归约和旧 semantic-decision D/R 指标。
不剥离身份或投影旧格式，不冒称 manifest/trust/采样/fault/主机资格。

[最终报告](../rdinp-v3b0-d7-identity-block-candidate-v1/test-report-v1-20261007.json)：
**13 项 / 10.741 秒 / exit 0 / OK**，包含一项独立旧 synthetic fixture builder
数值对照；没有独立 Node 新 block 复算或旧套件重跑。
未配记录以内部类型返回 missingEvidence、不发布 block、不推断丢包；
调用者错误文本不能伪造分类。cap/最少重试/严格 semantic 截止违规保留 SYNTHETIC_FAIL。

本轮 [首轮失败](../rdinp-v3b0-d7-identity-block-candidate-v1/development-failure-v1-20261007.json)
揭示固定 Profile 使用 semanticDecisionMonoNs、旧 Schema 常量要求 completionMonoNs：
12 项中 7 failure。原源码快照和旧 Profile/Schema 均保留；
只增加隔离、synthetic-only 的 [消费 Schema](../rdinp-v3b0-d7-identity-block-candidate-v1/semantic-profile-consumption-v1-candidate.schema.json)，
输出明确绑定旧/新 Schema digest，oldProfileSchemaCompatible=false。
不得将新候选通过说成旧 Profile Schema 已闭合或 D11 线上端点获批。

测试保留“语义指标通过、terminal event 晚于总截止”的反例：
SYNTHETIC_PASS 不代表 L2 原子锁存/发布已完成；
[R2+L2](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)仍待决。
新 block 尚未接入 execution/evaluation 聚合；
下一步独立运行时复算，再统一七字段块输入和完整缺证据分母。

[历史 513 项](cross-runtime-signed-trace-resource-test-report-v4-20261007.json)、
D7 22/execution 10/raw 11/new block 13 均为独立快照，不能相加为一次套件。
132/7/34/12 个历史 report pins 均未变。
[批准](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍 false，
D7 v2/v3 未获批冻结，D1–D11、真实 D/Rmax/clock/trust/capture/resource/多方
和正式跨主机资格仍开放；
[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)保持有效。
无远端/生产修改/部署/端点/relay/正式实验/sudo/namespace，全目标未完成、保持 active。
