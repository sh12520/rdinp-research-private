# RDINP V3-B0 计划键集与 block 对账契约（候选草案 v2）

状态：本地 synthetic-only 候选；不构成研究负责人批准、统计资格或主机/网络资格。实现：`aggregate_rdinp_v3b0_block_plan.py`；claim registry schema：`rdinp-v3b0-registered-claim-registry.schema.json`；plan schema：`rdinp-v3b0-operation-block-plan.schema.json`；block builder：`build_rdinp_v3b0_operation_timing_block.py`；测试：`test_rdinp_v3b0_block_plan_aggregator.py` 与 `test_rdinp_v3b0_block_builder.py`。当前快照为 `rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v29-20260924.json`，61/61，SHA-256：`a38ab65f15de056a47dca63655bf6dd7d5094efc1ceb08ea1d02ab53a09f797c`；绑定42项输入（含 attempt-accounting 原始事件交叉校验、映射表、映射测试及8份来源 Schema），preregistration draft SHA-256 为 `7ede48506b7983c1eb177e236fb254ffb37756ad7ed6e42393da8108765ae3df`，interface draft SHA-256 为 `071bc12d456d9dffd7de7f468de8d8a518d311b706e9cdac7068b74249748893`，运行环境 Python 3.13.9 / jsonschema 4.25.0，全部绑定输入复算一致。故障计划与观察日志分离：模型不从计划/outcome 合成 relay 实际丢包，而要求原始 `observedFaultEvents`，逐条核验 message type、物理方向、Schema-selected attemptField、attemptReference 与 planned/unplanned 分类，并与 attempt outcome 多重集交叉校验；总 attempt-accounting valid 门还要求该原始事件对账通过。消息字段映射依据每个 messageType 的闭合、hash-pinned Schema；方向不是字段推断依据，`B0_TRANSFER_CHUNK` 是 S2C 但用 `messageAttempt` 的例外。映射与参考模型仍为候选，未在真实端点/relay/PCAP 验证。八模块完整回归93/93通过。v10–v28均保留为历史快照；v25简化映射由v26纠正，v27完善归一化字段，v28加入独立原始 relay-event 对账，v29确保该对账失败时总账本也不被标记 valid。新 profile 是 B+L2+S1 的审查候选，仍未批准；全部仍使用 synthetic registry，不代表真实研究 claim 已冻结。

## 1. 输入绑定与注册 claim 解析

聚合器需要四份精确输入：计划 JSON、evaluation JSONL、machine-readable preregistration claim registry JSON，以及来自冻结审批账本的独立 SHA-256 pins。计划与 evaluation 各自按原始字节校验；registry 原始字节须同时匹配外部 pin 和计划中的 `claimRegistrySha256`。registry 内的 `sourcePreregistrationSha256` 必须匹配计划中的 `preregistrationSha256`（原始研究预注册文档摘要）。registry 是闭合对象，必须标记 `registryStatus: FROZEN`；草案状态、重复 JSON key、非标准常量、未知属性或无效 claim 均 fail closed。

plan 中的 claims 必须与 registry 中的 claims **逐对象完全相等**，不能只比 `claimId`、操作名或时序阈值子集。完整 claim 包含 `allowedTerminalSemantics`，因为单块 verifier 以该字段判断终态；Schema 只约束它是闭合、非空且唯一的语义 ID 列表，不替研究负责人选择允许哪些语义。每个 evaluation 使用 `claimInputSha256`，其值为 block builder 实际接收的 claim JSON 对象经键排序、无空白、UTF-8、非 ASCII 不转义、禁止 NaN/Infinity 后的 SHA-256。聚合器按 registry 中对应 claim 重新计算摘要并比较；仅提供 `registeredClaimBoundToPreregistration: true` 不再被接受。

语义校验还会重新计算 `strictA9MarginNs = RTO - 8×D - Rmax`，要求结果严格大于零，并与 claim 声明精确相等。JSON Schema可检查十进制字符串形状，但不能替代这个跨字段算术门禁。

