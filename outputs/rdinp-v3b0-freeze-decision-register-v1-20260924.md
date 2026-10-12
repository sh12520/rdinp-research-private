# RDINP V3-B0 冻结前决策登记表

日期：2026-09-24  
状态：讨论用草案；未获研究负责人确认，不构成协议冻结或远程运行授权。

本登记表把尚未决定、但会改变科学主张、状态机或样本解释的事项集中起来。建议项仅供评审，不代表已选定。任何 `OPEN` 项都必须在冻结前由研究负责人作出有记录的决定；之后应更新机器可读 preregistration、Schema、plan identity 和测试，再评审冻结。

**范围边界：**这里的 D1–D11 覆盖操作级重试/截止时间主张、跨主机测量资格、样本/统计解释及其证据可信链。已有 `outputs/rdinp-v3b0-composable-clock-preregistration-v1/` 包内 `DESIGN_FROZEN_FORMAL_NETWORK_RUN_BLOCKED` 只适用于 10 秒证书生命周期、8 秒消费余量及 66 个模型生命周期用例；其 `formalNetworkRunAuthorized` 明确为 `false`，且无正式网络 runner。该局部状态冻结不等于本登记表中的测量 profile、D/Rmax 界、统计资格或跨主机实现已冻结/合格。

## 必须决策

