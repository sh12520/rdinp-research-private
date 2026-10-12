# RDINP V3-B0 跨文档语义与证据绑定审计 v1

日期：2026-09-24  
方式：仅本地只读对照当前 interface、preregistration、machine candidate profiles 与聚合快照；没有运行实验或改动源规范。  
结论：存在若干**有意保持 OPEN 的候选/冻结差异**，不能生成统一冻结 profile；当前材料仍明确禁止正式 host run。

## 1. 本轮核对的文件与摘要

| 文件 | SHA-256 |
|---|---|
| `rdinp-v3b0-clock-qualification-v3-interface-draft.md` | `1c613d363252d4b0fc650c50fe1bd89cd40a8f961cd7d399e27acc4b191a707a` |
| `rdinp-v3b0-clock-qualification-v3-preregistration-draft.md` | `1d5700354dcd5090fd12ac94fda93492589f87815a35be87946320b7ec00af89` |
| `rdinp-v3b0-qualification-candidate-profile-v1-20260924.json` | `9a15f0803a4f71194536d4ab2a406aca1c00ec85e05ca93b8c649cbb6b61c6ca` |
| `rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json` | `7aafb0321acf32f327cc3797369665cc98d0c899148f5ef020b7bea6c7bcbe16` |
| `rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v37-20260924.json` | `182b13bf738301246d4c0173336050d27712e4038931ecc452b88446aa7034af` |
| `rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v3-20260924.json` | `463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d` |

## 2. 对齐且有本地证据支持的合同

| 项 | 当前对照结果 | 证据边界 |
|---|---|---|
| burst/retry | Interface/preregistration 与 candidate profile 都以每方向 `B=2`、最多 `A=9` 为候选基线 | 只支持注册 loss-word 模型，不是任意网络/调度保证 |
| operation deadline | 固定且不可滑动；首个本机成功 `sendto` 返回为起点；候选 `start + A×RTO` | 三份材料语义相符；真实 timer/callback 仍未证明 |
| RTO 分类 | ordinary `250 ms`、freshness-critical lifecycle `80 ms` | 均为候选参数；80 ms 不得泛化到所有消息，也不覆盖已冻结 V3-B 的 250 ms profile |
| 应用 payload | 上限候选 `1000 bytes`；超过上限发送前拒绝 | 35 固定最大字段向量覆盖 24 消息类型，CPython 3.13.9 与 PowerShell 5.1 对同一向量哈希 `463593e3…43408d` 得到相同 CJSON 长度/摘要；9 个 Draft 2020-12 Schema 对 35 正例通过，并拒绝 35 个未知属性及 35 个缺失 `type` 变异；最大为 `B0_TRANSFER_CHUNK=972 bytes` |
| 包/主机状态 | v37 snapshot `status=PASS`、`valid=true`、125 tests、0 failures | 同一 JSON 明示 `protocolDecisionFrozen=false`、`hostEvidenceQualified=false`、`formalHostRunAllowed=false`；此为 synthetic/schema/model audit，不是 host qualification |

**线长仍有的缺口：**现有固定向量仅证明给定边界实例，不证明全部合法值、Linux 目标 Python 3.12.4、生产 serializer 在每次 `sendto` 前的实际断言、物理路径无 IP fragmentation，或目标 tcpdump 能完整收录续片。不得把 972-byte UDP payload 当作路径 MTU 证明。

## 3. 冻结前必须解决的语义断层

### C1 — D11 选择尚未成为协议/预注册语义

- Candidate profile 暂选 B（RTO 到期退役 attempt）+ L2（atomic terminal latch）；它同时标记 `approved=false`。
- Interface/preregistration 仍把 A/B/C、L1/L2、deadline/Rmax endpoint 留作 D11 开放分支；预注册还记载旧参考模型会在 operation deadline 前接受已发 attempt 的迟到响应。
- 这是“未批准候选”与“草案仍开放”的状态差异，不是可以自动覆盖的文案错误。负责人选定后必须同步 interface、状态机、endpoint timing profile、event ledger、两端实现、validator 与 plan hash；在此之前不得声称迟到响应语义已冻结。

### C2 — protocol completion Rmax 与 semantic timing claim 不是同一端点

