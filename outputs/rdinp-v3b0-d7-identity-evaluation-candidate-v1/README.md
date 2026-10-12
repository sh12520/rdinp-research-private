# D7 原始输入绑定的七字段 evaluation 候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、生产合同及历史证据保持不变。

## 已接通的本地链

登记 schedule/registry→完整七字段 plan→新原始账本→独立 Python/Node block→
**新版本完整 evaluation**。不再仅接收调用者的 block/result 或旧 builder 诊断。
[Python 聚合器](aggregate_raw_bundles_v1.py)与
[Node 聚合器](aggregate_raw_bundles_node_v1.js)分别读取同一份原始输入包，
重算新 block，并比较最终 evaluation 的完整 canonical bytes。
Node 不调用 Python；每个完整 block 由其
[独立 raw-to-block 实现](../rdinp-v3b0-d7-identity-node-candidate-v1/README.md)计算。

Python 另对结果生成**七字段 identity coverage view**，用既有 v3 checker
审计 registry→plan→evaluation 的身份多重集。
该 view 不携带指标，也不是旧 raw/block DTO 投影；本目录新 evaluation 才是完整来源输出。
Node 对完整 plan 做固定 Schema/源 bytes 检查，逐槽构造自身 evaluation。
空提交也须实际审计来源、预注册和完整计划，而不是返回预先写好的成功结果。

## 9 参数接口与闭合 Schema

```python
aggregate_input_bundles_bytes(
    schedule_raw, registry_raw, plan_raw, bundles_raw,
    expected_registry_sha256, expected_plan_sha256, expected_bundles_sha256,
    source_inputs_raw, preregistration_raw)
```

全部必填；来源 bytes map 在第一轮校验时私有复制。
三份源输入必须与 schedule 中的 path/SHA 完全一致；
预注册必须是固定实际来源 bytes，不能另供假文档并重新填写摘要。
registry/plan/collection 都要有外部精确摘要，不能仅用内部自报摘要证明身份。

[输入 Schema](raw-input-bundles-v1-candidate.schema.json)是闭合 bundle 数组：
每项必含 plannedKey（全部七字段）、logicalOperationId、clientLedgerBase64、
serverLedgerBase64、expectedClientSha256、expectedServerSha256、
recordedBlockBase64、recordedBlockSha256。
最后两项均 null 表示没有保存的 block，不表示 raw 缺失；仍会实际重算。
非 null 时必须成对，且保存的**精确 bytes/SHA**须与本轮 raw 重算完全相同。
伪造 result、metrics、event/source、资格字段、旧投影 block、非 canonical 保存 bytes
不能通过；重复提交同一个七字段 key 或计划外 key 拒绝整批。

[输出 Schema](raw-bound-evaluation-v1-candidate.schema.json)闭合 root/entries/counts/source。
root 的 7 个来源摘要绑定 schedule/registry/plan、**原 collection bytes**、预注册、
输入 Schema 与新 evaluation Schema。
每个槽保留完整七字段 key；完整项再保存新 block SHA 和原 block 的 11 个 sourceBindings。
root 不是生产批准或发布 manifest。

Node stdin 为对应的闭合九字段 bytes transport：
scheduleBase64、registryBase64、planBase64、inputBundlesBase64、preregistrationBase64、
expectedRegistrySha256、expectedPlanSha256、expectedInputBundlesSha256、sourceInputsBase64。
可单独运行并输出 evaluationRawBase64/SHA；主 Python 接口必须调用实际 Node，
没有缺 Node 时的 fallback。来源/pin/Node 失败、不同 bytes 或诊断门禁缺失均不发布评价。

## 不能混淆的三类 evidence 状态

- ABSENT_BUNDLE：该计划 key 未提交；result=MISSING_EVIDENCE，所有条目证据引用 null。
- INCOMPLETE_ENDPOINT_RECORDS：双方账本的原 bytes、身份、局部时间等有效，
  但实际 payload record set 未唯一配齐。result=MISSING_EVIDENCE；
  保留 canonicalInputBundleSha256 与双方原 ledger SHA，block 引用为 null，
  missingEvidenceCause 固定 UNMATCHED_ENDPOINT_RECORDS_CAUSE_UNKNOWN。
- RECOMPUTED_BLOCK：完整重算，result 只能 SYNTHETIC_PASS 或 SYNTHETIC_FAIL；
  保存 block 摘要/完整来源。是否存在保存 block 另由 recordedBlockCompared 区分。

未配记录只接受实际 block reducer 的内部 typed missing 分类；
**格式错误、错误源摘要、重复/计划外身份、未知消息族、错误时序或损坏 raw**
不是可静默删掉的 missing sample，而是拒绝整次聚合。
完全缺失 endpoint bytes 应由未提交 bundle 表达；不能将空/非法 ledger 冒充已验证缺包。
部分输入非法时不发布已有合法项的半份 evaluation。

