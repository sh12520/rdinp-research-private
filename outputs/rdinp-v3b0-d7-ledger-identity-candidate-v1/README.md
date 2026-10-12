# D7 原始账本身份候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
本目录为隔离原始记录格式/解析候选，不修改
[旧 event Schema](../rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json)、
[执行结果透传候选](../rdinp-v3b0-d7-executor-candidate-v1/README.md)或生产代码。
[最终目标](../rdinp-final-goal-v1-20260924.md)的真实资格与负责人门禁保持开放。

## 新原始行合同

[42 字段 closed Schema](d7-timing-event-v1-candidate.schema.json)复制并保留旧
事件形状、五种 eventType、字段边界与分支约束；在隔离版本中新增 claimId、
stratumId、faultStratumId、claimMetric、三组 schedule/registry/plan bytes hash、
完整 claim-input digest、固定资格状态和 identityBindingKind。
已有 operationClassId/runtimeStratumId/independentBlockId 与新增字段组成完整七字段。
每一行都必须含有它们；没有旧账本自动补字段或默认值 fallback。

schemaVersion 固定为 RDINP-D7-TIMING-EVENT-V1-CANDIDATE，
canonicalizationId 固定为 RDINP-D7-CJSON-1。
JSON 行采用 UTF-8、sort_keys、紧凑 separators、ensure_ascii=False、无行内多余空白。
recordSha256 为删除自身 recordSha256 后的完整规范行 SHA-256，
因此身份、全部来源 digest 和 previousRecordSha256 均在 preimage 内；
第一行 previous 为全零，recordIndex 从零连续递增，后一行引用前一行完整摘要。
每行 LF、整个文件恰好以末行 LF 结束，不接受 BOM/CR/空行。

identityBindingKind 固定为 REGISTERED_DECLARATION_NOT_ATTESTATION。
这表示原始 bytes **声明**登记上下文，不表示真实采集来源被认证，
也不把声明 fault 与实际丢包、relay 注入或执行故障等同。

## 字节接口

[解析器](d7_ledger_identity_v1.py)只有一个公开 audit，12 个参数均必填：

```python
audit_identity_endpoint_ledgers_bytes(
    schedule_raw, registry_raw, plan_raw, identity_raw,
    client_raw, server_raw,
    expected_registry_sha256, expected_plan_sha256,
    expected_client_sha256, expected_server_sha256,
    source_inputs_raw, preregistration_raw)
```

raw 为确切 bytes；四个 external digest 必须是 64 位小写十六进制字符串，
其中 client/server 比较原始完整 JSONL bytes，不由 API 默认计算替代。
source_inputs_raw 和 preregistration_raw 仍按旧执行候选的独立三组来源 bytes
与实际预注册 hash 检查。hash 来源本身不构成批准、执行签证或真实主机信任。

直接 pin 三个依赖：隔离执行 gate、旧 Schema、新 Schema；
gate 的 20 个 pins 与模块来源检查继续在每次 audit 中执行。
新旧原始格式互不兼容：旧 parser 会拒绝新增字段，新 parser 会拒绝缺失字段；
不调用旧 builder、joiner、reducer，不删字段投影或重新哈希伪装为旧证据。

每个 endpoint 的全部行必须与选定计划 key 和完整 claim digest/三组来源 digest
逐字段一致，并保持 studyRunId、attemptOrdinal、logicalOperationId、initiator、
localClockDomainId 不变，endpointRole 与 CLIENT/SERVER 输入位置一致。
两个 endpoint 的 run/attempt/operation/initiator 声明必须一致；
initiator 还需匹配注册 claim。不要求两个本地时钟值、域名或偏移相同。
同一 runtime/fault 下不同 source stratum/claim 不能复用现有行成为另一计划 key。

本地时间次序仅检查旧语义范围：send call≤return=event、failed call≤event、
receive≤semantic decision≤event、RTO deadline≤callback=event，
以及本 endpoint 的 event 时间不递减。没有跨时钟差值推断。
延续旧 semantic-decision 字段，不自动实施尚待决的 D11 atomic-latch 合同。

输入上限每 ledger 16 MiB、每 ledger 4096 行；重复 JSON 字段、
surrogate/非法 UTF-8、浮点数/非有限值、JS 不安全 JSON 整数拒绝。
纳秒仍为旧 Schema 的规范十进制字符串。这些是本地候选容量，不是批准参数。
只在两个 ledger 全部通过后一次性返回保留所有新字段的 clientRows/serverRows、
摘要、事件 ID 和 audit；任一错误不发布部分 rows/audits/plannedKey。

## 验证结果与未闭合项

[测试](test_d7_ledger_identity_v1.py)用显式标记的 synthetic event templates 构造
5 行 client + 4 行 server，校验新 raw bytes，不读取真实网络归档。
[最终报告](test-report-v1-20261007.json)：**11 项 / 11.945 秒 / exit 0 / OK**。
覆盖七字段各自重哈希漂移、来源/claim hash、链与连续 index、source stratum
不合并、run/op/initiator/clock 漂移、时间顺序、旧/新格式互斥、
资格提升、closed shape、编码/容量/数字边界、三依赖 pin 漂移。
没有独立 Node 原始解析器；不得宣称本格式跨运行时验证已完成。

[首轮失败证据](development-failure-v1-20261007.json)保留 11 项 / 11.951 秒 /
1 failure，以及原测试源码的确切 Base64 和 hash。
原因是辅助函数把显式 None 当作自动 hash sentinel，并未将负例送达 API；
修复仅将 sentinel 改为私有 object，不修改 runtime、减弱检查或删除断言。

八个资格 gates 与 executionAuthenticated、rawLedgerSnapshotAtomic、
timestampSamplingPlacementVerified、endpointPayloadJoinVerified、
statisticalConclusionComputed 均固定 false。valid=true 只是原始声明/链/
来源 bytes 和内部顺序一致，不是 payload 配对、完整操作/截止/统计/真实故障证明。
缺少事件、完整 operation reduction、资源效果与终态一致性仍需后续验证；
本 audit 不把 MISSING EVIDENCE 改为科学成功。

[执行结果候选](../rdinp-v3b0-d7-executor-candidate-v1/README.md)仍使用旧 ledger builder，
本格式尚未接入其 raw-ledger→block→execution-row→evaluation 全链。
下一步须版本化 builder/block 显式消费新 raw bytes、保留完整身份与 source digest，
而非绕过新 parser 或仅补外层字段；之后再做独立运行时对照。
真实采样/信任、fault 执行绑定、M/N、block 独立性和生产迁移依赖负责人/新证据。

513 项全回归、D7 v3 历史 22 项、执行候选 10 项、本目录 11 项为独立快照；
本轮未重跑旧套件，不能加总为一次完整测试。各历史来源 pins 已复核未变。
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍 false；
[V0.4 双向丢包勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)不变。
无远端/部署/端点/relay/正式实验/sudo/namespace，生产 Schema/线上枚举未修改。
