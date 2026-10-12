# RDINP V3-B0 候选协议冻结就绪索引（审阅稿）

日期：2026-09-24  
状态：本地研究整理稿；不构成协议批准、正式预注册、远程运行授权或主机资格声明。

## 1. 当前判断

V3-B0 已有较完整的接口草案、消息 Schema、候选重试/时限模型、三条候选跨主机轨迹和一组本地合成验证；但它尚未达到“可冻结”或“可正式运行”状态。当前准确阶段是：**候选语义收敛与冻结前审阅**。

可复核的最新快照 `rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v37-20260924.json` 报告 `status=PASS`、`valid=true`、125 项检查、0 失败；同一文件也明确 `protocolDecisionFrozen=false`、`hostEvidenceQualified=false`、`formalHostRunAllowed=false`，且范围仅为本地 synthetic / schema / reference-model 检查。不得把该 PASS 改述为协议冻结、端点符合性或跨主机实验通过。

候选机器档案 `rdinp-v3b0-qualification-candidate-profile-v1-20260924.json` 同样明确 `status=CANDIDATE_FOR_REVIEW`、`approved=false`、`qualificationEligible=false`、`formalHostRunAllowed=false`。其中运行时 `D`（最大重发调度迟延）和 `Rmax`（完整成功往返至所选终态端点的上界）均未证明。

## 2. V2 失败到 V3 候选控制的对应关系

| V2 暴露的问题 | V3-B0 候选控制 | 尚缺的证明 |
|---|---|---|
| finalize 报文过大 | 每个 finalized sample 独立成条、候选证书分块；每次 `sendto` 前按规范 UTF-8 字节数执行 1000 字节上限 | 最大字段固定向量已有 35 实例/24 消息类型的本地双运行时结果；仍缺 Linux 目标 Python 3.12.4 与生产端点 `sendto` 前实测 |
| 仅按 UDP 端口过滤，遗漏 IPv4 非首片 | 候选过滤器同时捕获目标 UDP 与 IPv4 非首片；PCAP 中发现任何分片即 fail closed | 目标服务器 tcpdump 编译/argv/PCAP 正反例核验；真实资格 PCAP 完整性 |
| tcpdump 生命周期、PID、停止/marker 不完整 | 分开记录 launcher 与真实 tcpdump PID；核验 `/proc/<pid>/cmdline`；对真实 PID 停止、等待有界 drain；所有子进程清理后才写成功 marker | Linux 目标版本端到端验证，包含提前退出、超时、残留子进程和清理失败路径 |
| 固定总发送数把合法重试误作故障注入不符 | 从客户端原始发送账本推导实际 attempt；将预注册注入事件与实际 relay 丢弃事件独立对账；所有预注册操作留在分母 | 真实端点/relay ledger 与 PCAP 的逐包身份关联；超出 B、缺失/重复事件均真实 fail closed |

上述控制来自候选 profile，不代表已在生产端点实现。V2 历史证据不得用新候选语义追溯改写或重判。

补充状态：35 个固定最大字段实例覆盖 24 种消息类型。现有结果分别报告 CPython 3.13.9、Windows PowerShell 5.1 对同一向量摘要 `463593e3…43408d` 的 CJSON 字节一致；9 份 Draft 2020-12 Schema 对 35 个正例通过，并拒绝 35 个未知属性及 35 个缺失 `type` 变异。最大值为 `B0_TRANSFER_CHUNK` 的 972 字节。该证据推进了本地线长/Schema 核验，但不是 Linux 目标 Python 3.12.4 或正式 endpoint 的运行时 `sendto` 证据，也不证明路径上没有分片。

新增机器可读候选矩阵 `rdinp-v3b0-crosshost-matrix-candidate-plan-v1-20260924.json` 已把三条预注册轨迹展开为 10 个故障组、24 个预注册丢包事件；专用语义校验器报告 6 个 source bindings、8 份消息 Schema 摘要和 24 种消息 attempt 字段合同均通过，`valid=true`，计划单元测试 9/9 通过。校验器对实际 JSON 做 Schema 子集实例校验并失败关闭；此外，已找到本机现存 Anaconda Python 3.13.9 / `jsonschema` 4.25.0，Draft 2020-12 meta-schema 检查 9/9 通过，候选计划实例验证 0 errors。它仍标记 `CANDIDATE_NOT_FROZEN`、D11 OPEN、runtime bounds UNPROVEN、`formalHostRunAllowed=false`；这些结构与本地规则通过不等于主机资格。