registry SHA pin 必须从受控冻结审批账本或其他明确的外部审批记录独立取得，不能由同一个待验目录临时计算后当成信任锚。registry 的 `FROZEN` 字段和 SHA-256 只证明状态声明与字节完整性；它们本身不证明谁批准、是否获得伦理/导师/研究负责人的同意，也不是数字签名。

`claimInputSha256` 是内容一致性检查，不是执行证明。它不能单独证明某段 builder 代码真实执行、blockEvaluation 没有被伪造，或运行时使用了该 claim；需另将 builder/verifier 源码摘要和 evaluation 文件摘要纳入受控 manifest/pin，并审计实际生成路径。当前合成快照只测试这种数据接口门禁，不提供该 provenance 证明。

## 2. 计划键与完整分母

计划 JSON 必须是闭合对象，`planStatus` 必须为 `FROZEN`，并枚举每个 claim 的 operation、runtime stratum、metric、参数、最小 retry transition 数及完整 `independentBlockIds`。期望键为 `(claimId, runtimeStratumId, independentBlockId)`。evaluation JSONL 每行给出完全相同的 `plannedKey` 与 block-builder 结果。若 builder 不能生成 block（例如双端账本缺少 counterpart），该计划键仍须保留在 evaluation ledger 中并携带失败结果；若整行缺失，聚合器将其标为 `MISSING`，不会从计划分母中删除。

底层 block builder 仍提供调用者传入 claim 的候选入口；新增的 `build_block_from_registered_registry` 则必须先按外部 SHA pin 读取闭合 `FROZEN` registry、核对其中 `sourcePreregistrationSha256` 与本地绑定的原始预注册文档摘要，并精确按 `claimId` 解析，再调用底层构造器，结果携带 `claimInputSha256` 和 `claimRegistrySha256`。聚合器独立复核这两个摘要与 plan/registry 内容。该机制尚不是签名或执行证明；需将 builder/verifier 源摘要及 evaluation 文件摘要一并外部固定并审计生成路径。当前真实 preregistration 仍是未冻结 Markdown 草案，不能产生真实 `FROZEN` claim registry。

## 3. 结果状态与范围

每个冻结键必须唯一落入下列状态之一：

- `PASS`：builder 可评估、block 身份与 registry/plan claim 内容摘要一致、manifest摘要合法且 run identity/source bindings 均已核验、原始事件已交叉核对，且时序断言通过；
- `VIOLATION`：同样具备完整可评估证据，但时序/终态 claim 失败；该结果不能从分母中删去；
- `MISSING`、`DUPLICATE`、`UNEVALUABLE`、`EVIDENCE_INCOMPLETE`、`CLAIM_BINDING_MISSING`、`IDENTITY_OR_BINDING_MISMATCH`：不是 PASS，也不是可直接统计的有效独立观测；计划完整性 gate 失败，不能缩小 N。

预期集之外的键使 `valid=false`。`analysisEligible=true` 仅表示每个计划键都唯一对应一个可评估、经内容摘要匹配的结果（PASS 或 VIOLATION）；它不是统计资格。`allRegisteredBlockClaimsPass` 才表示每键均 PASS。本候选固定 `hostEvidenceQualified=false`、`statisticalQualificationComputed=false`；不计算 `p/c/M/N`、置信区间、独立性或缺失数据 estimand，也不验证 PCAP/relay 因果。

## 4. 当前未解决项

研究负责人尚未冻结真实 machine-readable claim registry 与完整计划键集；`p/c/M/N`、独立 block 定义、运行分层、最坏 A=9 retry 覆盖，以及统计或外部硬界路线仍未决定。目标服务器版本的过滤器/PCAP 门禁、原始端点 ledger 解析、PCAP/relay 多重集关联、采样点/实现独立审查仍未完成。所有测试都使用合成 fixture；不会授权服务器/Windows 正式实验，也不能把 V3-B0 从 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 升为 qualified。
