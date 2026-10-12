---
type: results-report
date: 2026-10-08
experiment_line: rdinp-a-first
round: 0
purpose: completion-and-archive-plan
status: planning-only-implementation-paused-experiments-frozen
source_artifacts:
  - 2026-10-08--rdinp-owner-audit--r00--freeze-readiness.md
  - 6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md
  - 2026-10-08--rdinp-a-first--r00--source-and-scope-snapshot.json
linked_experiments: []
linked_results: []
---

# RDINP / A 优先最小完成与归档方案 / 2026-10-08

## 1. Executive Summary / 本次明确的 Owner 范围

本条用户选择作为**当前工作范围与优先级的明确决定**记录：

> 严格双边、单资源权威；论文主张 C：条件式规范与运行域资格分开；A 优先，B 后置；多方协商暂不纳入；实验扩展继续冻结。

这里 C 是“主张分层方案 C”，不是上一报告的“完成层级 C = paper-ready”；A/B 沿用完成层级 A=implementation complete、B=research-qualified。

范围选择已解决，不再列为待决。它**没有同时批准** D2–D11 的全部选项、R2+L2/attempt 退役、过期重放/在线恢复、生产 Schema 变更或任何主机运行。旧 intake 未修改：其空项是历史记录；不能据其空 D1 否认本次明确的分层选择，也不能反向把本次选择写成整套协议已获批准。

[final-goal-v1](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-final-goal-v1-20260924.md)与[上一 Owner audit](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/2026-10-08--rdinp-owner-audit--r00--freeze-readiness.md)保留。本补充收敛**本轮 A 里程碑**，B 仍为后续资格门槛，不把原最终目标整体标完成。目标状态维持 paused；本轮只做方案与文档记录，没有恢复实现、新测试/validator 或实验。r00 为规划报告占位编号，无新实验轮次；未作 Obsidian 写回。results-report 的三份结构/命名参考文件仍缺失，依现有主技能与 Evidence Propagation 原则保持证据不升级。

## 2. A 路线最小完成条件：七个必过门禁

**A 的定义：**所选双边、单权威协议能按一套无矛盾规范通过可执行客户端/服务端运行，并有同版本本地一致性、故障边界与条件证明证据。它不是“再通过一批审计器测试”，也不要求先取得真实网络/OS 硬界。

A 可以保留“目标域硬界/统计资格未验证”，但不能把**规范语义未定、实现尚缺或已知反例未处理**包装成外部假设。