相关本地回归复核：10 个无依赖模块在 Python 3.14.4 下 69/69 通过；2 个 Schema 依赖模块在本机 Anaconda Python 3.13.9 / `jsonschema` 4.25.0 下 18/18 通过；候选计划专属模块 9/9。随后 13 个选定模块又在 Anaconda Python 3.13.9 下统一复跑，96/96 通过；这不是全仓库测试套件或远程 endpoint 资格声明。结果记录为 `rdinp-v3b0-local-regression-subset-check-v1-20260924.json`。

## 3. 当前候选接口与时限基线（未批准）

- 丢失模型：每方向最多连续丢失 `B=2` 个数据报；候选最大尝试数 `A=9`。
- 候选 RTO：ordinary `250 ms`；freshness-critical lifecycle `80 ms`。80 ms 只用于候选激活/生命周期范围，不是目标主机已证明的时限。
- 固定 operation deadline：从本机 monotonic 时钟记录的首个成功 `sendto` 返回点起算，`start + A×RTO`；不因重试而滑动。
- 候选 B：attempt 到达 RTO 即退役；候选 L2：在本机原子 terminal latch 处确定唯一胜者；候选 S1：服务端单一权威线性一致状态，PROBE 先提交后发送成功 ACK，FINISH 对同一权威状态做一致读取并与终态锁存串行化。
- 对任意正重发调度迟延 `D` 和成功完成时延 `Rmax`，候选最坏路径必须满足 `8×(RTO+D)+Rmax < 9×RTO`，即严格 `8D+Rmax<RTO`。等于边界不通过。若 L2 是协议完成点，`Rmax` 必须覆盖语义校验至终态锁存的排队/锁争用；不能把缺失的锁存余量当成 0。
- 当前 profile 将 `D`、`Rmax` 标记为 `UNPROVEN/null`，所以公式尚无可用于目标运行域的数值证明，协议资格门必须保持关闭。有限实测最大值或合成值不能直接升格为运行时硬界。

这些候选值见接口草案 §5、预注册草案 §2/§5 和机器 profile 的 `retry`、`terminalSemantics`、`serverState`、`runtimeBounds` 字段。三份材料在负责人决策前均不得称为最终规范。

## 4. D11 冻结决策

D11 必须把以下轴分别决定，不能用一个含糊的“超时后重试”覆盖：

1. **RTO 后的旧 attempt**：A 保持有效至 operation deadline；B 在选定裁决点到达 RTO 时退役；C 规定接收后语义校验的 reserve，不替代 A/B。
2. **协议终态线性化点**：L1 为语义判定完成；L2 为唯一 terminal latch 原子成功。需定义并发响应、等时间戳 tie-break、迟到/冲突证据和吸收终态。
3. **deadline / `Rmax` 终点**：semantic decision、terminal latch，或分别用于协议结果与时序资格的双端点合同；边界相等规则必须明确。
4. **服务端状态可见性**：S1 单一权威线性一致存储；或 S2 提交水位/版本令牌及有界追平。最终一致读取且无水位不能支撑“已 ACK 的样本在 FINISH 必定可见”。

本地 D11 矩阵建议供评审的实现组合是 **B+L2+S1**，但它仍是非绑定建议。形式化模型能构造竞争响应、边界和 FINISH 可见性反例；不能证明真实客户端锁、服务器数据库事务或崩溃恢复。

## 5. 实验计划的层次与边界

V3-B0 预注册草案中的核心跨主机矩阵是 3 条候选轨迹：

1. `V3B0Q-NO_LOSS-C1`
2. `V3B0Q-RESPONSE_DROP_2-C2`
3. `V3B0Q-B2_COMPOSED_WORST-C3`

每条计划 25 个时钟样本，并观察候选生命周期状态；该方案目前仍是草案。**V3-B0 本体资格**与后续 **V3-B2 finalize/transfer 子协议**的独立 15-trial 方案是不同层次；不可把两个计划、不同版本的 chunk 尺寸/Schema 或结果分母混在一起，也不能用子协议通过替代 V3-B0 时钟资格。

候选资格范围仅覆盖明确注册的应用/relay 轨迹与证据，不自动证明 UTC 精度、任意无线拓扑、移动性、拜占庭容错、任意丢失界或内核 WCET。若无法论证硬 `D/Rmax` 界，统计性运行域资格必须单独预注册 p、置信度、多重声明数、独立运行块与适用范围；它不能代替确定性时限条件。

## 6. 冻结/开跑门禁

以下条件全部具备并经研究负责人确认前，保持 `formalHostRunAllowed=false`：

