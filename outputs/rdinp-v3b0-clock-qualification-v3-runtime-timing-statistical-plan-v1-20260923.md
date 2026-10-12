# V3-B0 D/Rmax 主机运行域统计资格方案（草案）

状态：前瞻性设计草案；没有按本方案收集的主机样本；阈值、目标可靠度、操作类别和测试运行域均未冻结。它是“有限样本能支持什么”的方案，不是新的实验结果。

## 1. 两种不能混写的结论

### 条件式确定性结论

有限丢包定理只在模型假设成立时给出确定性结论。对 B=2、A=9、固定 operation deadline `9×RTO`，还必须对每个被覆盖的 stop-and-wait 操作成立：

```text
8×D + Rmax < RTO
```

其中 D 是每次 timeout-to-retry 本机调度迟延的**外部保证上界**，Rmax 是从某次 `sendto` 成功返回到该逻辑操作发起端接受匹配响应的**外部保证上界**。标准 Linux/Windows 主机上有限次测得的最大值，不能证明未来每一次均不超过该最大值；若要声称硬上界，需要适用的 RTOS/WCET/调度与网络服务保证，或把结论明确限定为模型假设下的条件定理。

### 统计运行域资格

若没有可用的硬实时/网络服务上界，可以另行预注册一个较弱结论，例如：“在明确描述的 OS、硬件、负载、路由和操作类别分布下，至少 p 比例的完整操作满足 D/Rmax 上限，置信度为 c。”这不是确定性保证，也不能把有限样本最大值升级为 universal bound。研究摘要、协议规范、状态机和运行手册必须保留这一限定。

## 2. 预注册字段（实验开始前必填）

| 字段 | 需冻结的定义 |
|---|---|
| 操作类别 | 每种 stop-and-wait logical operation 独立列出；不得事后把不同消息类合并以增加样本量 |
| 运行域 | client/server 硬件、OS/kernel/build、Python/runtime、调度/电源策略、网络接口/路径、背景负载、时段和故障注入条件 |
| 候选界 | 每类的 RTO、D、Rmax 与严格预算余量 `RTO−8D−Rmax`；所选值必须满足余量 > 0 |
| 目标 | 每个运行域/操作类别要求的成功比例 p、总体置信度 c、同时声明的 family 数 M |
| 重复单元 | 独立运行块的定义、会话重启/间隔、每块的操作数；同一进程中相邻 retry/sample 不能当独立重复 |
| 违反判据 | 单个运行单元中任一 D_i>D、有效匹配响应迟延>Rmax、缺失/非法计时记录，或在预注册场景内未于固定 deadline 得到规定语义终态，均记为该单元失败；不删异常值、不按是否成功完成作条件筛选 |
| 结束规则 | 固定样本量；不得看到结果后延长样本、改阈值、改目标或挑选负载窗口 |

每次 retry dispatch 使用该操作发送端的同一主机单调时钟重建：

```text
D_i = sendtoReturnMono_i − (sendtoReturnMono_(i−1) + RTO)
```

每个可关联响应都保留到达与语义验证时间；成功匹配完成延迟按接口定义从对应 attempt 的 `sendtoReturnMono` 到该操作发送端接受点计算。每个独立操作单元保存所有 `D_i`、匹配响应延迟和端态；不能仅保存均值或成功样本的最小值。故障注入轮次需单列，不与无注入的时序资格样本混池。

### 2.1 重试样本的可观测性

没有发生 retry 的成功操作可以贡献 `Rmax` 观测，但没有 `D_i` 观测；不得把空的 retry 序列解释为 `D=0`。正式 claim 必须在预注册表中给出每个 `(operationClass, runtimeStratum, claimMetric)` 的 `minimumRetryTransitions`，并说明各独立 block 如何获得这些转换。对 `JOINT_D_AND_RMAX` 与 `RETRY_DISPATCH_LAG` claim，候选验证规则要求至少 1 次；若结论要覆盖 B=2、A=9 的最坏调度轨迹，则应研究是否要求每个 block 有 8 次 transitions，而不是仅用一次小于最坏路径的 retry fixture。该值、使其发生的注入方案及是否将 forced-timeout 另作 stratum，仍由研究负责人冻结。