| Gate | 最小验收条件 | 当前剩余证据缺口 | 对应现有来源 |
|---|---|---|---|
| A1 单一合同 | 规范、Schema、OpenAPI/承载、状态机、错误/幂等/签名前像同版；所有本版 MUST 都有实现或明确的外部条件；无互相冲突条款 | expired INTENT 的绝对 replay MUST 与账本冲突；timingContractDigest 无前像；本地错误尚非完整 wire 映射；截止后恢复边界待选 | 总规范、error matrix；G1/G2/G3/G4 |
| A2 可运行双端 | 仅一个选定承载的 initiator/responder；实际验证消息→持久决定/回执→关联回复→客户端状态推进。每个有效入站请求含合法重放都得到恰一关联回复；新 attempt 与同 attempt 字节规则明确 | OpenAPI/库/审计入口不是实际服务；缺冻结版本的完整双端正负运行记录。旧 V0.4 端点不能只改版本名继承资格 | 总规范、wire interface、resource contract |
| A3 资源安全闭环 | 单权威逻辑资源池中 reserved+committed 不超保护容量；epoch/fencing/幂等、唯一提交、重启与未提交租约清理有可执行路径；明确权威线性化点 | SQLite 局部测试已有，但提交尾段的严格到期语义未闭合；当前清理惰性。不能将“复查时未过期”写成“持久完成未过期” | resource contract、G5 |
| A4 截止与唯一终态 | 分离 ingress、verify、唯一 winner latch、最终发布；deadline 不滑动、等号失败策略明确；timeout/HTTP error 不推断共同 REJECT 或 COMMIT 未生效 | v30 只接 receive 与 completed，未证明 latch；RTO 退役与 C/R 预算兼容待定；阶段完成与终态发布界未统一 | G1、四阶段证明、v30 |
| A5 本地证据贯通 | 同一次 negotiation/phase/attempt 的签名消息、具体发送/接收事件、所选响应、时间记录和 SQLite 效果可对齐、独立复算；保留 known/timeout/unknown 三分支 | Node event-time 单元已留档但归档未收束；新时间线尚未连实际 SQLite/签名链，pending/recovery 时间组合不足。不得回填旧 trace 为 latch | v30、新 Node 运行、旧 signed/trace/resource joint entry |
| A6 条件证明相符 | 给出一般 attempt/消息/截止界及资源一致性条件；有限模型/边界负例与冻结实现相符，失败前提与界外行为明确 | 单往返乘积界已有；全协商证明仍依未定语义、逐有效入站恰一响应、资源尾段/清理/发布假设；要逐项核对，不要求另造大型形式化工具 | full proof obligations、conditional proof、G5 |
| A7 可审计版本与验收 | 一份不可变交付清单固定规范/实现/测试/输入/结果/负证据与接受范围；验收表逐 gate 有证据；版本与运行 ID 不混用 | 无可信 Git HEAD；v30 与较新的 Node 结果处于不同归档阶段；旧 513 项不覆盖全部后续文件，不能加总成一次回归 | 第 5 节归档方案、上一 audit/source snapshot |

A3 的“资源”是否仅为 SQLite **逻辑配额权威**，还是要驱动真实 CPU/带宽控制器，尚未因“单资源权威”而自动决定。最小建议为前者且论文直说 logical resource budget；若要声称真实控制效果，则真实适配器及其原子/补偿安全就是 A 的必需实现项，平台资格再由 B 验证。

A 的全部所选功能在本地可执行并通过上述验收后，可以单独记录“A 完成、B 未完成”；不能顺带将 networkLossBoundQualified、hostTimingQualified 或 fullProtocolQualified 改 true。

### A 不应等待的 B 项

真实 D/Rmax/C/Δ/V/T_commit/J/X 来源资格、目标机抓包/MTU 资格、D7 的 p/c/M/N/独立样本设计、正式跨主机运行及新域统计链均后置。**A 要定义并实现这些条件的检查/参数接口和失效行为；B 才证明特定环境提供这些条件。**示例参数仍只是示例。

D7 B0 七字段历史链保留；A 必须有自己的协议 claim→测试→证据身份表，但**不必为 A 另建整套统计 registry/raw/block/evaluation 系统**。V0.5 新运行域的正向 D7 桥接在 B 再决定，绝不借 B0 改名填充 V0.5 分母。

B0 PROBE 冲突、证书 PREPARED→ACTIVATE、统计 retry 覆盖等只在相应测量/证书功能实际被本版调用时构成 A 依赖。若不调用，应在本版适用性表明确“不属于 A 的前置依赖”，而不是改写历史 D4/D5/D7/D8 为全局已关闭。

## 3. A 仍需确认的最小语义选择

这些是既有功能合同的冻结项，不是自动获准的新功能。推荐不等于本轮已选择。