- D1–D11 决策有具名批准记录；尤其 D11 语义与 D/Rmax 的端点一致。
- 接口、闭合 Schema、参考状态机、事件账本、relay fault key、预注册计划和统计主张完全对齐；重新生成 plan identity/hash。现有 35 个最大字段向量的本地 Python/PowerShell 复现是阶段性证据，冻结版完整向量集仍须绑定到同一发布 manifest，并补做 Linux 目标运行时和 endpoint `sendto` 检查。
- 为目标运行域提供可辩护的 `D`、`Rmax`（如采用 L2，含锁存/队列预算）来源和失效条件；或由负责人明确改成独立的统计资格问题并完成新的统计预注册。
- Linux 与 Windows 真实实现通过端点并发/重复/重启/事务可见性检查，以及 capture PID、drain、分片、完整 PCAP 和逐包 ledger 对账。
- 全新运行目录、清理/失败归档和权限门禁通过；Windows 与服务器由用户明确协调后再开始。任何主机实验均不得由本地后台流程自行触发。

## 7. 近期工作队列

| 顺序 | 工作 | 可由本地继续推进 | 需负责人/用户决策或外部主机 |
|---:|---|---|---|
| 1 | 审阅并逐项签认 D11：A/B/C、L1/L2、截止/Rmax端点、S1/S2；登记拒绝/冲突消息语义 | 准备决策表、反例和建议文本 | **需要研究负责人选择**，不能由模型代选 |
| 2 | 从候选 profile、interface、preregistration 抽取统一字段，生成机器可比对的一致性报告 | 可以做静态比较并报告偏差 | 若改变语义，需负责人批准后再修改冻结候选 |
| 3 | 明确运行资格主张：确定性硬界，或另起统计目标与独立样本方案 | 可核查公式/样本量候选 | 需要运行域、概率目标和批准者决定 |
| 4 | 端点实现与跨语言验证：terminal latch、S1事务顺序、25样本时钟 oracle、wire大小 | 本地可准备测试向量/审计清单 | 真实 Windows 与服务器测试需用户协调 |
| 5 | 目标服务器 capture/filter/fragment/PID/drain 验收 | 可审查脚本合同和静态不变量 | 目标版本运行与 PCAP 需要服务器操作 |
| 6 | 重新生成最终 interface/schema/profile/prereg/hash 并打 release candidate | 决策完成后可本地执行 | 任何正式跨主机矩阵仍需双端协调与明示授权 |

## 8. 参考材料

- `rdinp-v3b0-clock-qualification-v3-interface-draft.md` — 消息/状态/重试接口草案。
- `rdinp-v3b0-clock-qualification-v3-preregistration-draft.md` — 3-trial 跨主机预注册草案。
- `rdinp-v3b0-freeze-decision-register-v1-20260924.md` — D1–D11 决策登记表。
- `rdinp-v3b0-d11-review-matrix-v1-20260924.md` — D11 A/B/C、L1/L2、S1/S2 反例及非绑定建议。
- `rdinp-v3b0-qualification-candidate-profile-v1-20260924.json` — 当前未批准机器候选 profile。
- `rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v37-20260924.json` — 最新 synthetic/schema 聚合快照；PASS 不代表主机资格。
- `rdinp-v3b0-cross-document-consistency-audit-v1-20260924.md` — 当前 interface/profile/preregistration 的字段对照、端点冲突和 hash-binding 限制。
- `rdinp-v3b0-review-source-pin-set-v1-20260924.json` — 只用于本地审阅的一组直接内容摘要；显式不是 release manifest 或运行授权。
- `rdinp-v3b0-crosshost-matrix-candidate-plan-v1-20260924.json` — 从当前预注册草案展开的三条轨迹机器候选计划；尚未冻结或批准。
- `rdinp-v3b0-crosshost-matrix-candidate-plan-v1-20260924.schema.json`、`validate_rdinp_v3b0_crosshost_matrix_candidate_plan.py`、`test_rdinp_v3b0_crosshost_matrix_candidate_plan.py` — 计划结构/语义校验工件与本地测试。
- `rdinp-v3b0-local-regression-subset-check-v1-20260924.json` — V3-B0 本地定向回归与 Draft 2020-12 复核记录；注明默认 Python 与 Anaconda 环境差异。
- `rdinp-v3b0-clock-qualification-v3-freeze-blockers.md` — 历史审计与持续阻塞记录；更新时须保留旧记录，不覆盖冻结或历史证据。

**当前结论：本地候选材料已足以进入负责人审阅，但不满足协议冻结或正式跨主机运行门槛。继续工作的安全边界是静态一致性审查、模型/测试向量与决策材料；远端正式运行必须等待负责人决定和用户协调两端。**