| ID | 议题 | 可选决定 | 当前证据 / 约束 | 建议但未选 | 状态 |
|---|---|---|---|---|---|
| D1 | 资格主张层级 | A. 在明确的 B、RTO、D、Rmax、执行和运行域假设下作条件式确定性主张；B. 对指定主机 profile 作统计资格；C. 分成两条独立结论，不让统计结果替代确定性条件 | 有限矩阵最大值不构成调度或网络硬界。统计方案还缺 p、family-wise confidence、声明数 M、样本单位和运行域 | C：保留“满足显式上界时”的确定性协议命题；若硬界无法论证，只另报统计性 profile 结果，并明确其不证明硬保证 | OPEN |
| D2 | 每类操作的重试计时 profile | 冻结统一 RTO，或按 ordinary / freshness-critical / transfer / lifecycle 等类别登记 RTO、A、固定 operation deadline、phase deadline | 现有草案区分 ordinary 控制/终态交换 RTO=250 ms 与 freshness-critical `PROBE` RTO=80 ms；两者都只是候选，不是主机上界。证据分别见 `outputs/rdinp-v3b0-probe-attempt-implementation-audit.md` 与 `outputs/rdinp-v3b0-clock-qualification-v3-lifecycle-finish-state-machine.md`。B=2、A=9 的完整 deadline 条件须为每类操作满足 `8×(RTO+D)+Rmax < 9×RTO`；deadline 不随重试滑动 | 先按操作族冻结 profile 表和逐 attempt 状态模型，不以一条全局“response < RTO”替代 | OPEN |
| D3 | 重试调度迟延和成功响应的上界 | A. 提供可辩护、适用于指定运行域的硬界 D/Rmax；B. 仅测量并作统计运行域描述；C. 无法支持时不作端到端 deadline 保证，只保留条件模型结论 | 合成 `D=100 μs, Rmax=70 ms, RTO=80 ms` 有 9.2 ms 算术余量，但不是主机数据。其合成 profile 为 `V3B0Q-SYNTHETIC-INTERIOR-80MS-100US-70MS`，SHA-256 `E33DB0B4A39909300AC5E7FE64053BD19285029B69959585FE8F532E6F675AF2`；标记 `SYNTHETIC_ONLY / NOT_HOST_QUALIFIED`。观测最大值不能直接升格为硬界 | 将硬界来源、作用域、失效条件与证据哈希写入 profile；没有这些来源就不得把合成 profile 标成 qualified | OPEN |
| D4 | PROBE 同一 attempt 内容冲突的对端语义 | A. 专用 `B0_PROBE_REJECT` 立即通知；B. 锁存本地 `TRIAL_INVALID`，在 `B0_TRIAL_FINISH_ACK` 报冲突；C. 只记录本地失败诊断 | 本地交错模型与候选 ACK Schema 已测试；生产 reason enum/schema 未改变。模型候选要求终态 ACK 不改写，矛盾迟到证据使证据包失败 | 若无需立即对端告警，优先评审 B；同时明确重复终态 ACK、迟到合法包、迟到冲突包及 cache 清理规则 | OPEN |
| D5 | 候选证书的有效期起点及生命周期 | A. 保留 `PREPARED → ACTIVATE` 握手；B. 引入未来生效锚点；C. 重新版本化下游消费契约；D. 缩小资格范围，不验证正式消费 | 当前候选把证书 expiry 从 ACTIVATE 后开始；候选 RTO 与 10s/8s 合同仍须两端实测验证。互斥路径不可混用 | 优先继续验证 A 的完整状态机和年龄预算；若不能在实现里证明，再在版本化接口中选择另一条 | OPEN |
| D6 | 超出网络/时序假设后的终态 | A. 允许本机 `PEER_OUTCOME_UNCONFIRMED` + 服务端 TTL 清理，不称跨端一致；B. 把资格结论限制在终止消息可确认的运行域；C. 增加协议轮次/外部协调机制 | 本机 deadline 只能证明本机停止等待；网络分区时拒绝/ABORT 不保证送达对端 | 明确将“本机有界终止”与“假设内两端共同终态”分开；不要在无界分区下声称全球一致拒绝 | OPEN |
| D7 | 若走统计路线：可靠度、置信度、多重声明和独立样本 | 选择目标通过率 p、family-wise confidence c、联合或分开的 D/Rmax 声明（M）、运行域/故障分层、独立 block 定义和每 claim 的 N | 现有数学候选：零违反、c=95% 时，p=99% 为 M=12 时 N=546/claim、M=24 时 N=615/claim；p=99.9% 分别为 5478 和 6171。依赖独立、代表性 block 假设 | 先确定目标运行域和独立单位，再重算 N；不要先固定重复次数再倒推显著性 | OPEN / D1 选择统计路线后适用 |
| D8 | D/Rmax claim 的重试覆盖 | A. 每个 block 至少包含完整最坏 A=9 轨迹的8个 timeout→dispatch 转移；B. 只评估较少转移并把 claim 限定为该覆盖；C. 不估 D，转向外部硬界来源 | 时序 block checker 已要求显式 `minimumRetryTransitions`，避免无重试样本被当作 `D=0`；值尚未冻结 | 若 claim 声称覆盖 A=9 最坏完成路径，评估将值冻结为8；任何抽样方案均须保留完整 block / claim 键，不混池替代 | OPEN |
| D9 | UDP payload cap 与路径分片政策 | A. 固定应用UDP payload上限并对超限发送 fail closed；B. 同时冻结运行域 Path-MTU 下界/分片允许政策；C. 通过 PMTU discovery 或显式 no-fragment 机制处理并把失败定义为试验失败 | 当前35向量最大972字节，距1000字节应用payload上限28字节；该上限不能单独保证所有路径MTU都不分片。只读复核V2 attempt3归档PCAP（204条记录）发现6条首片记录、0条非首片记录；在“MTU=1500”条件下，根据UDP长度估算总需38片，至少32条续片未被捕获。原始失败归档SHA-256 `1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`，复核快照 `outputs/rdinp-v3b0-attempt3-pcap-fragment-archive-audit-v2-20260923.json`。2026-09-24新增合成候选 host-evidence schema v2：精确记录 `ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))`，同时要求 runner 记录从 Linux `/proc/<pid>/cmdline` 读取的 PID 与 argv，并在抓到分片时 fail closed；最新15/15 schema/semantic crosschecks 通过，含 `pcapFragmentRecordCount=0` 成功门禁。无特权离线 tcpdump 检查包 `outputs/rdinp-v3b0-fragment-filter-runtime-check-v1-20260924.tar.gz`（SHA-256 `92277c0be65122ed3e6cb7fbab109cf45d9c59d7bbdcfa07cb0529a97875c6f1`）已准备但未在服务器执行；尚无目标版本编译或真实 PCAP 结果 | 将“<=1000应用payload”与“目标路径/抓包如何处理IP分片”作为两个独立合同字段；任何候选过滤器先经目标版本编译、argv核验和PCAP正反向测试，再决定是否纳入冻结 profile | OPEN |
| D10 | 预注册/claim registry 的批准身份与实现来源证明 | A. 组织托管签名密钥，对 registry 与版本化 approval envelope 签名；B. 使用受控发布/CI 身份对 registry、builder/verifier、evaluation manifest 作签名或可验证 provenance；C. 由双人复核的不可变审批账本固定摘要，并把签署人、时间、撤销/替换记录纳入审计。可组合，但不能把裸 SHA-256 误称为身份认证 | 当前 aggregator 验证精确字节与外部 SHA pin 的内容一致性；该 pin 本身仍由调用方提供，不证明批准者身份。synthetic `FROZEN` 标签也只是测试数据；builder 输出摘要不能证明对应源码实际执行，evaluation 内容哈希不能证明其由受审实现生成 | 先由研究/信息安全负责人定义信任根、批准权限、撤销与密钥轮换、实现构建来源和审计保留策略；在决定前，报告只称“内容绑定检查通过”，不得称“获批冻结”或“可验证执行来源” | OPEN |