- Main candidate profile 将 `rmaxEndpoint=CLIENT_TERMINAL_LATCH`，并要求 `terminalLatchMonoNs` 在锁临界区采样。
- Typed timing profile v2 标记 `protocolCompletionEndpoint=UNRESOLVED_D11`、`timingClaimEndpoint=SEMANTIC_DECISION`、`maxSemanticToTerminalLatchLatencyNs=null`，且为 `SYNTHETIC_ONLY` / `NOT_HOST_QUALIFIED`。
- 因而它最多支持语义端点的 synthetic 例子，**不能**证明候选 L2 的 protocol-completion `Rmax`。若负责人批准 L2，必须给出有依据的 `Q_latch` 上界，并验证 `R_completion=R_semantic+Q_latch`；没有 Q 不得当作 0。

### C3 — D 与 Rmax 当前没有可用于目标运行域的上界

- Main candidate profile 的 `runtimeBounds` 明确 `UNPROVEN`，`maxRetryDispatchLagNs=null`、`maxSuccessfulResponseLatencyNs=null`。
- Typed timing profile 中 `D=100000 ns`、`R_semantic=70000000 ns`、`RTO=80000000 ns`，是 synthetic-only 数字。算术上 `8D+R_semantic=70.8 ms < 80 ms`，语义端点余量 9.2 ms；这不是服务器/Windows 硬界，而且 `Q_latch` 未知，因此不能推出 L2 completion gate 通过。
- 冻结 deterministic claim 前，须说明 D、Rmax（以及 L2 时 Q_latch）的测量端点、运行域、证据来源、保守性与失效条件；observed maximum 不能直接称为硬界。若改走统计资格，需另行批准并预注册概率目标、置信度、多重声明数与独立 block，不能替代原确定性保证。

### C4 — S1 服务端一致性方案仍待正式选择

- Main candidate profile 提议单一权威线性一致 store（S1）：PROBE 记录提交后才 ACK；FINISH 从同一权威状态读并与 terminal latch 串行化。
- Preregistration 仍把 S1 或带 commit watermark 的 S2 作为未决设计可能性。
- 若选择 S1，应将其收敛为唯一冻结语义并用真实事务/并发/重启测试证明；若选择 S2，须先版本化 wire Schema、版本水位、等待 deadline 与 fail-closed 规则。最终一致且无水位不可作为“已确认样本必能被 FINISH 读到”的成功合同。

### C5 — PROBE 同 attempt 内容冲突没有冻结的 wire 处置

Interface §4 / reason enum 对 `PROBE_ATTEMPT_CONTENT_COLLISION` 明示未定：新增 reject 消息、由 TRIAL_FINISH_ACK 返回冲突终态，或仅保留 host failure。该选择会影响双方终态与有限 deadline，必须由负责人确认；当前 candidate profile 的 terminal absorption 不足以单独确定 wire reason。

## 4. 内容绑定范围不足以充当 release lock

v37 aggregator 当前直接绑定 `v3b0PreregistrationDraftSha256`，且该值与本轮读取的 preregistration 文件 SHA-256 相符；其余输入包括协议 spec/schema、timing contract、父快照及 crosswalk 实现/测试。但 v37 输入表**没有直接列出当前 interface draft 与 main candidate profile 的 SHA-256**。由于 v37 本身是 terminal-outcome crosswalk 子审计，不能据此推断它一定漏做自身范围内的绑定；但它也不能充当整个冻结包的单一 release lock。

冻结 release candidate 应另建一个总 manifest，至少直接固定：接口规范、所有闭合消息 Schema、机器 profile、endpoint-typed timing profile、fault attempt-reference map、预注册/计划、reference model、validator、双端 build identity、金样例和 host-evidence schema。每项需带版本/摘要；approval identity/provenance 需单独解决 D10，裸 SHA-256 只证明内容身份、不证明批准人身份或代码确实执行。

为避免等待批准期间的审阅文件版本串用，本轮另建 `rdinp-v3b0-review-source-pin-set-v1-20260924.json`，对当前核心草案、候选 profile、消息 Schema、模型与所选验证快照直接 pin SHA-256。随后补入 V3-B0 三条跨主机候选计划、计划 Schema、语义校验器和单元测试的 pins。它明确 `notAReleaseManifest=true`、`approved=false`、`formalHostRunAllowed=false`；不是 raw evidence manifest，也不是最终发布锁。自身摘要须由交换/归档环节外部计算，不能在文件内自包含。

