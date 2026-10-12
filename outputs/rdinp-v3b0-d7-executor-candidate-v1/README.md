# D7 执行结果身份透传候选 v1

2026-10-07。仅本地候选，状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
不替换旧实现、Schema、枚举、原始证据或 [D7 v3](../rdinp-v3b0-d7-registry-v3-candidate/README.md)。
[最终目标](../rdinp-final-goal-v1-20260924.md)和
[兼容缺口](../rdinp-v05-d7-executor-identity-compatibility-audit-v1-20261007.json)保持原样。

## 本轮推进

[实现](d7_executor_v1.py)把完整候选 registered claim 交给实际旧本地 raw-ledger builder，
不剥离 stratumId/faultStratumId，不走要求旧 FROZEN registry 的 resolver。
把完整 claim 的规范序列化 SHA-256 与 child 返回的 claimInputSha256 比较，
并以 [闭合 execution-row Schema](d7-execution-row-v1-candidate.schema.json) 保存七字段 key、
来源 digest 和精确编码的 child diagnostics；其后生成既有 v3 evaluation。

七字段为 claimId、operationClassId、stratumId、runtimeStratumId、faultStratumId、
claimMetric、independentBlockId。旧 blockRecord 只有其中五字段，
新增两个字段保存在外层，不能假称旧 block/原始账本已获得它们。
完整 claim 的 digest 使用 sort_keys、ensure_ascii=False、紧凑 JSON、无换行；
registry/plan/schedule/preregistration 的来源比较则使用原始精确 bytes。

## 接口与失败合同

`build_execution_row_bytes` 有 13 个必填参数：

```python
build_execution_row_bytes(
    schedule_raw, registry_raw, plan_raw, identity_raw,
    expected_registry_sha256, expected_plan_sha256, evidence_root,
    expected_manifest_sha256, client_path, server_path, logical_operation_id,
    source_inputs_raw, preregistration_raw)
```

`aggregate_execution_rows_bytes` 有 8 个必填参数：

```python
aggregate_execution_rows_bytes(
    schedule_raw, registry_raw, plan_raw, rows_raw,
    expected_registry_sha256, expected_plan_sha256,
    source_inputs_raw, preregistration_raw)
```

raw 参数须为 bytes；source_inputs_raw 明确提供 schedule 声明的三组 path→原始 bytes，
preregistration_raw 必须匹配实际旧预注册来源的 hash，而非自行伪造“批准”内容。
外部 registry/plan hash 必填，但 hash 本身不是授权或执行证明。
API 入口核对 20 个直接依赖 pin 和加载模块来源；源 bytes 字典先私有复制，
最终 identity audit 使用同一份复制，调用者后续 mutation 不影响本次 audit。
这不保证账本文件的原子快照，也不是跨线程可变源的全面证明。

JSON 输入单项 16 MiB、plan/rows 上限 4096，拒绝重复字段、非法 UTF-8、surrogate、
浮点数/NaN/Infinity 和超出 JS 安全整数范围的 JSON 整数。
这些为隔离候选的容量约束，不是线上性能参数的批准值。
child diagnostics 须符合 12 字段精确形状、旧 closed block Schema、完整 claim digest、
五字段 block identity、manifest/reduction/join gates 和严格布尔 verdict。
外层 row 为 19 个必填字段；child bytes 采用规范 Base64 并校验 SHA-256。
拒绝未知/重复七字段 key、错误来源、删字段 fallback、伪造 MISSING executor row 和资格提升。
非法 row 不发布部分 evaluation；失败 build 不返回 row/rowRaw。

本地 child 可评估且 claimPass=false 得到 SYNTHETIC_FAIL，而非数据门禁失败。
缺少执行 row 的计划 key 保留 MISSING_EVIDENCE，仍计入完整计划分母；
两个实际临时 block rows 对四个 planned keys 的测试为 2 PASS + 2 MISSING。
逆序 rows 的 evaluationRaw 一致；rowBindings 按输入顺序保留，不宣称整个返回对象顺序无关。

## 独立验证和限制

[测试](test_d7_executor_v1.py)使用临时本地 manifest/client/server fixtures 调用实际 builder。
[报告](test-report-v1-20261007.json)记录最终 **10 项 / 10.779 秒 / exit 0 / OK**；
先前 9 项开发通过另行记录。最终 10 项还实际启动 Node identity auditor：
生成 evaluation 通过，改写 faultStratumId 或 qualified=true 均 exit 1。
Node 独立检查七字段链、closed Schema、source bytes 和预注册 digest，
**不**独立重算旧 raw-ledger metrics、构建执行 row 或证明 timing/resource/并发正确性。
负例中的 child mocks 与有限单元断言不是独立科学样本。

八个固定 false 门禁为 hostEvidenceQualified、faultStratumSemanticsVerified、
sourceStratumExecutionVerified、blockIndependenceVerified、statisticalClaimQualified、
approvalVerified、productionMigrationComplete、d11LatchPolicyQualified。
executionAuthenticated、rawLedgerSnapshotAtomic、statisticalConclusionComputed 也不成立。
调用者可提供自洽的重新编码 diagnostics；聚合检查一致性不证明它来自真实执行。

旧原始账本没有记录 stratumId/faultStratumId，所以新增字段仅为已注册声明的透传；
不证明运行了声明的 fault，也不证明两块或两个 stratum 独立。
旧 SUCCESSFUL_RESPONSE_LATENCY 终点为 semantic decision，不能升级为
[D11 晚回复 R2+L2](../6g-rdinp-v0.5-reliability-candidate/LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)
原子 latch 截止结论；该分支继续待决。
不将 V0.5 INTENT 自动映射为 V3-B0 PROBE。
[V0.4 双向丢包勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)不被本轮更改。

原候选目录 513 项全回归、D7 v3 历史 22 项与本目录 10 项是不同快照/范围。
本轮没有重跑旧 suites，不能把计数相加为一次“完整 523 项测试”。
132 个历史全回归 pins、7 个 D7 v3 pins 均复核未变。
D7 v2/v3 未获批冻结；D1–D11、真实 D/Rmax/clock/trust/capture/resource
与正式跨主机资格仍开放。未访问远端、部署、启动端点/relay/正式实验或 sudo/namespace。

下一步可做本地新原始账本身份候选与对照测试，或者独立 execution-row projection。
生产采集/统计分层和样本独立性设计须负责人决定，并保留“声明”与“观察”边界。
