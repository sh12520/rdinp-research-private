# RDINP V3-B0 操作级时序证据块契约（候选草案）

状态：本地合成夹具使用的非生产候选。它不修改任何 UDP 消息 Schema，不构成主机测量、统计资格或确定性时限证明。关联实现与闭合对象 Schema：

- `rdinp-v3b0-operation-timing-block-evidence.schema.json`
- `verify_rdinp_v3b0_operation_timing_block.py`
- `test_rdinp_v3b0_operation_timing_block.py`

原始 event 行使用独立 JSONL 候选 Schema v2：`rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json`。其形状测试快照 `rdinp-v3b0-clock-qualification-v3-timing-ledger-event-schema-check-v3-20260924.json` 为10/10；严格单账本 parser 快照 `rdinp-v3b0-clock-qualification-v3-timing-ledger-verifier-check-v3-20260924.json` 为11/11。新增 `reduce_rdinp_v3b0_operation_timing_ledger.py` 按 `RTO_EXPIRED` 与连续 attempt 归约单端 operation，双端 identity/content joiner 与完整 block builder 将生成原始字段驱动的单块 record；builder 合成快照 `rdinp-v3b0-clock-qualification-v3-block-builder-check-v2-20260924.json` 为6/6。这些均是 synthetic-only，不构成真实主机测量、网络因果或资格结论。

## 1. 记录粒度与时钟域

一个 `OPERATION_TIMING_BLOCK` 表示一个 `(independentBlockId, claimId)` 的派生记录；它不是一个 UDP 数据报，也不是独立样本本身的充分证明。正式聚合器仍须要求预注册键集合恰好覆盖，每个键出现且只出现一次，不能按收到的记录数反向定义样本数。

每条记录只用发起端的一个单调时钟域重算本机时序。`initiatorClockDomainId` 是标识符；本候选不会验证它对应哪个操作系统时钟源，也不会跨客户端/服务器相减单调时间戳。双端原始 ledger exact identity/content join 已由 block builder 调用，但尚不能识别未被额外 relay/capture 观测的网络因果。

## 2. 当前候选度量

令 `A=9` 为当前有限状态/丢包模型所检查的候选，不自动构成冻结运行参数。每条 claim 必须按操作族引用不可变 timing profile 摘要，并在正式预注册中另行批准 `A/RTO/D/Rmax`。当前 80 ms 内部点仅供本地语义夹具使用：profile `V3B0Q-SYNTHETIC-INTERIOR-80MS-100US-70MS` 的文件是 `rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json`，SHA-256 为 `E33DB0B4A39909300AC5E7FE64053BD19285029B69959585FE8F532E6F675AF2`；其 `profileClass=SYNTHETIC_ONLY`、`qualificationStatus=NOT_HOST_QUALIFIED`，不得当作冻结或实测 profile。发送端必须按连续 attempt 记录成功返回的 `sendtoReturnMonoNs`。

本候选将 `operationStartMonoNs` 精确定义为第一个 `sendto` 成功返回后的 `sendtoReturnMonoNs`；当前 verifier 已强制两者相等。每个后续 attempt 的理论最早发送点是前一 attempt 的 `sendtoReturnMonoNs + RTO`，实际多出的延迟才记入 `D_i`。该定义排除了调用 `sendto` 前的意图时间和之后的日志时间，避免把它们混入 dispatch-lag 测量。

```text
D_i = sendtoReturnMonoNs[i] - (sendtoReturnMonoNs[i-1] + RTO)
R_i = acceptedResponse.semanticDecisionMonoNs - sendtoReturnMonoNs[responseToAttempt]
operationDeadline = operationStartMonoNs + A * RTO
responseCutoff = min(matchedSendtoReturnMonoNs + RTO, operationDeadline)
```

- 每次观察到 `D_i < 0` 或 `D_i > maxRetryDispatchLagNs` 均违反该 claim；不裁剪、不取绝对值。
- 成功响应必须身份匹配且语义校验通过；`recvfrom` 返回时间和语义决策时间分别记录，且语义决策时间必须严格早于 `responseCutoff`。等于截止时间也算迟到。`R_i` 的终点是语义接受，不是仅仅收到字节。
- `R_i` 以匹配 attempt 的本机 sendto 返回至本机语义接受点计算。缺失、未配对、无效或逾期响应不是零延迟。
- deadline 固定为首次 attempt 起点加 `A×RTO`，不因重传、重复消息或迟到事件滑动。
- attempt 编号必须从 1 连续递增；本机发送事件序号严格递增；成功响应接受事件必须晚于本操作的所有发送事件。