| Gap | 需决定/补证 | 最小建议与不能省略的义务 |
|---|---|---|
| G1 winner/截止/attempt 退役 | 完成时点是否 R2+L2；RTO 后旧 attempt 是否仍可胜出；发布成本如何计入 | 将 retry interval 与退役窗口分开审阅。例 R=50/C=70 ms，若到 50 ms 即退役，原“C 内可裁决”活性不能照搬；先统一证明再选策略，不擅自冻结 B+L2 |
| G2 expired INTENT | 有效窗口稳定重放与到期后错误的边界、错误承载/客户端未知处理 | 推荐现有 C 提案：过期不复活资源，错误不是权威 REJECT；必须修订绝对 replay MUST |
| G3 timingContractDigest | 移除、明确定义前像，或降级非资格标签 | 推荐明确前像并复算；不可用占位摘要完成 A；不把复算成功称真实时间界认证 |
| G4 截止后恢复 | 本版是否承诺在线关闭 RECOVERY_REQUIRED | 最小建议为不承诺，已有回执只作离线审计/恢复证据；必须明确 OpenAPI/状态机边界。它是额外待决，不由“多方不纳入”自动批准 |
| G5 权威资源线性化 | SQLite 逻辑配额还是外部控制；提交/lease 的权威事件与尾段条件 | 若声称严格持久完成早于 expiry，就需对应检查/条件，如 t_recheck+T_commit<expiry；A 给可执行条件合同，B 再资格 T_commit。不能仅保留原复查并宣称证明完成；同理清理 J+X<=G |
| G6 承载及发布来源 | 一个正式 A 承载；静态测试密钥/信任配置合同；源码基线标识 | 沿用已有 HTTP 候选可减少工作，但仍需明确确认；本地 SHA manifest 可追踪代码，不能冒称 Git HEAD 或批准者认证 |

A 的下一步依赖顺序为：
**确认 G1–G6 → 单版合同 → 双端/资源/终态实现闭合 → 既定范围本地 conformance 与证明复核 → A 证据/版本验收。**
本轮仅列路线；未获恢复实现/本地验证的明确指令前，不执行。

## 4. B 路线前置条件：主机授权、实际端点、运行域资格

B 后置，实验冻结不因下表而解除。先完成 A 并冻结其字节版本，再准备 B 的门禁材料；任何目标机访问亦须有单独授权。

### B1 主机授权必须可执行且限范围

至少明确：授权人和授权时间；目标 Linux/Windows 主机标识；双方操作者/联系人；允许动作（只读预检/启动端点/抓包/故障注入/正式运行分别授权）；软件和配置摘要；接口/端口、数据目录和允许写入边界；时间窗口、进程所有权/PID、停止/失败条件；证据保留和退出清理责任。

不能将“批准 A 规范”当作部署/实验授权，不能将一次只读检查授权当作正式矩阵授权。本轮不申请或使用这些权限，不执行远端/sudo/namespace/relay，也不删除现有运行。

### B2 实际端点门禁

- 目标两端运行的确为同一 A 发布基线，保存源码/构建/配置/运行时依赖与启动来源；审计器不是实际 endpoint。
- 请求入站→严格解析/验签/授权→权威事务→持久回执→响应 egress 有逐事件身份与计时记录；逐有效到达请求恰一响应，不能静默去重。
- 客户端 retry、截止、唯一 latch、最终发布、迟到包和未知效果符合所选语义；同时间戳需可信 ordinal/顺序来源，而非只看数值相等。
- 服务器资源事务、boot ID、单调租约、调度清理和重启行为符合 A；外部控制器只有在声称其效果时才纳入资格。
- Node/Python 的有限一致性不是目标 OS、网络、文件系统或密钥身份的资格证明。

### B3 运行域资格必须分层