### D11. 迟到旧 attempt 响应、RTO 退役、终态线性化与截止时间点（OPEN）

可选决定：

- A：RTO 到期只使重传可运行；任一已发送 attempt 的身份/摘要正确响应，可在语义决策完成严格早于绝对 operation deadline 时完成协议操作。独立时序 claim 仍按 `semanticDecisionMonoNs < min(sendtoReturn + RTO, operationDeadline)` 与 `R_i <= Rmax` 判定；越界记 claim violation，而不自动改写 wire-level 终态。
- B：RTO 到期即退役该 attempt；以语义判定完成时刻裁决，`semanticDecisionMonoNs >= sendtoReturnMonoNs + RTO` 的响应不能完成协议操作，即使它在 cutoff 前已被 socket 接收；边界相等按 timeout，只有仍有效 attempt 可胜出。
- C：以 `receiveMonoNs` 作为进入语义校验的准入锚点，但协议成功仍要求实际 `semanticDecisionMonoNs < deadline`；只有 `receiveMonoNs + executionReserveNs < deadline` 才进入校验。reserve 须预注册来源、计时范围和验证方法；缺失或实际超 reserve 时 fail closed。
- 线性化点（与 A/B/C 正交）：L1 以语义决策完成作为操作胜出的时间；L2 以唯一 `terminalLatchMonoNs` 原子锁存作为操作胜出的时间，语义决策与锁存分开记录。须分别决定绝对 deadline、RTO 退役及 `Rmax` 是否使用 semantic decision、terminal latch，还是两者各自用于协议/资格不同层。若同一 operation 有两个并发有效响应，必须最多一个原子锁存成功；同时间戳时由同一串行器分配的唯一 operation-local ordinal 决胜。
- 服务端并发合同（仍待冻结）：PROBE 样本记录须在其响应发送前持久化/事务提交，或给出等价的 happens-before 证明；FINISH 的完整样本集合读取与终态 latch 必须和 PROBE 更新可串行化。否则客户端可能已收到响应并发送 FINISH，而服务端仍读到尚未提交的样本集。

当前证据：probe 参考模型在绝对 deadline 使用 `receiveMonoNs` 检查，并覆盖 attempt 2 已发出后接受 attempt 1 响应；operation timing block verifier 则使用 `semanticDecisionMonoNs` 检查严格 attempt/deadline cutoff，并将越界记为 claim violation。两者尚未统一操作完成时点或接收后校验耗时。

