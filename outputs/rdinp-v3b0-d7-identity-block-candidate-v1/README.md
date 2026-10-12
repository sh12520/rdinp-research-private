# D7 原始账本到 block 候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[最终目标](../rdinp-final-goal-v1-20260924.md)、生产合同和旧快照不变。
本目录接续 [原始身份候选](../rdinp-v3b0-d7-ledger-identity-candidate-v1/README.md)，
直接消费新 JSONL bytes，不删身份字段、不重新编码为旧 ledger/block DTO。

## 接口和输出

[builder](d7_identity_block_v1.py)的 13 个参数均必填：

```python
build_identity_block_bytes(
    schedule_raw, registry_raw, plan_raw, identity_raw,
    client_raw, server_raw,
    expected_registry_sha256, expected_plan_sha256,
    expected_client_sha256, expected_server_sha256,
    source_inputs_raw, preregistration_raw, logical_operation_id)
```

先复制并校验三组来源 bytes 的 map，再将同一份私有 map 交给原始 audit；
所有输入源先与 schedule/registry/plan、完整 claim 及四个外部摘要绑定。
显式 logical_operation_id 不能由调用者换成不同操作。
Profile/inventory/两个 Profile Schema 在本轮消费中捕获为确切 bytes，
对捕获 bytes 重验 pin，解析、验证及输出来源 hash 使用同一份捕获。
这不是文件系统原子快照/执行认证或批准证明。

[closed block Schema](d7-identity-block-v1-candidate.schema.json)有 30 个必填顶层字段。
plannedKey 保留全部七字段，sourceBindings 的 11 个摘要绑定
schedule、registry、plan、完整 claim、client/server 原始 JSONL、
timing Profile、旧 Profile 来源 Schema、新消费 Schema、inventory、preregistration。
sourceEventIds、sendAttempts、acceptedResponse、双方 terminal 引用**新原始行**的 ID；
不复用旧投影行 hash。输出 result 与非空/空 violations 在 Schema 中互相约束。

本接口仅有 bytes ledger 和调用者外部摘要，没有证据 manifest 输入：
rawLedgerBindingMode 固定 EXPLICIT_CALLER_DIGESTS_NOT_MANIFEST_ATTESTATION，
manifestBoundToRawLedger=false。不能借用旧 fixture 的 manifest 证明新 bytes 已在其中。

## 精确内容配对和操作归约

库存 inventory 明确选 request/response 类型和 CLIENT/SERVER 发起方向；
合成测试覆盖 probe 与 server 发起 transfer_chunk，不隐式映射 V0.5 INTENT。
先校验全部七字段与 raw source digest、两个 endpoint 的本地上下文和内部时间次序。
请求按 attempt/payload digest/bytes，响应按 response-messageAttempt、
responseToAttempt/request digest/response digest/bytes 唯一配对。
同一端重复键拒绝；响应还须绑定唯一已发送请求，并在该端的对应请求事件后。
这只是记录的身份/内容/局部次序配对，不是对网络消息语义、验签或真实采样的独立证明。

所有 successful request attempts 连续从 1 开始，不超过固定合成 Profile 的 A=9。
每个后续 attempt 须有前一个 send 对应的唯一 RTO，满足 deadline=prior send return+RTO，
callback≤next call start、事件顺序 prior send<RTO<next send。
每个 endpoint 只允许一个末尾 terminal 记录，不能有后续事件；
发起端 COMPLETED 需唯一 accepted response，FAILED 不能同时 accepted。
当前归约不支持 peer RTO、local send failure、重复包/不完整配对等扩展轨迹；
失败不等于这些在线协议情形已禁止或其终态语义获批。

未配上的记录抛出内部类型 MissingEndpointEvidence，返回 missingEvidence=true，
**不发布 block**，不推断请求/响应丢失原因。调用者错误文字中出现同名标记
不能伪造该分类。其他形状、来源、上下文、重试或内容错误同样不发布部分 block。
未来聚合器须保留计划分母和 MISSING_EVIDENCE，不能把缺失 input 当作成功样本。

## 指标沿用旧语义，不提升 D11