| 层 | 必需条件 | 不得替代 |
|---|---|---|
| 运行域与故障模型 | 指定主机/OS/运行时/负载/存储/拓扑、传输与路径；按 negotiation/phase/方向/attempt 定义实际 loss 流、复制/重排政策；声明有效期与失效条件 | 混合接口流 loss-run、单方向 Day60 不能证明 V0.5 双向条件 |
| 时钟/时间界 | 两端 monotonic/boot 来源和采样位置；跨域比较有换算/误差/漂移适用期，或命题仅用各自本机时域；处理/签名/事务/latch/发布/清理成本完整覆盖 | shared-clock 标签、wall time 差、有限最大值不能证明硬界 |
| 资源/持久性 | 权威事务/线性化/重启与 lease 尾段、清理来源；故障范围明确到进程崩溃、OS 崩溃、介质故障哪些已验证 | 本地 SQLite 正常重开不是断电或外部资源资格 |
| 信任/版本 | 已授权主体与密钥/信任锚、来源审批、构建/执行来源、撤销/轮换边界；输入与日志不可混版 | SHA 只能绑定字节，不自动认证审批者或实际执行 |
| payload/capture | 实际最终签名/编码线长、路径 MTU/分片政策、实际 capture argv/PID/过滤器与完整性；所有计划故障和实际 event 对账 | 应用 payload cap、仅首片抓包不是完整流证据 |
| 计划与故障验证 | 预注册有限域、场景/失败规则/全部分母，先门禁后正式执行；界内/B+1、重复/重排、epoch/竞争、失联/重启与丢回执按已定 claim 覆盖 | 失败后盲重跑、删 missing/失败槽不能制造资格 |
| 资格结论 | 硬保证须有可辩护硬界来源；统计路线须提前确定 p/c/M/独立 block/样本数与依赖处理；否则只描述观测 | 统计置信结论不是确定性界；本地 unit 计数不是独立样本 |

B 的待决仍包括是否需要统计资格、具体运行域、D7 新 V0.5 四阶段登记和独立样本方案；此次选择“分开报告”未冻结这些数值或设计。找不到硬界时不得靠扩展实验解决逻辑上不可证明的问题。

## 5. v30、测试、来源与版本的归档闭合方案

这是**执行方案**，本轮未创建发布包、保存结果 validator、v31 或新 Git 仓库。

### 当前归档起点

| 对象 | 已有事实 | 归档状态 |
|---|---|---|
| INDEX-v29 | indexed-loss-node 导航 | 保留原 bytes 与旧链 |
| INDEX-v30 | Python event-time 导航，SHA ce8e007edb822c8fdb6760761c82c3d27a4aa4917aa7b6346e511f79ce226ac6 | 历史快照；“尚无 Node”描述其当时状态，不覆盖改写 |
| indexed-loss-node | 7 tests，51 对照：16 完整成功/35 拒绝，86 Node calls；已有 saved validation | 已有本地记录/复核，不是运行域资格 |
| Python event-time | 7 tests，51 记录：11 接受/40 拒绝，275 pins；已有 saved validation | 已有本地记录/复核，不是 latch/资源效果证明 |
| Node event-time | 7 tests / 28.600530 s / exit 0；66 对照：19 完整成功/47 拒绝，106 calls；283 pins | 运行已留档；独立保存结果复核、报告/新索引归档未完成 |
| 旧 V0.5 513 tests | 单独源快照上的历史回归 | 不覆盖所有后续文件，不和新测试数相加 |
| Git HEAD | 当前目录执行 git rev-parse HEAD 仍非 Git 仓库 | HEAD=null；不存在可引用的当前 commit/tag |

### 六步闭合及放行条件

1. **固定“源码—运行—报告”三个不同标识。**协议版本说明候选语义；sourceSnapshotId 绑定源码/依赖闭包；runArtifactId 绑定那一次原始结果。再给 archiveId 作为归档容器标识。文件名 v30 或日期不替代任何一类摘要，也不自动成为 release version。
2. **保留 v30 与所有被引用的历史 bytes。**由 v30/其前链、来源 pins、源码快照和实际输入/日志/负例确定递归闭包；逐项保存相对路径、用途、长度、SHA、上游摘要。当前源与运行源不同就找 hash 匹配历史快照；找不到即标缺失，不拿当前代码填过去。
3. **只复核已保存结果，不重跑。**在另行批准归档执行后，核对原始进程 stdin/stdout/stderr Base64/bytes/SHA、退出码与 parse 结果、66 对照记录、19 完整成功和47拒绝、106调用及 CLI/API/pin 控制的分类；核查来源前后 pins。Python 对照引用、Node 实际输出及比较算法来源都必须可定位。输入自洽不等于执行真实性；hash 检查不能代替语义复算。若需新增离线复核代码，先明确授权，且不得启动 Node/旧 helper/原 unit 或实验作为“归档复核”。缺字段/复核失败保留原 run，记录缺口，禁止重跑刷绿。
4. **新增归档报告/补充导航，而不修改 v30。**以明确的“基于已保存运行的离线复核”标识写入结果。只有上步通过后，才可生成新索引/补充页，链接 v30 与 Node 记录并说明有限对照范围；所有真实资格 gates 仍 false。未通过则新页只报缺口，不写“完整归档通过”。新页编号在执行时按实际最新版本选择，不预占 v31 或冒充已存在。
5. **建立无自引用环的内容 manifest。**manifest 固定规范/Schema/API、源码/依赖、测试、输入/日志/负例、run/validation/report/index 和本次范围选择记录；manifest 的 digest 放外部封套/校验文件，不把自身 SHA 填进自身。最终压缩包若有，则另算包 SHA；不能用重打包覆盖旧包。记录生成工具/版本/时间和排除项；只有“存在代码文件”不表示已执行。
6. **人工验收归档范围。**逐项可定位、hash 一致、原始记录可解析、失败与缺失不隐去、跨代不混样、scope/false gates 清晰、来源版本可追踪，才可称“该本地证据归档闭合”。它不是 A 完成，更不是 B qualified。A7 还要 A1–A6 的最终同版验收。