原始发起端 ledger 必须在每次 `sendto` 成功返回后立即采样并写入 `sendtoReturnMonoNs`，且为测量用途保留未舍入的整数纳秒。旧 V2 attempt3 客户端在 `common/clock_client.py` 第183行采样 `clientSendMonotonicNs`，第192行调用 `sock.sendto`，第193行开始写入事件；`record()` 函数生成的通用 event `monotonicNs` 也晚于 sendto 和日志封装。前者是调用前锚点，后者是调用后日志时间，两者都不等于 sendto 成功返回时间。因此旧 V2 ledger 不能精确重建本契约的 `D_i`；用调用前锚点替代还会混入 socket 调用时长，差值误差在相邻 attempts 间可能抵消或放大。旧 V2/V3-A2/V3-B0 记录只作历史诊断，不回填为本候选的精确 D/Rmax 观测。被检查源文件 SHA-256：`60b62e5d775b9d15282f3f5f9cc224f9bc3aded840688dbbdacb4a0f0c4195ee`。

候选 profile 目前给出的 `RTO=80ms, D=100us, Rmax=70ms` 只是合成算术夹具，满足 `8D+Rmax<RTO` 的算术条件；不是 Linux、Windows、无线链路或任何未来执行的上界。

**协议语义边界（D11 尚未决）：**本契约的 `responseCutoff` 与 `Rmax` 是时序 qualification claim 的判定阈值；它们不单独规定 wire protocol 是否接受一个迟到响应。当前 `ProbeClient` 参考模型按 `receiveMonoNs < operationDeadline` 检查总截止时间，允许已发送旧 attempt 的响应在后续 attempt 已发出后被接受；本契约 verifier 则以 `semanticDecisionMonoNs` 检查严格 attempt/deadline cutoff，并把越界记作 claim violation。二者尚未统一协议终态时点、RTO 到期后 attempt 是否退役，以及资格失败与协议终态如何并列记录。研究负责人冻结 D11 前，不得把本契约的 timing violation 自动解释成 wire-level rejection，也不得把 protocol success 报告成 timing claim pass。预注册选定后须同步更新参考模型、端点状态机、事件 schema、block oracle 和边界测试。

**并发线性化补充（D11 OPEN）：**至少分别记录 `receiveMonoNs`、`semanticDecisionMonoNs` 与候选 `terminalLatchMonoNs`。若 semantic validation 在线程/任务中并行执行，两个响应可能按语义完成时间排序，却按 atomic terminal latch 时间反序；这会改变获胜 attempt 与其 timing claim。协议结果候选应以每 operation 的唯一原子锁存点为准，且 attempt retirement（若最终选择退役策略）、固定 operation deadline、`Rmax` 的结束锚点必须明确是否使用该点；qualification ledger 仍须单独保留 semantic decision。时间戳相等时需要 operation-local 单调事件 ordinal，而非依赖未定义的线程调度顺序。服务端还须规定 `PROBE_RECORD_COMMIT` 与 `PROBE_RESPONSE_SEND` 的先后关系，并使 FINISH 集合读取和终态锁存与 PROBE 状态更新可串行化。候选事件模型 `outputs/analyze_rdinp_v3b0_d11_linearization_races.py` 暂比较“语义判定”与“终态锁存”两种点，不选择其中之一；14项合成测试只验证有限schedule，不证明生产线程安全或持久化原子性。

## 3. 重试可观测性必须预注册

单次没有重试的成功操作可以提供 `Rmax` 样本，却不能提供 `D` 样本。不得把“没有重试”编码为 `D=0`，也不得仅选取发生重试的 block、丢弃其余 block 后声称代表整个运行域。

因此每个 claim unit 必须在采样前设置整数 `minimumRetryTransitions`：

- `JOINT_D_AND_RMAX` 或 `RETRY_DISPATCH_LAG` 至少为 1，范围为 `[1,A−1]`；
- 若要声称最坏的 A=9 调度路径已被每个独立 block 覆盖，候选设置应为 8。当前代码不替研究负责人冻结该值；达不到注册数的 block 被计作违反，而非删失或 D=0；
- 对 Rmax-only claim 可按预注册值决定是否需要重试，但若未观察到有效成功响应，该 block 仍不能形成 Rmax 样本。

强制丢包、正常负载、操作分支、设备/OS/调度策略等是否属于不同运行层，必须在正式采样前决定。若分别声称，每一层增加统计 claim 数 `M`，并须按冻结的分层与抽样计划重新计算样本量。

