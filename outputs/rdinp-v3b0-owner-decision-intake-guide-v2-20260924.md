# RDINP V3-B0 负责人裁决表 v2 填写说明

状态：审阅辅助材料；尚未填写或签署，不构成协议冻结、发布清单或运行授权。v1 文件保留作历史记录；后续裁决建议以 v2 表为唯一工作副本。

## 文件与版本修正

- 裁决输入表：`outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json`
- Schema：`outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.schema.json`
- 议题定义：`outputs/rdinp-v3b0-freeze-decision-register-v1-20260924.md`
- v2 未改变任何议题选项或选择；只补齐审计元数据字段。

审查发现 v1 表与本指南的记录要求不完全一致：D7 缺 `recordedBy` / `recordedAtUtc`；D11 缺整个裁决的记录人和 UTC 时间，且各语义子轴缺少关联证据引用。v2 为 D7 增加上述记录字段；为 D11 增加共享记录人/时间，并给每个子轴增加 `evidenceRefs`。消费执行余量的 D11 子轴仍保留专用 `reserveEvidenceRef`，用于指向该数值上界的来源。

## 填写规则

1. 按冻结决策登记表逐项阅读 D1–D11，在 v2 JSON 中填写所选项、理由、记录人、UTC 时间与证据引用。选项语义以登记表为准，本表不改变其含义。
2. `recordedAtUtc` 使用 `YYYY-MM-DDTHH:MM:SSZ`；记录人应使用可审计身份，不用“我们”等不可追溯代称。`evidenceRefs` 应指向具体文件/记录，并尽可能附 SHA-256。
3. D7 依赖 D1：D1 选 A 时，将 D7 标为 `NOT_APPLICABLE` 并说明理由；D1 选 B 或 C 时，填写适用的成功概率、family-wise confidence、声明数 M、独立样本单位、每 block 重试转移数、每项 block 数及证据。不要在 D1 未选时提前定 D7。
4. D10 的 A/B/C 是可组合的身份与实现来源证明机制；说明信任根、授权人、撤销/轮换和实现来源策略。裸 SHA-256 只能绑定内容，不能认证批准者或证明该构建实际运行。
5. D11 需分别裁决所有子轴，不要把它们合并成一个“同意 B+L2+S1”。attempt 退役、接收后处理余量、终态线性化、RTO/operation deadline/Rmax 端点、服务端状态一致性及 FINISH 读与 latch 的关系是不同选择；每一子轴均附理由和证据。选择 `C_RECEIVE_PLUS_EXECUTION_RESERVE` 时，必须填写正的 reserve 值及专用 `reserveEvidenceRef`。
6. `equalCutoffPolicy=FAIL_CLOSED_AT_OR_AFTER` 与 `sameTimeWinnerRule=UNIQUE_OPERATION_LOCAL_ORDINAL` 是预置候选约束，不是可静默修改的批准项。若负责人反对，退回协议设计并创建新版本。

## 状态边界

本表只记录负责人选择，字段结构合法或全部填完都不等同于批准。保持 `approved=false`、`protocolDecisionFrozen=false`、`formalHostRunAllowed=false` 和 `approvalProvenance.status=UNVERIFIED`。填写后仍须核验身份/批准来源、同步接口/schema/模型/双端实现/预注册并重算所有摘要；还须完成目标 Linux/Windows、时序界、持久化与抓包证据门禁。没有这些证据和明确授权，不运行正式矩阵。