新增机器计划的本地校验结果为 `valid=true`：三条 trial 与预注册 ID 一致，fault group/event 数为 10/24，6 项计划源绑定通过；校验器另复算了 attempt-reference map 引用的 8 份消息 Schema SHA-256，并确认 24 种消息的 attempt 字段在各自类型分支中存在且必需。9 项单元测试通过，含 Schema 摘要篡改与计划嵌套未知属性负例。专用 Python 子集校验器逐层检查计划实例，之后在本机 Anaconda Python 3.13.9 / `jsonschema` 4.25.0 上用 Draft 2020-12 引擎对候选计划 Schema 和 8 份消息 Schema 做 meta-schema 校验，并对候选计划实例校验；9 份 Schema 均通过、实例错误数为 0。计划状态仍为 `CANDIDATE_NOT_FROZEN`，D11=`OPEN`、runtime bounds=`UNPROVEN`，且 `formalHostRunAllowed=false`。新增计划只把设计转成可审阅、可重复核验的机器材料，不改变任何批准或运行门禁。

目标回归集合的 10 个无依赖模块在 Python 3.14.4 下 69/69 通过；另两个 `jsonschema` 依赖模块因该解释器未安装该包而无法导入，随后已在现有 Anaconda Python 3.13.9 / `jsonschema` 4.25.0 下 18/18 通过。候选计划专属模块为 9/9。之后 13 个选定模块又在 Anaconda Python 3.13.9 下统一复跑，96/96 通过；这不是整个仓库测试套件的声明，也不代表端点资格。完整结果见 `rdinp-v3b0-local-regression-subset-check-v1-20260924.json`，并已纳入审阅 pin set。

## 5. 当前阶段门禁

| 门 | 当前状态 | 解除条件 |
|---|---|---|
| 本地固定 wire vectors / closed-schema cases | 部分通过 | 把完整向量/Schema 纳入最终 release manifest；补 Linux 目标 runtime 和真实 endpoint `sendto` 检查 |
| D11 / PROBE collision semantics | OPEN | 负责人书面裁决并同步所有语义消费者 |
| S1/S2 server storage semantics | OPEN | 决策 + 端点事务/并发/重启证据 |
| `8D+Rmax<RTO` runtime bound | BLOCKED / UNPROVEN | 可辩护的运行域上界；L2 时含 latch reserve |
| 完整冻结 artifact/hash | NOT READY | 解决上述决定后重建统一 manifest、plan identity 与签认记录 |
| 三条试验的机器可读候选计划 | LOCAL CANDIDATE PASS / NOT FROZEN | 负责人裁决未决语义后生成并批准最终 plan identity；当前计划不得用于正式运行 |
| 正式双端矩阵 | NOT AUTHORIZED | 全部本地/端点门通过且用户协调 Windows 与服务器之后再做 |

本轮只新增审计记录与修正 readiness index 的向量状态文字。没有修改 interface、Schema、profile、preregistration 或旧 evidence；没有启动 Windows/服务器 run、sudo、capture 或正式矩阵。

## 6. 下一步

1. 先由研究负责人逐项裁决 D11（A/B/C、L1/L2、deadline 与 Rmax endpoint）、S1/S2 及 PROBE collision 的 wire 语义。
2. 根据批准结果只修改新的候选版本，不覆写旧 attempt；同步状态机、Schema、ledger、两端 oracle 和 preregistration。
3. 生成覆盖全部规范与可执行来源的 release manifest，并重新运行本地静态/模型/跨语言 gate。
4. 若仍要求“确定性保障”，先解决目标运行域 D/Rmax/(Q_latch) 的可辩护上界；否则将统计性资格作为独立、明确降级的研究问题提交负责人批准。
5. 在用户协调两端之前，不启动远程正式实验。

本轮新增的候选计划工件：`rdinp-v3b0-crosshost-matrix-candidate-plan-v1-20260924.json`、同名 `.schema.json`、`validate_rdinp_v3b0_crosshost_matrix_candidate_plan.py` 与 `test_rdinp_v3b0_crosshost_matrix_candidate_plan.py`。它们已加入审阅 pin set；hash pin 只绑定字节，不代表批准。
