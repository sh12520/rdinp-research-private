# RDINP V3-B0 计划键集与 block 对账契约（候选草案 v1，已被 v2 取代）

历史版本提示：v1 曾接受 evaluation 中的 `registeredClaimBoundToPreregistration` 布尔字段，聚合器不能独立验证其来源。请勿用于新的实现或审计；当前候选以 [`v2 契约`](rdinp-v3b0-operation-block-plan-aggregation-contract-draft-v2-20260924.md) 为准。此文件保留用于记录设计演进。

状态：本地候选；仅覆盖预注册 claim × independent-block 键的完整性对账，不是资格报告、统计推断器或主机资格证据。Schema：`rdinp-v3b0-operation-block-plan.schema.json`；实现：`aggregate_rdinp_v3b0_block_plan.py`；合成测试：`test_rdinp_v3b0_block_plan_aggregator.py`；当前快照：`rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v2-20260924.json`，15/15。

## 1. 输入与不可变绑定

计划 JSON 必须是闭合对象，`planStatus` 必须为 `FROZEN`，并枚举每个 claim 的 operation、runtime stratum、metric、参数摘要、最小 retry transition 数及完整 `independentBlockIds`。计划字节和 evaluation JSONL 字节都必须通过调用者从冻结注册材料独立取得的预期 SHA-256；只在计划对象内部自报摘要不算外部绑定。JSON 重复属性、非标准常量、草案计划、重复 claim/block 键和非法纳秒字符串均 fail closed。

期望键为 `(claimId, runtimeStratumId, independentBlockId)`。evaluation JSONL 每行至少给出完全相同的 `plannedKey` 与 block builder 结果。若 builder 不能生成 block（例如双端账本缺少 counterpart），该行仍须保留计划键并携带失败结果；否则聚合器会将其标为 `MISSING`，不会从计划分母中删除。

## 2. 结果状态与门禁

每个冻结键必须唯一落入下列状态之一：

- `PASS`：builder 可评估，block 身份/注册参数一致，manifest 有效、原始事件已交叉核对、claim 已绑定预注册且时序断言通过；
- `VIOLATION`：同样具备完整、可评估、注册绑定的证据，但时序/终态 claim 失败。该结果仍可进入后续预注册统计计算；
- `MISSING`、`DUPLICATE`、`UNEVALUABLE`、`EVIDENCE_INCOMPLETE`、`CLAIM_BINDING_MISSING`、`IDENTITY_OR_BINDING_MISMATCH`：不冒充 PASS，也不作为可直接统计的已观察独立单位；计划完整性 gate 失败，资格状态只能是未资格/需补证，不能缩小 N。

预期集之外的键使 `valid=false`。`analysisEligible=true` 只表示每个计划键有且只有一个可评估、已绑定结果（PASS 或 VIOLATION）；它不意味着所有 claim 通过。`allRegisteredBlockClaimsPass` 才表示每键均 PASS。本工具固定 `hostEvidenceQualified=false`、`statisticalQualificationComputed=false`；不计算 `p/c/M/N`、置信区间或独立性，也不决定缺失数据在最终统计 estimand 中应如何编码。该规则须先由研究负责人写入完整预注册并冻结。

## 3. 当前集成阻塞

当前 raw-ledger builder 仍输出 `registeredClaimBoundToPreregistration=false`，因为 claim JSON 尚由调用方传入；因此真实接入时会落入 `CLAIM_BINDING_MISSING`，即使单块时序算术通过也不能 `PASS`。当前 preregistration 仍是未冻结 Markdown 草案，`p/c/M/N`、独立 block 定义、分层、最坏 A=9 retry 覆盖及统计或外部硬界路线未选定。本计划 schema 与 fixture 不声称这些选择已经完成，也不授权服务器或 Windows 正式试验。

下一步依赖研究负责人冻结 machine-readable claim table 与完整计划键集，并让 builder 从该材料解析 claim、验证计划/profile/inventory 摘要。之后才可将原始 endpoint/capture/relay 证据按计划键输入本候选聚合器；仍须加 PCAP/relay 因果关联、主机采样点/代码审查、独立性与外部硬界审查，才能讨论资格报告。
