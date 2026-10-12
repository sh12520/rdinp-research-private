# D7 独立 Node 原始账本→block 候选 v1

2026-10-07。状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、生产合同、旧 Profile/Schema 和历史证据均不变。

## 本轮接通的范围

[Node builder](build_identity_block_node_v1.js)从**原始新格式 JSONL bytes**重建
[Python block v1](../rdinp-v3b0-d7-identity-block-candidate-v1/README.md)；
不调用 Python 子进程，不消费旧五字段 block DTO，不剥离 stratum/fault 身份。
原始行字节、连续索引、previous/record SHA 链、完整七字段身份、四个外部摘要、
完整 claim、三份来源 bytes、实际固定预注册 bytes、本地时间次序全部先校验。
输出保留新 event IDs 与 11 个 sourceBindings 摘要，进行请求/响应唯一内容配对、
retry/RTO 归约、D/R 的 BigInt 纳秒计算、strict semantic cutoff 与终态指标判断。

上下文 registry→plan 完整展开由固定摘要的
[已有 Node 身份检查器](../rdinp-v3b0-d7-registry-v3-candidate/verify_identity_chain_v3_node.js)
验证；为了检查整个 plan，内部生成全 MISSING 的 evaluation。
该 evaluation **只用来验证上下文**，不是本次 block 样本或实际聚合成果。
原始账本和指标由本目录独立 Node 实现处理，绝不将 Python block 里的指标当输入真值。

## bytes 接口

stdin 接收一个闭合 JSON 对象。13 个必填字段：

- scheduleBase64、registryBase64、planBase64、identityBase64；
- clientBase64、serverBase64、preregistrationBase64；
- sourceInputsBase64（恰好三项 path→canonical Base64）；
- expectedRegistrySha256、expectedPlanSha256、expectedClientSha256、expectedServerSha256；
- logicalOperationId。

可选 expectedBlockBase64 与 expectedBlockSha256 **必须同时提供**。
提供时，对其 bytes/SHA/闭合 Schema 验证后，与 Node 独立重建的**完整 canonical bytes**逐字节比较。
仅提供一个摘要、伪造指标/事件/source/资格、非 canonical 候选 bytes 都拒绝。
不提供时，Node 独立输出新 block；independentBlockBytesCompared=false。

stdout 是诊断 JSON；valid=true 时返回 block、blockRawBase64、blockSha256，
且 exit 0。语法/上下文/内容错误为 exit 1，不输出部分 block。
完整但指标越界的 block 为 SYNTHETIC_FAIL，仍是 valid=true/exit 0：
本地可计算与 claim 成功是不同问题。
未配上真实记录以内部 MissingEndpointEvidence 返回 missingEvidence=true，
不推断丢包方向或原因；调用者错误文字不能伪造这一类别。

每份 decoded input≤16 MiB，JSONL≤4096 行，transport≤256 MiB，
JSON tree 深度≤128；这只是本地候选容量，不是线上消息大小/协议参数冻结。
所有 Base64 必须 canonical；数值 token 只允许安全整数，不允许浮点/指数；
纳秒使用 canonical decimal 字符串，经 BigInt 运算。
[JSON/Schema 工具](strict_json_schema_v1.js)拒绝重复键、非法 UTF-8、unpaired surrogate；
canonical 字段按 Unicode code point 排序，不使用 UTF-16 排序或 Object 数字键枚举作为合同。
Schema 验证仅支持**固定来源合同用到的已审阅子集**；
遇到未知关键字拒绝，支持 type union、oneOf、allOf、if/then/else、null、
闭合字段、长度/数量/范围。format 与 description 作为 annotation，
与 Python Draft202012Validator 未启用 FormatChecker 一致。
这不是通用 JSON Schema 验证器或全输入形式化等价证明。

直接源 pin 为九项，包含 utility、已有 Node 上下文检查器、新 raw/block/消费 Schema、
旧 Profile/Schema、inventory、预注册；已有检查器另核对四组候选 Schema 摘要。
同一轮捕获 Profile/inventory/schema bytes 用于验证、解析、输出 SHA；
没有文件系统原子快照/执行签名证明。

## 验证和失败证据

[测试](test_identity_block_node_v1.py)仅调用实际本地 Node 进程；
[运行观察器](run_local_conformance_v1.py)记录真实 subprocess 返回 bytes 的 SHA、
exit/status 与 block 比较结果，不模拟 Node 响应。
[最终报告](test-report-v1-20261007.json)及[运行记录](local-run-v1-20261007.json)
给出本轮精确终态、调用数、源码 pins。
方法涉及 canonical block 全字节相等、可选独立重建、大于安全整数的 nanoseconds
及单纳秒 cap 差异、cap 等号/strict semantic 截止等号、最低重试、
FAILED 与晚 terminal、伪造 block、七字段重哈希漂移、来源/外部摘要/
原始链/UTF-8/重复键/浮点/unsafe integer、跨端上下文、payload/reference/family/
局部因果/重试/RTO/terminal 错误、批准提升、九项 source-byte pin 漂移、
Schema if/else/null/oneOf/未知关键词负例。

库存 **12 个消息族**均使用明确 requestType/responseType/initiator 映射，
在相同合成时序形状上做跨实现 byte 对照；其中 11 个 client 发起、1 个 server 发起。
这些是**消息映射和归约**测试，不是各操作的完整线上语义实现/互操作/真实性验证。

[首轮失败](development-failure-v1-20261007.json)保留三个源码完整 Base64/hash：
16 项 / 40.740 秒 / exit 1 / 1 failure，错误出在 surrogate 负例经过
Python→JavaScript 字符串转义后变成 U+FFFD，没有把原始 JSON escape bytes 送入解析器。
改用明确 hex bytes 构造，保留拒绝断言，未放宽解析器；
随后 16 项 / 40.214 秒 / exit 0 / OK。
扩展库存与真实 subprocess 观察后，完整终态见最终报告。
这些独立开发快照不可加作一次套件或科学样本数。

## 不提升的门禁与下一步

13 个资格字段在 root/block 始终 false：
hostEvidenceQualified、faultStratumSemanticsVerified、sourceStratumExecutionVerified、
blockIndependenceVerified、statisticalClaimQualified、approvalVerified、
productionMigrationComplete、d11LatchPolicyQualified、executionAuthenticated、
rawLedgerSnapshotAtomic、timestampSamplingPlacementVerified、lossAttributionVerified、
manifestBoundToRawLedger。

旧 Profile 的 semanticDecisionMonoNs 与旧 Schema completionMonoNs 常量冲突仍保留；
只验证隔离消费 Schema，oldProfileSchemaCompatible=false。
两种实现一致允许“semantic 指标通过，但 terminal event 晚于 operation deadline”；
这**不**验证原子 latch、完整四阶段协商、资源锁存/发布、跨端终态一致或真实时间上界。
[R2+L2 待决卡](../6g-rdinp-v0.5-reliability-candidate/LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)
未获批准；D1–D11 不擅自关闭。
V0.4 Day60 的[单方向初始丢包勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)
仍有效，不把合成一致性改称真实双向网络资格。

本轮未接通新 block→execution-row→evaluation 聚合，不替代完整计划分母、
MISSING_EVIDENCE/独立单元/统计资格。下一步在新版本中将新 block 与原始 input bundle
接入七字段 evaluation，逐项重验来源和两实现结果，保留缺证据分母。
远端、正式矩阵、实验重跑、部署、生产 Schema/线上枚举、sudo/namespace 均未操作。
[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍 approved=false、
protocolDecisionFrozen=false、formalHostRunAllowed=false。全目标保持 active。