D = next successful send return − prior RTO deadline，
R = accepted response semantic decision − matched send return。
D/Rmax caps 与 RTO/strictA9Margin 必须等于现有**固定合成** Profile 的原始值。
start 为 first send return；immutable deadline=start+A*RTO；
send≥deadline 和 semantic decision≥min(matched send+RTO,operation deadline) 为 violation。
cap 等号允许，严格截止等号失败。最少 retry transitions 不足、
终态 FAILED、terminal semantic 不在登记列表等得到 SYNTHETIC_FAIL，
而不是删出计划分母。本地 syntax/内容门禁通过不代表科学 claim 资格通过。

终态 eventMonoNs 保留为记录，**不**默认是已认证的原子 latch。
测试明确展示 semantic 指标通过但 terminal event 在总截止之后仍得到
本指标的 SYNTHETIC_PASS，而 d11LatchPolicyQualified=false。
因此不能用本 block 声称整个协商在截止前锁存/发布或跨端一致；
[R2+L2 待决卡](../6g-rdinp-v0.5-reliability-candidate/LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)
及 D11 生命周期/存储/终态端点仍未关闭。

## 本轮发现并保留的 Profile 常量冲突

[旧 Profile](../rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json)
的 responseAcceptanceRule 使用 semanticDecisionMonoNs；
[旧 Schema](../rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json)
对应 const 使用 completionMonoNs。当前两份固定 bytes 不满足该旧常量。
历史 builder 使用其固定参数，并不意味着旧 Profile Schema 验证通过。

[首轮 7 failures](development-failure-v1-20261007.json)保留两个源码完整 Base64/hash。
本轮未改写旧 Profile/Schema，也未删除 const 或将 completion 任意解释为 latch。
新增 [隔离消费 Schema](semantic-profile-consumption-v1-candidate.schema.json)，
明确只接受 SYNTHETIC_ONLY/NOT_HOST_QUALIFIED、现有 semantic-decision 字面合同，
其它参数/闭合字段约束保留。new block 明确携带旧、新两组 Schema hash；
外层 oldProfileSchemaCompatible=false，profileConsumptionSchemaValidated=true。
这是本地消费候选，不是生产修订、D11 选择或旧合同整体闭合。

## 验证与后续

[测试](test_d7_identity_block_v1.py)最终 **13 项 / 10.741 秒 / exit 0 / OK**；
[报告](test-report-v1-20261007.json)记录源码 pins、首轮失败与中间验证。
包含新 raw bytes 到 block 的完整 ID 绑定、与独立旧本地 fixture builder 的数值对照、
D/minimum/Rmax/严格截止边界、FAILED 与晚 terminal 反例、缺配对/重复/大小/引用/
message family/peer 因果/重试/terminal 错误、私有来源 mutation、子 audit 资格提升、
所有四个直接依赖 pin 漂移，以及显式库存 server 发起方向。
旧 builder 仅在一个独立 synthetic baseline 对照中实际调用，
没有把新 bytes 投影进去，没有重跑旧套件或真实实验。
没有 Node 对新 raw→block 的独立复算，不能声称跨运行时 block 等价证明完成。

13 个固定 false 字段为 hostEvidenceQualified、faultStratumSemanticsVerified、
sourceStratumExecutionVerified、blockIndependenceVerified、statisticalClaimQualified、
approvalVerified、productionMigrationComplete、d11LatchPolicyQualified、
executionAuthenticated、rawLedgerSnapshotAtomic、timestampSamplingPlacementVerified、
lossAttributionVerified、manifestBoundToRawLedger。
localTimingRecomputed/endpointPayloadRecordsPaired 只描述本地声明数据计算。
真正的 fault/capture/trust、源采样和 M/N/独立性、D/Rmax/资源/主机资格仍缺失。

本 block 格式尚未接入 [旧 execution-row 候选](../rdinp-v3b0-d7-executor-candidate-v1/README.md)
的旧 child DTO 或 v3 evaluation 聚合，不能直接声称整个执行链迁移完成。
下一步先做独立运行时新 raw→block 复算，再版本化统一块输入与七字段 evaluation
并保持缺证据分母。513/历史 D7 22/execution 10/raw 11/block 13 是独立快照，
不能加作一次完整套件。132/7/34/12 个历史 report pins 均复核未变。
[批准](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍 false；
[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)和完整目标不变。
无远端、部署、端点/relay/正式实验/sudo/namespace；生产 Schema/线上枚举未修改。
