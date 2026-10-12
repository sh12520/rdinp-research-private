# RDINP V3-B0 双端操作事件关联契约（候选草案）

状态：synthetic-only 的带外证据处理契约；不是 6G-RDINP wire protocol，也不是对网络丢包、时钟精度或主机资格的证明。实现：`join_rdinp_v3b0_endpoint_operation_ledgers.py`；当前方向修正后的测试快照：`rdinp-v3b0-clock-qualification-v3-endpoint-operation-join-check-v4-20260924.json`，12/12。

## 1. 先验证，再关联

输入是 client 与 server 的独立 JSONL endpoint ledger。每份先经严格 parser 验证 UTF-8/canonical bytes、闭合 event schema、连续 record index、哈希链、单调时间顺序和单账本 stream identity；只有两份都有效，joiner 才处理目标 `logicalOperationId`。

跨端必须严格相等的逻辑身份字段为：

```text
studyRunId + attemptOrdinal + independentBlockId + runtimeStratumId
+ operationClassId + initiator + logicalOperationId
```

endpointRole 必须分别为 CLIENT/SERVER，initiator 和 request/response 类型须符合冻结 operation inventory。两端 `localClockDomainId` 必须分别声明且不能相同；任何情况下都不跨主机相减 monotonic timestamp。当前 joiner 只接受一个逻辑 operation 两份 ledger，不根据时间最近邻或文件排列作模糊配对。

## 2. 报文内容关联

根据 inventory 的 requestType/responseType，按以下身份/摘要键建立多重集：

1. 发起端 `DATAGRAM_SEND_SUCCEEDED` request 与对端 `DATAGRAM_RECEIVE_PROCESSED` request：`messageAttempt + payloadSha256`；request 的 `requestPayloadSha256` 也必须等于该 payload 摘要。
2. 对端 response send 与发起端 response receive：`responseToAttempt + requestPayloadSha256 + payloadSha256`。response 所带 request 摘要还必须匹配该 attempt 的唯一发起端 request payload 摘要。

同键多行属于歧义重复，不用 set 投影或任意顺序去重；同一 attempt 的 payload 不同是冲突。未来 wire envelope 应提供不可复用的 datagram/event identity，以区分确实发生的重复副本与采集器重复记账；在 identity 不足前只能 fail closed。

## 3. 缺失与因果边界

单侧记录有而另一侧无对应行时，结果将它记为 `NO_COUNTERPART_RECORD_CAUSE_UNKNOWN`，令 `endpointRecordPairingComplete=false`，但不擅自归为网络丢包。原因可能是实际传输丢失、relay/捕获缺口、接收端日志失败或证据缺项；需要独立 relay/capture 记录和冻结的故障注入计划才能归因。仅终态行而没有 request send 时不能 vacuous-pass。

配对完整只说明两个端点账本里出现的相应事件身份与 payload 摘要一一对应。它不证明账本采样位置真实、报文经过了物理/无线链路、注入器触发、未记录事件不存在，或统计独立性。输出始终 `lossAttributionVerified=false`、`crossHostMonotonicSubtractionPerformed=false`、`hostEvidenceQualified=false`。

## 4. 当前实现边界与下一步

当前实现通过12项正反例验证共享身份、endpoint role、请求/响应摘要、重复身份歧义、缺失 counterpart 的 cause-unknown 处理以及不同单调时钟域；这些用例只使用合成账本。单端 operation reducer 与该 joiner 已接入 manifest-bound raw-ledger-to-block builder `build_rdinp_v3b0_operation_timing_block.py`；端到端合成快照 `rdinp-v3b0-clock-qualification-v3-block-builder-check-v2-20260924.json` 为6/6。该 builder 在账本双端配对不完整时拒绝生成 block，但尚未接入计划级 missing-block 分母聚合。

计划键集对账候选已实现于 `aggregate_rdinp_v3b0_block_plan.py`，当前合成快照 `rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v2-20260924.json` 为15/15；它可把完全缺失、重复、未配对、未注册及不可评估键保留为显式状态，但不计算统计量或资格。下一步须冻结 machine-readable preregistration claim table，并让 block builder 从注册表而非调用者单独输入中解析并核对 claim/profile/hash；再把该键集与真实 evidence evaluation rows 连通。此后仍需独立 relay/PCAP 多重集关联、目标主机采样位置审查和外部界/抽样独立性审查，才能准备新的资格包。本文件与合成测试不授权任何服务器/Windows 实验。