建议但未选：将“attempt 生命周期策略”和“终态线性化点”分开决策；实现上优先评审 per-operation 串行状态机/原子终态 latch，且分别记录语义校验完成与终态锁存，防止并发 worker 对同一逻辑操作双重成功。该实现建议本身不替研究负责人选择 A/B/C，也不决定 deadline 或 Rmax 应止于哪个事件。

A/B 与 C 不是互斥的三选一：A/B 选择 RTO 到期后的 attempt 生命周期，C 选择如何为接收后的语义处理保留 deadline 预算。区分性示例：attempt 1 在 t=0 成功发送、RTO=10；attempt 2 在 t=11 发出；attempt 1 响应在 t=11.5 到达并于 t=12 完成语义判定；operation deadline=30、Rmax=20。A 下协议可接受旧响应，且 `R_i=12` 未超 Rmax，但 timing claim 仍因晚于 attempt cutoff=10 而失败；B 下旧响应因 attempt 已退役而不能完成协议操作。两种结果必须分别报告，不能将后者伪装成前者的 wire-level rejection。

本地合成比较器：`outputs/analyze_rdinp_v3b0_d11_late_response_policy.py`；5 条边界轨迹结果：`outputs/rdinp-v3b0-d11-late-response-policy-analysis-v2-20260924.json`，SHA-256 `E00BA7DDB78718B1107C89DCE428FFC0781E8E936DF44D8A2CF45A928E346A1B`；9/9 focused tests 通过。它将 protocol outcome 与 timing claim 分列，但只模拟单响应。

并发补充模型：`outputs/analyze_rdinp_v3b0_d11_linearization_races.py`；结果 `outputs/rdinp-v3b0-d11-linearization-race-analysis-v1-20260924.json`，SHA-256 `F0FA94B345E14E53E9B1960B49F6BA82B91ABFDCF7864F5008BBDD2694D17237`；checker SHA-256 `A2E9EF5796C18F74AD3C6E0BAC94A1CB81D00194BC7AA40D7DB6F2971B4C1619`；14/14 本地测试通过。6 条响应 schedule × A/B 两类 RTO 策略 × semantic/latch 两种裁决点，外加2条服务端 PROBE/FINISH 因果 schedule。一个竞争轨迹显示：A 下语义判定时间选 attempt 2，而终态 latch 时间选迟到的 attempt 1；B 下 attempt 1 被退役、winner 保持 attempt 2。另一个轨迹显示 semantic decision 早于 deadline、但 terminal latch 恰等于 deadline时，L1 接受而 L2 fail closed。服务端 counterexample 中 response 已发/客户端已收到，但 PROBE 记录晚于 FINISH 决策，FINISH 会看到不完整样本。该模型以输入 ordinal 模拟串行 tie-break；不执行线程、socket、数据库事务或 crash/reopen，不能证明端点并发安全、持久化或网络资格，也没有选定 D11。

为使这一差异能从未来账本复算，候选 ledger contract 现将 `OPERATION_TERMINAL.eventMonoNs` 解释为 terminal-latch timestamp 的前提限定为“实现在原子锁存临界区采样”；reducer v2 同时输出 `semanticResponseLatencyNs` 与 `terminalLatchMonoNs`、terminal candidate response latency、以及该 latch 相对 immutable deadline 的 BEFORE/AT/AFTER 关系。14/14 合成测试通过；样例语义 R 为70,000,000ns（候选 Rmax 内），terminal-latch latency 为70,001,000ns（超1µs）。截止关系只作描述字段，不在 D11 冻结前自动转为 wire reject/资格判决。该派生器无法证明事件真实采样点，也没有修改生产 UDP Schema。