### 无 Git 的最小版本策略

不自行 git init/迁移/重写历史。A 的最低可审计来源可以是经 Owner 确认的不可变**内容寻址快照**，HEAD 明确 null，规范版本 + source manifest digest + 运行 ID 同时引用。若 Owner 要求 Git/tag，须先明确协议源码根目录与纳入范围，再以此后新建的 commit 固定发布基线；不得把新 HEAD 回填到旧试验。批准身份/签名来源另列，SHA 不是批准。

建议目录层级（仅示意，尚未创建）：metadata/、source-snapshots/、evidence-original/、reviews/、manifest/。保留原路径到归档路径的映射；不移动、删除或改写 outputs 原始文件。重复字节可以引用同一内容对象，重复 test/run 不能统计成独立科学样本。

## 6. 关键负证据、统计与论文边界

- 租约尾段反例、过期 replay 矛盾、receive≠latch、C/R/退役相容性均为 A 的真实 gap，不能全推给“以后测主机”。
- 真实 hard-bound 取证、目标平台/capture、D7 统计与实际故障独立性是 B 的 gap，不能为了 A 优先偷偷扩展实验。
- 本轮无新统计分析或图。无支持指定运行域资格的已批准分析 bundle，因此不报告成功率/置信区间；unit/vector/process 计数不作科学样本。
- 最重要的调整：**A 的阻塞面收敛为本版语义 + 可运行实现 + 本地证据 + 归档，而非所有 B0/D7/主机资格同时完成。**但“分层”不豁免已承诺实现的正确性。

## 7. Artifact Index 与下一步

[本轮范围与23份来源SHA快照](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/2026-10-08--rdinp-a-first--r00--source-and-scope-snapshot.json)；[v30](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md)；[Node现有运行](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-time-node-candidate-v1/local-run-v1-20261008.json)；[Python event-time合同](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-event-time-candidate-v1/README.md)；[总规范](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md)；[资源合同](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/RESOURCE-LEDGER-CONTRACT.md)；[全协商义务](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-full-negotiation-proof-obligations-v1-20260924.md)；[四阶段证明](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-four-stage-conditional-proof-v1-20260925.md)。

待决依据：[G1 R2+L2](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)；[G2 expired replay](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)；[G3 timing digest](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-timing-contract-digest-open-v1-20260925.md)；[G4 recovery](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-post-lease-commit-recovery-owner-decision-card-v1-20260928.md)；[G5 commit tail](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-commit-lease-tail-audit-candidate-v1/README.md)；[B后置新操作域](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)。

**当前只等待：**先确认本版 G1–G6；若仅希望先收束证据，可以单独放行“已有记录的离线归档复核”，无需解除实验冻结。范围已定，不再重问多方；未获新指令前，不自行恢复实现或 B 路线运行。