若 block 未达到 preregistered 转换数、没有语义有效的成功响应，或 ledger 无法确定性关联，按冻结的缺失/违反规则留在分母中，不得只分析“碰巧出现 retry”的子集。样本量表中的 M=12/24 只覆盖当前12个逻辑操作家族，以及联合或分拆 D/Rmax 声明；若为 no-loss、forced-timeout、消息大小、生命周期分支或不同 runtime strata 分开作 claim，M 和每类所需 N 必须上调并在采集前重算。

一个单块派生记录 Schema v2 与 synthetic verifier 已作为候选新增：`outputs/rdinp-v3b0-operation-timing-block-evidence.schema.json` 和 `outputs/verify_rdinp_v3b0_operation_timing_block.py`，契约为 `outputs/rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md`；v4 合成快照为14/14，已将 `Rmax` 终点统一为 semantic decision。事件 Schema v2 形状测试为10/10，严格 JSONL/hash-chain parser 为11/11；单端 operation reducer 为12/12；双端 identity/content join v4 为12/12；manifest-bound raw-ledger-to-block builder v2 为6/6。计划键集对账器 v2 合成测试15/15，已可对账预先枚举的 missing/duplicate/unexpected/incomplete keys，但没有接入正式冻结 claim/key table，也不计算统计结果。全部仍是合成用例，不证明采样点真实、网络因果、样本独立性或主机资格；仍无 PCAP/relay join 和 preregistration claim 解析绑定，因此不构成新的运行结果或统计资格。

## 3. 零违反时的预先样本量

把一个独立运行单元视为 Bernoulli：整单元所有计时量均不越界且按场景终止为 pass，否则 fail。对 M 个同时声明的运行域/操作类别，Bonferroni 分配单项显著性 `α/M`；在固定样本量 n 且观察到零违反时，单项超界概率的精确单侧上限为：

```text
q_upper = 1 − (α/M)^(1/n)
```

要以 family-wise 置信度 `c=1−α` 支持每个单元 pass 概率至少为 p，零违反所需最小 n 为：

```text
n = ceil( ln(α/M) / ln(p) )
```

下表仅示例 `α=0.05`，显示每个声明单元所需的独立运行单元数；M 是同时检验/声明的总数，应由最终 operation classes × operating profiles 预注册决定。

| 同时声明数 M | 每类 ≥99% pass、总体95%置信 | 每类 ≥99.9% pass、总体95%置信 |
|---:|---:|---:|
| 1 | 299 | 2,995 |
| 2 | 368 | 3,688 |
| 6 | 477 | 4,786 |
| 12 | 546 | 5,478 |
| 18 | 586 | 5,884 |
| 24 | 615 | 6,171 |
| 36 | 655 | 6,576 |

这些是**每一个声明单元**的 n，不是所有类别合计的 n。对照当前24类wire-message inventory，统计基线应按12个逻辑stop-and-wait操作家族计数：11个client发起（CERT_START、PROBE、LIFECYCLE_OBSERVE、TRIAL_FINISH、MATRIX_FINISH、FINALIZE_BEGIN、FINALIZE_SAMPLE、FINALIZE_COMMIT、CANDIDATE_GET、CANDIDATE_RECEIVED、CANDIDATE_ACTIVATE）和1个server发起（TRANSFER_CHUNK）。若每家族使用一个联合(D,Rmax)通过/失败判据，则基线M=12；若D与Rmax分开作独立声明，则M=24。对照此更正，旧草案中的10+1家族/M=11及其M=22分拆属于漏算MATRIX_FINISH，现已从基线样本量表和说明中移除。生命周期分支、消息大小、角色/方向、负载/网络条件如果分别声明，会继续增大M；不同代码路径不得为减少样本量而事后合并。分类复核脚本`outputs/derive_rdinp_v3b0_timing_claim_inventory.py`从`outputs/rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json`核对24种消息恰好组成12对；最新快照`outputs/rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json`（SHA-256 `c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a`）为`INVENTORY_ONLY_NOT_QUALIFICATION`，不是主机样本或资格结果。独立统计模块的合成算术/数值对照见`outputs/rdinp-v3b0-clock-qualification-v3-statistical-math-check-v2-20260924.json`（12/12；SciPy Beta 分位数对照，非主机数据）。示例假设各独立运行单元来自同一预注册运行域且可视为独立、代表性抽样；若存在日内/会话/负载簇相关，必须以独立 session/block 为抽样单元或使用预注册的聚类模型，不能把同一长会话里数千条消息冒充为数千个独立样本。出现非零违反时，不适用“零违反样本量表”；需按固定 n 报告精确单侧二项上限、原始违反数及所有失败，且不得把失败剔除。