## 4. Block 结算与错误处理

仅当记录可评估、所有要求的时序及终态规则都通过时，`claimPass=true`。任一边界违反、终态失败、不允许的终态语义、记录缺失/损坏/不可 join、来源不完整或哈希门禁失败，都不能使 block 从分母消失。当前单块校验器把未通过或不可评估记录标为 `countAsViolation=true`；另有计划键集对账候选显式补入完全缺失键。后续正式统计层仍须按最终冻结规则处理 missing/incomplete units，且不得只聚合已生成 JSON 的 block。

一个通过的 block 不证明统计样本独立、具有代表性，也不证明 `D/Rmax` 是未来硬上界。计划键集 reconciliation candidate 已实现并由15/15合成测试覆盖；它仅对账完整性，不计算统计量。统计结论须使用独立 session/block 为抽样单位，并按统计计划冻结 `p,c,M,N` 与精确区间方法；确定性声明则仍需可审查的外部最坏情况保证。

## 5. 来源引用与当前实现边界

记录中的 `sourceReferences` 含事件账本路径、角色、摘要和 record ID。候选 block builder 会先核验规范 evidence manifest、ledger bytes 与 run identity，然后调用 raw JSONL parser、单端 operation reducer、双端 identity/content join，并从原始行生成 block，再由现有单块 verifier 重算算术。只有全部 request/response event 都有精确配对时才输出 block；任何单侧缺失均 cause-unknown 并 fail closed，不以已有 block 数代替预注册分母。以上仍不证明采样点真实、网络因果或事件确属线上 UDP。

当前实现明确输出：

- `claimInputSha256`：block builder 记录实际传给时序 evaluator 的 claim JSON 规范化摘要。普通候选入口仍可由调用者传入 claim，但仅该摘要不构成注册证明；聚合器只接受从外部 SHA-256 固定的 `FROZEN` registry 解析、且 registry/plan/evaluation 内容绑定相符的 block；
- builder 的顶层 `rawEventContentCrossChecked=true` 仅表示：它读入已由 manifest 摘要绑定的原始 client/server JSONL 行、经 strict parser 校验后执行精确 identity/content join，并从这些行构造 block；单块 verifier 若单独接收派生 JSON 仍输出 `rawEventContentCrossChecked=false`。该字段不证明采样代码位置真实、账本未漏记、报文走过实体链路或主机有资格；
- `hostEvidenceQualified=false`：无论合成夹具校验通过与否，都不授予 Linux/Windows 主机资格。

builder 已检查 manifest run identity 与 source bindings 并将 parser/reducer/join 输出接入单块重算。聚合器更新至 v2 后要求单独输入 machine-readable frozen-claim registry、registry 独立 SHA pin、plan/registry claim 完全相等，并比较 `claimInputSha256` 和 `claimRegistrySha256`；builder 的 `build_block_from_registered_registry` 可直接从 hash-pinned FROZEN registry 解析 claim。最新 aggregator/builder 集成检查为33/33 synthetic tests，合并相关回归为107项（1项因平台不支持创建 symlink 而跳过）。该修改关闭了“单个布尔值即可声称注册绑定”的接口缺口，但 registry 仍是合成 fixture，研究负责人尚未冻结真实 claim registry；外部审批 pin、builder/verifier 源码和 evaluation 字节的受控来源亦未形成。它还未为 intentional network drop 接入 relay/capture 因果，也未复核抽样独立性或外部硬界；计划键工具不计算统计区间，且还未接入任何真实/正式 block 集。

## 6. 冻结前清单



1. 研究负责人选择硬边界条件式定理或指定运行域的统计资格；若选统计资格，决定 `p/c/M/N`、独立 block 和负载/故障分层。
2. 为每个 operation family 注册 metric、profile、允许终态、`minimumRetryTransitions` 与严格 deadline 规则。声明最坏 A=9 dispatch 路径时需评估每个 block 是否要求 8 个 retry transitions，以及以什么预注册故障轨迹实现。
3. 机器可读地绑定 claim table 到 preregistration；不接受通过命令行任意替换 claim 参数。
4. 实现并测试原始端点 event ledger 解析、跨端语义关联和 PCAP/relay 一致性检查。
5. 聚合器必须按冻结键计划发现重复、漏项与额外项；所有失败/不可评估/缺失均留在分母，并复算精确区间或适用的外部保证。
6. 进行 Linux 与 Windows 双实现合成向量测试，然后另行审查冻结包和远端运行门禁。当前候选测试通过也不授权远程运行。