服务端状态可见性补充模型：`outputs/analyze_rdinp_v3b0_finish_visibility_interleavings.py` 穷举 PROBE validate/commit/response、客户端 response-receive/FINISH-send、服务端 FINISH-receive/read/latch 的合法偏序交错。4/4 focused tests 通过；结果 `outputs/rdinp-v3b0-finish-visibility-interleaving-analysis-v1-20260924.json`，checker SHA-256 `C5C460691397725EC57CA7005127D12157A7FC510E924B622D2CF5B1251C9DA7`，结果 SHA-256 `51E599F58F8D58C7380F8489C798F2ED18EC951D4F4B0B7392100842DD5D0390`。单个预期样本下，若先发成功 PROBE 响应、后提交状态，则 27 个合法交错中有 13 个会让客户端已收到响应而 FINISH 读取仍看不到样本；改为 commit-before-send 且 FINISH 对同一线性一致状态读取后，该有限模型中为 0/1。即便 commit-before-send，若 FINISH 使用最终一致副本，7 个交错中仍有 2 个在读取时看不到已提交记录。故候选服务端合同需同时约束提交先于成功响应、FINISH 使用有界的 read-your-writes/线性一致读（或提交水位等待，超时则 fail closed），并将完整性快照与 terminal latch 串行化；后者尚未由此小模型实现验证。该结果仍是有限偏序模型，不证明真实存储、端点或网络性质，D11 与存储合同均保持 OPEN。

将此分析扩为两个并发 PROBE 的有限模型 v2：`outputs/analyze_rdinp_v3b0_finish_visibility_interleavings_v2.py`；结果 `outputs/rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json`，checker SHA-256 `47CAAD9E0C0FCCBDF28FDEFE820B64D8397ECCD873C5B24B4F5B968A50D908FC`，结果 SHA-256 `8D2B04ACADB3A3EAC5002416843CFF6E8DB1B9D9137516024C8C8E18F5920443`，4/4 新增测试通过。两个样本均“先提交、后响应”且 FINISH 线性一致读时，70/70 合法交错都读到两个样本；最终一致副本下 6,692 个合法交错有 2,492 个在 FINISH 时少读至少一个已确认样本（直方图：0个可见420、1个可见2072、2个可见4200）。v2 还显示1,316个交错在 FINISH read 与 terminal latch 之间副本可见样本数发生变化，说明必须冻结唯一线性化点：若以 read 为决策点，latch 必须持久化该不可变快照结果；若以 latch 为决策点，则需要与样本更新做原子/可串行化协调。上述是交错数量，不是概率；不覆盖实际存储隔离级别、端点并发或网络，D11仍OPEN。
## 已有证据，不是待选结论

- 24种注册 UDP 类型的35个最大字段固定向量、9份 Draft 2020-12 Schema 正负例、CPython 3.13.9 与 Windows PowerShell 5.1 跨运行时复算均通过；最大 payload 为972字节，候选上限1000字节。向量 SHA-256：`463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d`。
- 只读 Linux 服务器 runtime 校验包已准备：`outputs/rdinp-v3b0-server-runtime-vector-check-v2-20260924.tar.gz`，SHA-256 `88a1d3db879298257a8e640b2c65bb94e7ca6082d13f78a4dcfce61937ddaba6`；只含固定向量、stdlib checker 和运行说明。它不是端点或正式实验包，尚未在服务器执行。
- 这是本地固定向量证据，不是所有合法 JSON 值的证明，不是 Linux 服务器 Python 3.12.4 运行时结果，也不是生产 endpoint `sendto`、真实网络或 PCAP 证据。B5 wire implementation gate 仍开放。
- 本地 reducer、端点时间线 join、证据 manifest、单 block 复算和 plan-key reconciliation 都是 synthetic-only。v3 plan-key 聚合器新增 registry 原始字节/外部SHA pin/claim-input摘要一致性门禁；注册式 builder 可从 hash-pinned `FROZEN` registry 精确解析 claim，但 fixture 仍为合成材料，真实 preregistration 未冻结，且批准身份与 builder/evaluation 执行来源尚无可验证信任链。
- Registry-binding aggregator/builder 合成集成检查为33/33；七模块聚焦回归历史结果为85/85，现加入 message-attempt reference map 后八模块回归为90/90。V2固定发送总数门禁会误拒绝注册丢失界内的额外合法重试；候选账本将预注册注入事件与实际发送分开核验、不设固定发送总数门禁、约束连续 attempt 序号及方向丢失界，并保留所有预注册操作于分母。对 B=2、A=9 的1,533条有限轨迹穷举中，39条满足双向连续丢失界的成功轨迹全部被接受，attempt 9前没有界内 fail-closed反例。