## 4. 解释边界和决策

- 本地候选 profile `D=100 μs, Rmax=70 ms, RTO=80 ms` 只是算术 fixture，余量9.2ms；不是样本、平台界或本方案冻结阈值。
- 旧 V2/V3-A2/V3-B0 attempt 结果不自动进入本方案样本，因为它们采用的代码、目的、字段、PCAP/运行环境和预注册单位不同；除非在实验前证明完全可比并更新预注册，否则只作历史诊断。
- 当前 retry-timing profile Schema虽列有`OBSERVED_HOST_PROFILE`与`CONDITIONAL_OBSERVED_ENVELOPE`标签，但 profile 对象还没有绑定统计计划、原始事件账本摘要、独立样本单元、n/违反数、置信上界或运行域身份；v9观察年龄合成检查仍把`hostBoundQualified`固定为false。报告信封候选 Schema为`outputs/rdinp-v3b0-timing-qualification-report-candidate.schema.json`；最新v10合成结构/语义检查为16/16，且会复算fixture精确区间（`outputs/rdinp-v3b0-clock-qualification-v3-timing-report-schema-check-v10-20260924.json`）。它仍未解析真实主机文件、重算真实主机统计结果或审查外部硬界，不能仅把profile/report标签改成“qualified”就视为资格通过，实际 profile 仍须保持`NOT_HOST_QUALIFIED`。
- “没有观察到超界”只能支持指定运行域内的统计陈述；不能证明任意负载、任何未来运行或无限时间内的硬上界。
- 若论文主张仍要求确定性截止时间保证，优先寻找可执行的硬上界合同；若只有通用分时操作系统和实验室网络，则把统计运行域资格作为独立工程结果，理论保证仍须条件化。
- 不生成结果图：当前没有本方案的观测数据。此表为样本量设计，不是性能数据；不进行均值差异检验或虚构置信区间。

## 5. 现阶段不可声称

当前没有冻结 p/c/M、操作类别清单和独立运行单元，也没有 D/Rmax 主机测量。因此不能说“V3-B0 主机资格通过”，不能用上述样本数替代正式资格运行，更不能据此解锁 V3-B composition 矩阵。冻结前需由研究负责人选择结论层级（硬边界条件式定理 vs 统计运行域资格），再决定目标可靠度/置信度和运行域范围。

## 6. 2026-09-24 本地工具链状态增补（synthetic only）

已新增 manifest-bound endpoint-ledger→operation-block builder 与 exact frozen-key-set reconciliation candidate。单端事件 Schema/parser/reducer、双端 identity/content join、block verifier/builder、计划键聚合器及字节 manifest 测试合并回归95项，0失败；另有1项symlink测试因本机 Windows 环境不能创建符号链接而跳过。计划键聚合器快照为`outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v2-20260924.json`（15/15），能显式保留完全缺失、重复、额外、未绑定和不可评估键；该工具不计算统计区间，不把缺失资料伪装成已观察的 Bernoulli 失败，也不授予资格。报告 Schema/算术相邻回归亦通过；全部摘要只对应本地 synthetic fixtures。

仍无 frozen machine-readable preregistration claims/key set；当前 preregistration 中的`p/c/M/N`、独立抽样单元、runtime/fault 分层、每block retry覆盖与最终结论路线未由研究负责人选择。builder 仍报告`registeredClaimBoundToPreregistration=false`，因此真实接入聚合器不会得到可资格的 PASS。真实 PCAP/relay 归因、两端采样点审查和 Linux/Windows 主机证据均未完成，本次没有运行远端实验。
