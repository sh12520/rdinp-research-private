# D7 七字段身份：执行器接口迁移清单 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](rdinp-final-goal-v1-20260924.md)与
[D7 v3 候选](rdinp-v3b0-d7-registry-v3-candidate/README.md)不变。
本清单不批准 D7、不变更生产 Schema/枚举，不重跑历史或正式实验。

## 已复现的接入边界

[本地兼容检查](rdinp-v05-d7-executor-identity-compatibility-audit-v1-20261007.json)
调用当前 [聚合器](aggregate_rdinp_v3b0_block_plan.py) 的
`_key_from_wrapper`：三字段 plannedKey
`(claimId,runtimeStratumId,independentBlockId)` 通过形状门禁，
七字段直接输入抛出 `each evaluation must contain exact plannedKey fields`。
检查使用空 evaluation 以隔离 key 形状，不执行完整证据/块评估，不能称
旧 block 通过或发生了已接受数据的合并错误。

[旧 registry Schema](rdinp-v3b0-registered-claim-registry.schema.json)、
[旧 block Schema](rdinp-v3b0-operation-timing-block-evidence.schema.json)
没有 stratumId/faultStratumId；后者 closed。
[现有 builder](build_rdinp_v3b0_operation_timing_block.py) 的 blockRecord
组装也不输出这两个字段。现有 D7 v3 的七字段 chain 测试与此旧执行器不是
同一合同；历史 22 项通过不能证明执行器已接入，V0.5 的签名/资源联合
入口通过同样不能证明 D7 的科学分层和真实执行身份。

## 最小迁移范围（先隔离候选，不覆盖旧实现）

| 层 | 新候选必须表达/检查的身份合同 |
| --- | --- |
| 注册来源 | 保留源 stratumId、runtimeStratumId 与 faultStratumId，确认 operationClassId/claimMetric 的来源；原始 schedule/registry bytes、审批和参数各自绑定，不能只补两个字符串 |
| 计划展开 | 每个 claim × declared block 展开唯一七字段 key；明确不按 runtime/fault 合并源 stratum；固定 canonical identity field 顺序和相邻输入 hash |
| 执行/原始账本 | 指定执行上下文身份与原始事件的关联及可信来源；计划里声明的 fault 不等于实际 fault 已观察，不能从操作名或单个 loss 数推断 |
| builder/block | 从已核验上下文逐字段复制完整七字段并比较 ledger/manifest/claim；claim-input digest 必须覆盖新字段；旧接口缺字段直接拒绝，不作兼容默认 |
| evaluation | 原样保留全部 key；仅本地合成一致性可写 synthetic 结果，真实缺证据仍 MISSING；valid 签名/资源审计不是 D/Rmax 指标证明 |
| aggregator | registry→plan→evaluation 的七字段**多重集合**精确相等；重复、缺失、未知、字段漂移均明确失败并保留计划分母；approved/qualified/host 标志不升级 |

这是版本化合同迁移，不建议仅扩大旧 `KEY_FIELDS` 然后让未改的 builder、
closed Schema、原始 ledger parser 和 claim hash 继续运行。
旧 registry/plan 的 FROZEN 文本也不是当前 D7 的批准身份，禁止为了通过
旧 shape 门禁把 candidate 的 approved/qualified/FROZEN 伪造成真。

## 下一版本地负例与范围

先用隔离候选在 synthetic fixtures 中接入当前 builder/aggregation 的
输入输出层，保留原文件不改。至少覆盖七字段各自漂移、相同 runtime/fault
但不同源 stratum 不合并、缺 block 保留分母、重复 key、未知额外 key、
原始来源 SHA 改变、缺 claim-input pin、登记 fault 与提供实际事件不一致、
SYNTHETIC_PASS 被误抬高为 qualified，以及 V0.5 INTENT 与 V3-B0 PROBE
operationClassId 的未声明映射。不要把 local signature/trace gate 的
valid 直接转换成 JOINT_D_AND_RMAX 的科学通过。

候选纯身份 pass-through 可以本地设计和测试；生产同步与科学含义依赖
负责人确认源 stratum 的语义稳定性、哪些行算独立 statistical claim、
M/N、block 独立性、真实 fault/runtime 与批准信任链。该决定前停止生产/
主机分支，未取得真实资格时继续 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
本检查不证明旧数据已有碰撞，不执行统计样本重评、不映射未批准的
V0.5/V3 操作，不做远端、端点/relay、正式实验、部署、sudo/namespace。