allSubmittedBundlesAudited 与 allSubmittedBundlesRecomputed 严格区分。
前者为 true 表示全部提交已走过审计；后者仅在每个提交都形成完整 block 时为 true。
completeBlockCount 单独记录；无提交时后者为 vacuous true，count=0，不存在 block 证据。
Node 诊断三项与评价条目数量再次对照，不能把未配完整的账本叫作已重算 block。

## 分母、身份及字节来源

每个 plan key 恰有一个结果槽，plannedDenominator=全部计划 key 数；
PASS+FAIL+MISSING=plannedDenominator，未提交/不完整证据不会缩小分母。
minimum retry/FAILED/cap/strict semantic cutoff 等完整失败保留 SYNTHETIC_FAIL，
不改成 missing 或排除样本。
相同 runtimeStratumId/faultStratumId 下不同 stratumId/claimId 保留不同槽；
source stratum、fault、metric 和 independentBlockId 从原 raw 到评价不丢失。

canonicalInputBundleSha256 指**解析后 bundle 的 canonical bytes**，
不是 collection 中某个 substring；原 collection 的 byte SHA 单独固定。
所以调整输入顺序/合法 JSON whitespace 会改变 source collection SHA 和最终评价 SHA，
而排序后的身份槽及其 block 来源不变。不是隐藏重编码原 ledger；
原 JSONL 和保存 block 始终按精确 bytes 绑定。

每份 input/collection≤16 MiB，最多 4096 bundle 和计划槽；
这些是本地候选容量，不是科学 M/N/独立单位或线上参数冻结。
Schema 验证不替代运行时完整多重集、counts 加总和精确来源检查。
异步主机/文件系统原子性、验签、capture 和真实执行均未证明。

## 验证、观察勘误与后续

[21 项测试源码](test_raw_bound_evaluation_v1.py)、
[真实调用观察器](run_local_conformance_v1.py)、
[最终报告](test-report-v1-20261007.json)、
[最终运行记录](local-run-v2-20261007.json)保存本轮终态和 source pins。
覆盖共享 runtime/fault 的两个 source strata、完整分母、全 missing、
无保存 block 的真实重算、source order/whitespace、完整失败、typed incomplete、
不完整账本携带 stale block、错 stratum raw 复用、重复/计划外/损坏/伪造/
额外字段/重复键/浮点/unsafe integer/UTF-8/source/外部摘要、
私有来源 mutation、子层 qualification/pin/Node 诊断差异及无 Node 的 fail-closed。

补充验证 D-only / Rmax-only 注册身份；Rmax-only 一次成功响应可没有 retry，
而 D 槽仍遵从自己的最低 retry 条件。不是为负责人选择联合或分离统计 claim。
“semantic 指标通过但 terminal 晚于 deadline”保持 d11LatchPolicyQualified=false；
旧 Profile/Schema 常量冲突不因聚合通过而消失。

首轮 17 项 / 43.458 秒 / exit 0 是未保存最终观察器的开发检查。
扩展后 20 项 / 48.982 秒 / exit 0 时，观察器仍筛选旧 kind 标签：
[原始 checkpoint](local-run-checkpoint-v1-20261007.json)与
[观察勘误](development-observation-erratum-v1-20261007.json)保留完整记录、
错误汇总、重新计算的汇总及观察器完整源码 Base64/hash。
unit assertions 通过不代表 counter summary 正确；该 checkpoint 不是最终计数证据。
修正选择器并加入零 CLI/未知标签 guard 后，完整最终重验见报告。
修正后的 [20 项通过记录](local-run-v1-20261007.json)和
[四份完整源码快照](test-source-checkpoint-20-v1-20261007.json)也独立保留。
最终另加“完整、未配完整、未提交混合输入”回归：4 个计划槽中 1 PASS、3 MISSING，
但 evidenceState 分别是 1 RECOMPUTED、1 INCOMPLETE、2 ABSENT；三种状态不合并丢失。

14 个资格 gate 在 root 固定 false，并另 qualified=false：
包括 host/fault/source execution/independence/statistics/approval/production/D11、
execution authentication、raw snapshot atomicity、timestamp placement、
loss attribution、manifest binding、statisticalConclusionComputed。
结果计数是本地合成声明的统计，**不是**成功率/置信区间或真实独立科学样本。
两个来源槽能携带相似事件内容并不证明其试验独立。

[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)批准/冻结/正式主机授权仍 false。
D1–D11、真实 D/Rmax/clock/capture/trust/resource/多方和主机资格尚未成立；
[R2+L2](../6g-rdinp-v0.5-reliability-candidate/LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)
与 [V0.4 Day60 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)继续有效。
没有远端、正式矩阵/实验重跑、部署、生产 Schema/线上枚举、sudo/namespace。
旧 execution-row candidate 未迁移；本目录用 raw-input bundle 替代其旧五字段诊断路径，
但不代表生产端点写入/接口整体迁移完成。

下一步把本地原始→block→evaluation 验证接入版本化回归入口，
并对照完整四阶段资源/截止/终态证明义务；待决科学/主机分支仍停止，全目标保持 active。