当前 v29 内容绑定快照 `outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v29-20260924.json` 的 SHA-256 为 `a38ab65f15de056a47dca63655bf6dd7d5094efc1ceb08ea1d02ab53a09f797c`；聚合器/builder/profile/retry-accounting/attempt-reference-map子集61/61。快照对42项输入摘要复算一致，包含 raw relay-event accounting model/test、候选映射表、映射测试和8份消息 Schema，并记录 Python 3.13.9 / jsonschema 4.25.0。完整八模块回归93/93通过。当前 preregistration draft SHA-256 为 `7ede48506b7983c1eb177e236fb254ffb37756ad7ed6e42393da8108765ae3df`，interface draft SHA-256 为 `071bc12d456d9dffd7de7f468de8d8a518d311b706e9cdac7068b74249748893`。字段来源按消息类型的 hash-pinned Schema 解析，参考账本要求独立 raw `observedFaultEvents`，核验 wire direction、attemptField 和 classification，并与逐 attempt outcome 交叉核对；该对账也成为总 attempt-accounting valid 门的必要条件。S2C 的 `B0_TRANSFER_CHUNK` 使用 `messageAttempt` 是显式例外。该映射和 reference model 仍未获批准、未在端点/relay/PCAP验证。v10–v28均保留为历史快照；v25未区分方向例外，v26增加映射表，v27核验归一化字段，v28加入独立原始 relay-event 对账，v29确保对账缺失/错误时总账本不报有效。上述 synthetic 测试不代表主机、网络、统计或批准资格。
- 当前审查建议是单一候选 B+L2+S1：B=RTO 到期即退役该 attempt；B 的退役与竞争胜出使用所选线性化点，本候选采用 L2，因此 `terminalLatchMonoNs` 必须严格早于 attempt cutoff 和 immutable operation deadline，等于或晚于任一边界均不能胜出。per-attempt timing-claim 仍与固定 operation deadline 分开报告；L2=客户端 terminal latch 的本机 monotonic 采样与唯一 ordinal 在同一锁临界区线性化；S1=单一权威线性一致状态源，PROBE 成功响应前先持久提交，FINISH 读取及 terminal latch 原子/可串行化。此组合仅用于让 interface、候选 profile 与本地模型对齐，不是研究负责人决议；D11 和存储合同仍 OPEN。
- 当前 V3-B0 状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。没有因此运行服务器/Windows 端点、sudo 命令或正式资格矩阵。

## 依赖顺序

1. 研究负责人确认 D1，再确认 D2–D8 中适用的条目；研究与信息安全负责人共同确定 D10 的批准身份和来源证明机制。
2. 将已决定条目写入 machine-readable claim set 和 preregistration；严格复算 attempt/deadline、年龄、TTL、样本量及完整计划身份，并同步处理 D11 的状态机与时序判定分层。
3. 同步生产 Schema、状态机、双端实现和负例测试；重新生成并哈希绑定 wire 向量、PCAP/relay 证据合同和 ledger parser。
4. 先进行本地双端实现测试；再由用户协调 Windows 与服务器，按单次运行门禁完成 Linux runtime / endpoint / capture 验证。
5. 只有前述证据、冻结审批、目录和权限门禁都通过后，才由用户明确授权正式矩阵；验证失败不得用重跑替代诊断。

