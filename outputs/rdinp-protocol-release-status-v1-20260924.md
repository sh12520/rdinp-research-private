# 6G-RDINP 协议规范与接口：发布状态账本

更新时间：2026-09-24。此文件记录候选成果与未满足门禁；不是发布批准。

| 组成 | 现有证据 | 当前结论 | 下一门禁 |
| --- | --- | --- | --- |
| 资源感知与终态安全 | V0.4 composition core；Day59 资源语义 12/12、Day60 限定矩阵 72/72；V0.5 [多智能体资源账本候选](6g-rdinp-v0.5-reliability-candidate/RESOURCE-LEDGER-CONTRACT.md) | 旧证据仅覆盖限定单主机/单方向初始丢包；新 SQLite 候选检查并发不超额、epoch、幂等、进程退出后重放与释放超界侦测；`inspect_invariants()` 新增同文件 COMMIT 回执/上下文/请求指纹摘要复算（仅自洽审计），但**无合格定时清理器**，资源效果仍未被独立复核，不能外推真实无线或全链路确定性 | 资源账本接入已验签真实端点、定时释放/恢复时延资格、双向网络故障矩阵与权威非提交回执 |
| 消息/接口 | V0.4 JSON Schema、OpenAPI、A2A 映射；本地 composition core conformance PASS；V0.5 [状态机候选](6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-STATE-MACHINE.md)、[封闭消息 Schema](6g-rdinp-v0.5-reliability-candidate/negotiation-message.schema.json)、[HTTP 绑定候选](6g-rdinp-v0.5-reliability-candidate/negotiation.openapi.yaml)、[线缆语义](6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-WIRE-INTERFACE.md)及[安全/紧凑承载候选](6g-rdinp-v0.5-reliability-candidate/security/README.md) | V0.5 请求/响应绑定 **JCS 完整签名逻辑请求**；JSON/CBOR 往返关联一致，独立 Python 解码并验签 Node 的 12 条紧凑合成消息。摘要前像及 ES256/JWS/COSE 跨语言向量可本地检查；实验性 COSE/CBOR 样例 676–812 字节，但 1400 字节界对任意标识不成立，真实无线资格未取得 | 实际双端实现、生产信任根/密钥归属、承载 MTU 与 A2A 映射资格验证 |
| 单次双向往返界 | 有限状态检查；B=1 的 `A=2` 反例、B=2 的最小 `A=9`；最新 7/7 focused tests（包含操作开始时既有方向丢包连续计数） | 在明确一请求一响应、两方向连续丢包界和及时处理假设下，候选界为 `(Bq+1)(Br+1)` | 将[单次往返候选接口](6g-rdinp-v0.5-reliability-candidate/README.md)与四阶段协商证明、实际计时界结合 |
| 完整协商截止时间与终态 | [V0.5 证明义务](rdinp-v05-full-negotiation-proof-obligations-v1-20260924.md)、四阶段/拒绝分支计划 8/8、[合成终态账本](6g-rdinp-v0.5-reliability-candidate/negotiation-terminal-trace.schema.json) 14/14、终态发布成本 sidecar 候选 8/8 | V0.5 完整本地套件最新 158/158；Node.js 独立复算四阶段计划并与 Python 交叉测试，覆盖同构/异构计划、边界、重复键、非整数写法和 safe-integer 溢出；候选账本逐阶段检查 attempt 上限与持久逻辑消息身份；本地 HTTP/消息对校验器对错误方向的合法消息返回结构化拒绝，发起端字节序列与终态/恢复 trace 逐阶段联结并按实际请求条目核算预算，但不证明捕获来源；账本本地 API 对四阶段各 9 个有效到达 attempt 逐次返回稳定语义体，调用方提供的到达—响应映射可检测静默去重、额外回复与错阶段回复，但真实网关响应生成及硬时延仍未证明；顺序、重试、消息数、deadline 与输入账本的成功/拒绝/超界/恢复语义可检验；`V_R/V_C` 数值只做绑定与算术检查，来源及终态发布硬界仍为 OPEN；资源效果未独立复核，持久回执摘要的同库一致性审计不构成真实性证明，真实 D/Rmax 与跨主机时钟仍未证明 | 取得终态发布成本证据，接入真实端点、签名验证、持久资源账本、PCAP 和逐阶段事件；做资源/重启/反例测试 |
| 签名与身份 | V0.4 ES256/JWS/COSE 向量与大小门禁；V0.5 确切摘要前像、临时 ES256 签名负例、独立 Python JWS 验签 | 合成对象上有局部跨语言签名/摘要证据；旧 COSE Ed25519 编号错误，V0.5 Schema 暂不声明 Ed25519；未证明生产身份、端点最坏时延或批准来源 | D10 信任根/签署者/构建来源决策，Ed25519 修正后独立测试及端点签名时延界 |
| 跨主机时钟与真实网络 | V3-B0 候选模型和合成账本；历史 V2/attempt3 失败证据保留 | `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` | D1–D11、D/Rmax 主张、capture/PCAP/双端实现门禁；用户协调后才可正式运行 |
| 统计 claim 身份 | D7 schedule v1 与 v1 registry 兼容性审计；v2 [故障层候选](rdinp-v3b0-d7-registry-v2-candidate/README.md)及独立 Node 身份链复核 | v1 registry 丢失 `faultStratumId`；v2 候选审计器核对 registry→plan→evaluation 完整键多重集和原始字节哈希，隔离候选生成器机械展开计划键并发出 `MISSING_EVIDENCE` evaluation 行。Python/Node 双实现最新 29/29 synthetic tests；仍未接入现有实际 builder/ledger/聚合器 | 负责人决定故障层是否独立 claim；再版本化真实流水线与 p/c/M/N、独立 block 规则 |

本轮已复核：V0.4 composition core 原有一致性测试 PASS；新增双向界测试 6/6、V0.5 Python 候选套件 80/80（含 17 个资源账本测试、4 个跨语言 JWS 签名/摘要检查、3 个 JCS 整数域测试、6 个独立 CBOR/COSE 检查）、V0.5 Node 安全/承载测试 13/13、D7 v2 候选 Schema/映射与身份链测试 12/12。账本新增两智能体 INTENT/COMMIT/到期事件的 30 种合法顺序有限检查，各步均不超额且至多一次提交。V0.5 到期预约的可摘要绑定 `COMMIT_NOT_APPLIED` 回执体、临时密钥 JWS/COSE 向量与跨语言检查均通过，但不含真实到期证据；进程突退重放与持久回执篡改均有失败关闭测试。账本要求可信启动身份；启动身份变化时原子递增资源 epoch、失效未确认旧预约、保留已确认提交；旧库缺启动身份时拒绝隐式迁移。但尚无实际 OS/资源控制器恢复资格。未提交回执仅是截止时间**之后**的恢复证据，原阶段预算不能隐式延长，在线恢复请求与有界恢复期限尚未定义。D7 身份链测试只检查候选多重集与哈希，不是实际统计聚合器。以上均为本地/合成验证，不是正式网络资格。早期消息形状/账本样例的签名为占位符；跨语言 signed fixture 则用每次生成的临时 P-256 测试密钥，不能误报为生产端点认证。

最新本地增量：V0.5 Python 候选套件为 **92/92**，其中资源账本 **18/18**；INTENT 持久决定重放现校验结构、预约绑定和摘要，正/负决定体摘要篡改均失败关闭。消息对校验器也独立复算 `decisionDigest`/`receiptDigest`，结构正确但摘要错误的决定或回执失败关闭；此前的合成占位摘要已改为按确切前像计算，跨运行时签名向量仍通过。合成终态审计现覆盖两次 INTENT 决定冲突的 `RECOVERY_REQUIRED` 分支，不能把冲突误报为权威拒绝；四阶段均完成且两次 COMMIT 回执摘要一致时，也不能把该轨迹重新标成远端效果未知的恢复。新增完整终态轨迹↔原始消息对的跨产物核对：即便二者各自通过，也必须逐阶段匹配 attempt、摘要、结果种类与提交绑定，否则失败关闭。该核对不覆盖未完成交换，且未独立验签、验证时间戳来源或复核远端资源效果。HTTP 候选接口已把入站路由/计划结构门禁与受限 ES256/JWS 验签合成为本地样例检查；该检查的 `safeToApplyResourceEffect=false` 恒成立：调用方提供的公钥与身份不等于生产信任根，持久 nonce/实际端点/资源事务尚未连接。上文 80/80、17/17 为更早快照。没有新增真实 HTTP 承载或外部存储资格。

D7 v2 候选身份链测试现为 **14/14**：新增预注册文档原始字节与 registry 自述 SHA-256 的独立核对，并验证 CLI 对错误来源字节返回失败；`identityCompatible` 不再被误读为已核对该来源，未传入来源时 `sourceBytesCompatible=false`。这不构成外部审批 pin 或真实统计资格。

最终协议仅在规范、接口、参考实现、证据链和所声明运行域门禁一致时才能标记可发布；未验证性质必须留在限制声明中。动态发现暂不纳入第一版。

新增[四阶段条件式证明稿](rdinp-v05-four-stage-conditional-proof-v1-20260925.md)，区分单阶段双向丢包计数紧界、顺序组合的响应到达界、终态发布成本和资源/时钟外部前提。示例计划经现有校验器通过，独立复算拒绝/提交响应界为 950/1910 ms；相应守卫余量 50/90 ms、按阶段截止求和的保守余量 30/50 ms。余量并非 `V_R/V_C`、D/Rmax 或实际主机的测量上界，故没有改变发布阻断状态。

新发现一项[失效 INTENT 重放语义待决项](rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)：状态机的无条件“同一键/内容 MUST 重放原决定”与参考账本在预约 `EXPIRED` 后返回 `RESERVATION_EXPIRED` 错误不一致；对应本地单测 1/1 通过。已列 A/B/C 方案并建议保守 C 供评审，未替负责人修改消息枚举或线上 Schema。该错误不是权威 `RESOURCE_REJECTED`，也不能算原四阶段按时终态。

形成[V0.5 协议与接口总规范候选](6g-rdinp-v0.5-reliability-candidate/RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md)，把消息、ID、HTTP 操作、资源/终态、双向丢包条件式定理、证据和未决门禁收束于同一入口；它不覆盖各组件原始定义，也未获冻结。汇总时发现[计时合同摘要前像待决](rdinp-v05-timing-contract-digest-open-v1-20260925.md)：`timingContractDigest` 现仅被形状/签名对象约束，未有可复算前像或独立可信来源，不能当作已认证的时间界。没有修改候选线上 Schema 或生产消息枚举。

V0.5 Python 候选套件现为 **93/93**，资源账本 **19/19**。新增 COMMIT 事务中租约跨越的受控时钟负例：旧账本会在首次检查时尚未过期、随后已过期的情况下提交；候选参考实现现于资源状态转换前复查并给出持久 `COMMIT_NOT_APPLIED`，负例与全套测试均通过。此复查**不证明**最终 SQLite commit/外部资源控制器线性化时刻仍在租约内；尾段 WCET 与实际时钟界仍是发布阻断项。

V0.5 Python 候选套件现为 **94/94**，资源账本 **20/20**。新增 COMMIT 前持久 OFFER 结构/行绑定复核：旧路径在 OFFER 体状态被改写而摘要保留时仍可提交；修订后的本地参考账本失败关闭，负例验证无新 `COMMIT_APPLIED`。由于未保存原 INTENT 响应稳定前像，这不能独立复算 COMMIT 路径的历史决定摘要或抵御可重哈希的数据库篡改；不得升格为生产持久性/认证资格。

V0.5 Python 候选套件现为 **95/95**。新增[操作—输入—输出—错误矩阵](6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-OPERATION-ERROR-MATRIX.md)，逐项区分签名资源决定/回执、HTTP problem 和本地终态；修正候选 OpenAPI 对 COMMIT `200` 的过窄描述：签名 `COMMIT_NOT_APPLIED` 回执是到期后的恢复证据，不能写成已持久提交或由 HTTP `410` 代替。此为候选接口注释与静态测试，不证明实际端点的错误映射或恢复资格。

负责人下一步最小选择已整理在[先 D1、后 D7 的决策卡](rdinp-next-owner-decision-gate-v1-20260924.md)。该卡仅供评审，没有代填任何决定或放宽正式实验门禁。

V0.5 Python 候选套件先前本地快照为 **97/97**。新增[多方范围缺口与反例](rdinp-v05-multiparty-scope-gap-v1-20260925.md)：三个发起者对同一资源池各自做双边协商，前两项提交、第三项拒绝，资源容量仍安全，但不能据此声称三方对**同一个意图**达成原子共同终态；当前闭合消息 Schema 也拒绝 `groupId`。这是本地顺序执行的范围检查，不是并发或真实网络资格。最终目标中的“两个或多个智能体”究竟要求独立双边协商，还是单一意图的 N≥3 方共同协商，仍待研究负责人确认；未擅自扩充线上消息或发布主张。上述 95/95 等数字是历史快照，不代表当前完整套件数。

`timingContractDigest` 的 B 方案现有[独立候选前像/算术校验器](6g-rdinp-v0.5-reliability-candidate/timing-contract-b-candidate/README.md)：以域分离 JCS 对象绑定计划原始字节摘要、Profile 摘要与拒绝/提交终态发布预算，检查严格截止余量及 INTENT 消息摘要一致；固定合成向量和负例使 V0.5 Python 套件达到 **103/103**。它未接入线上接收/资源效果路径，Profile 摘要来源与 `V_R/V_C` 硬界均未获资格；`qualified=false` 恒成立。B 仍是待负责人选择的提案，不能把通过测试写成正式时间合同认证。

资源账本的最新本地快照为 **23/23**，完整 V0.5 Python 候选套件为 **106/106**。候选 SQLite 行新增初始 INTENT 响应稳定上下文与独立决定摘要；COMMIT 前复算持久 OFFER，并与初始摘要比对。改写 OFFER 后重新计算其体内摘要、或单独改写保存的上下文，均在本地负例中失败关闭且无新提交。缺这两列的旧候选数据库拒绝隐式迁移，该负例亦已本地复核；旧文件和实验归档未被改动。此前 94/94 时“未保存原稳定前像”的局限是**历史状态**，现仅对本地参考模型的单行损坏检查有所收窄；同一未认证数据库可被整体改写、外部资源控制器不一致、生产信任根与硬时延界依然未获证明。

预约失效 INTENT 重放的[隔离 C 方案接口样例](6g-rdinp-v0.5-reliability-candidate/expired-intent-replay-candidate-c/README.md)现与原账本异常连通测试，给出候选 `410 application/problem+json` 和保守本机分类：未可能发出 COMMIT 时为 `ASSUMPTION_BOUND_EXCEEDED`，可能发出时为 `RECOVERY_REQUIRED`；二者均不把 problem 当作权威 `RESOURCE_REJECTED` 或未提交证明。V0.5 Python 套件现 **110/110**。INTENT OpenAPI/正式状态机未据此修改，A/B/C 仍待负责人选择；该映射不含实际 HTTP 端点或承载认证。

另建[固定成员 N 方 B 方案隔离候选](6g-rdinp-v0.6-nparty-option-b-candidate/README.md)，不改变 V0.5 双边协议。单权威顺序模型穷举三成员 48 个投票/到达次序组合；两波计划按 `A=(Bq+1)(Br+1)` 复算成员级重试、全员截止与逻辑数据报数；成员侧模型把共同权威决定、单机超时、迟到提交和冲突决定区分开。本地候选测试 **15/15** 通过。方案 B 范围仍待负责人确认；没有签名消息、持久 group journal、并发资源池或真实 D/Rmax/跨主机资格，因此不能声称已满足最终多方协议交付。

该隔离候选现增加四类闭合消息 Schema（`GROUP_PREPARE/VOTE/DECISION/ACK`）、跨字段绑定校验和 `messageAttempt` 内容冲突 guard。消息/成员侧测试扩展后该候选套件为 **21/21**；验证了签名之外的 group/intent/member-set/plan/resource/decision 摘要关联、相同 attempt 完全相同重放、同 attempt 冲突内容失败关闭及 ACK 绑定。摘要仍只是内容摘要，签名/可信身份、部署状态机、持久日志、互操作端点均未实现；这不改变负责人决策及 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 状态。

N 方候选再加 SQLite 共享资源 journal，使用 `BEGIN IMMEDIATE` 将当前容量检查、唯一 group 决定及 COMMIT 资源占用放入同一候选事务；本机竞争负例测试确认两个同 epoch group 争抢 600/1000 时至多一个 COMMIT，且三个 400/700 group 的六种串行顺序均最多两个 COMMIT。还覆盖 vote 冲突、决定/ACK 重开回放、epoch 变化、保留已提交租约以及到期释放；候选全套 **29/29** 通过。该结果只说明当前本地 SQLite/测试进程模型的有限语义，不证明目标文件系统断电持久性、崩溃恢复、外部资源执行或真实网络资格；消息校验器尚未集成 journal。方案 B 仍未获负责人确认。


为避免消息校验和 journal 写入分离，N 方候选增加入口适配器：经外部认证后的 GROUP_VOTE/GROUP_ACK 先经闭合 Schema/跨字段校验，再在 SQLite 同一写事务中持久记录 messageAttempt 摘要与投票或 ACK。重复的相同 attempt 幂等；同一 GROUP_VOTE attempt 摘要不同会被记录并使未决 group ABORT。入口与 journal 联合测试后候选套件 **36/36** 通过，覆盖主体与 sender 不一致时零写入、冲突消息 attempt、以及 ACK 重放只计一个成员。适配器没有网络监听、签名验证、输出签名或 attempt 冲突远端回复；因此不构成跨端互操作接口或安全/时延资格。

上述 N 方候选状态之后的本地复验：候选套件现为 **37/37**（2026-09-26）。新增 journal 写入层独立重算 GROUP_VOTE/GROUP_ACK 的 message digest 并核对投票资源绑定；绕过 Schema 入口直接提交摘要被篡改的消息会在 journal 写入前失败关闭，负例确认没有留下 journal 记录。此前 36/36 是较早快照。该检查仅覆盖本地候选代码路径，不提供消息认证、签名/信任根、网络监听、对端冲突响应、跨端互操作、目标存储持久性、外部资源执行或时延资格；方案 B 仍待研究负责人确认，发布状态不变。

N 方候选在此之后新增 SQLite 子进程异常退出检查（2026-09-26）：子进程完成持久 COMMIT 与一个成员 ACK 后用 `os._exit` 立即终止；新进程重开同一临时数据库，复核相同不可变决定、资源占用和既有 ACK，再完成其余 ACK。本地套件扩至 **38/38**。此结果只覆盖事务成功返回后的进程级重放路径，不覆盖事务中断、OS/主机崩溃、断电、目标文件系统/介质故障、端点或外部资源控制器一致性；不构成持久性或真实网络资格。N 方范围 B 仍待负责人决定，所有正式发布/实验阻断维持不变。

D7 v2 独立候选在此之后新增 mechanically generated registry→plan→evaluation pipeline（2026-09-26）：生成器先验证 schedule→registry 绑定，再按 registry 声明的 `independentBlockIds` 展开完整身份行，绑定 exact registry bytes；evaluation builder 为每个 plan key 生成一行 `MISSING_EVIDENCE` 并绑定 exact plan bytes，最后调用既有完整身份链审计器。新增五项负/正测试后，该候选目录全套 **19/19** 通过，覆盖多 block 展开、`faultStratumId` 保留、缺证据不删分母、重复 JSON key / schedule 不匹配拒绝、可选预注册原始字节 pin。此生成器只实现候选流水线编排，不判定 block 的独立性、不造观测、不计算 p/c/M/N、不接入实际 builder/ledger/聚合器；负责人选择和正式运行资格仍未满足，D7 状态依旧候选且未批准。

V0.6 N 方隔离候选后续收敛其跨实现摘要合同（2026-09-26）：原自定义 ASCII JSON 序列化替换为明示 `JCS-RFC8785-INT-V1` 整数子集；封闭消息 Schema 要求固定 `canonicalization` 字段，消息摘要覆盖该字段，资源向量/决定/排序成员集也统一用相同 JCS 子集和用途域分离。浮点、超安全整数和 lone surrogate 拒绝；原始 plan 文件摘要仍是 exact-byte SHA-256，不与 JCS 混淆。新增 Python 与既有 Node JCS 实现的消息、资源及决定摘要对照，以及固定 profile 正/负测试，V0.6 候选全套现为 **43/43**；同时复跑 V0.5 Python 候选回归为 **110/110**。该改动仅在未批准的 V0.6 候选内；不构成通用 RFC 8785 浮点互操作资格、签名/来源认证或生产算法冻结，D1–D11、B 范围选择、信任根、真实 D/Rmax 和跨主机门禁仍未关闭。

V0.6 内存模型与 SQLite journal 的截止语义已进一步对齐（2026-09-26）：两者显式绑定 `createdMs < prepareCutoffMs < leaseDeadlineMs`，记录每票首次接收时间，严格按 `receivedMs < prepareCutoffMs` 判及时，移除内存模型的 `prepare_cutoff_reached` 布尔旁路，并拒绝早于任一已记录投票时间的 finalize。相同投票重放不改变首次接收时间；按时齐票可在 cutoff 后、lease 前提交。聚焦套件共执行 35 项：34 通过、1 项因缺少 `jsonschema` 跳过（内存模型 12 项、journal 13 项、member 6 项、JCS 互操作 4 项）。完整 discovery 48 项因当前 Python 环境缺少 `jsonschema` 而有 14 个依赖错误、1 项跳过；故本轮不宣称全套通过。此为候选模型边界修订，不涉及生产 Schema/枚举或真实时钟/网络资格；V0.6 选项 B 与全部发布阻断维持不变。

上述测试可运行性问题已在候选范围内关闭（2026-09-26）：新增 `outputs/6g-rdinp-v0.6-nparty-option-b-candidate/requirements-test.txt`（`jsonschema>=4.17,<5`）及 README 安装说明；Draft 2020-12 validator 在官方 4.17 文档中已列出。使用隔离 Python 3.12.14 venv 安装得到 `jsonschema 4.26.0` 后，完整候选套件 **48/48 通过**，跨运行时 JCS 测试也实际运行（非 skip）。旧环境下的 14 项依赖错误记录保留作审计，但不再是当前验证结论。依赖只供候选测试，不是生产协议依赖；未改生产 Schema/枚举，V0.6 方案 B、D1–D11、信任根、真实 D/Rmax 和跨主机资格门禁仍未关闭。

D7 v2 候选身份链的字段级负例加固（2026-09-26）：候选套件 **22/22 通过**。新增检查在 plan 与 evaluation 两个层级分别逐一替换完整身份键的六个字段，并重新计算依赖的 SHA-256 pin；审计仍因对应身份多重集不匹配而拒绝，避免负例仅因过期哈希而“通过”。另锁定空 `independentBlockIds` 在生成 plan 前被 Schema 拒绝，防止零键空洞链。仅加强候选结构回归测试；没有证明统计独立性、外部审批或真实流水线资格，D7 负责人决策与 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 状态保持不变。

D7 v2 候选身份链的 schedule→registry 投影也补上逐字段负例（2026-09-26）：候选全套 **23/23 通过**。对 `claimId`、`operationClassId`、`runtimeStratumId`、`faultStratumId`、`claimMetric` 分别篡改 registry，并确认 schedule→registry 审计在每种情况下拒绝；结合前一轮 repin 后的 plan/evaluation 六字段变异，现有合成测试逐层守住身份键，避免只测单一故障层字段。该结果仍只验证候选映射与摘要链，不判定统计定义或独立 block，不接入实际流水线，不改变负责人待决和 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 状态。

双向重试界的适用模型补充（2026-09-26）：focused suite **7/7 通过**。有限状态枚举新增任意合法起始 request/response loss-run 状态 `(0..Bq, 0..Br)`，测试 Bq/Br 为 0..3 的所有起始组合在 `(Bq+1)(Br+1)` 尝试内均无失败轨迹，并拒绝超出登记 burst bound 的非法起始值。这排除了测试依赖每个逻辑 operation 重置连续丢包计数的隐含假设；仍只是抽象尝试数模型，未覆盖时延、重排、资源效果、安全或端到端资格。

V0.5 终态发布成本 sidecar 候选增量（2026-09-26）：新增闭合 Schema、精确 phase-plan 字节 pin 和拒绝/提交两分支的严格余量算术检查；增加 CLI 正/负路径后为 8/8 新测试通过。计划输入中的 `V_R/V_C` 仍只是未证实声明，输出恒为 `OPEN / SYNTHETIC_ONLY / fullProtocolQualified=false`；这是把证明义务显式化，而非提供实际持久发布 WCET，也不更改原 V0.5 phase-plan Schema 或消息枚举。

V0.5 本地测试环境复现（2026-09-26）：在隔离 Python 3.12.14 venv 安装新增 `requirements-test.txt` 所列 `jsonschema 4.26.0`、`cryptography 50.0.1`、`PyYAML 6.0.3`，并用 Node.js v24.15.0 运行完整 discovery，先得 **116/116**，含 cross-runtime signed transcript、独立 compact CBOR、OpenAPI、resource ledger 与 terminal sidecar tests。随后加入 CLI 有效/零余量测试，sidecar 达到 8/8，V0.5 全套复跑 **118/118 通过**。先前缺失依赖的一次全套运行确实有 5 个导入错误和 5 个 skip；依赖就绪后的运行不删除失败记录。依赖清单只供候选测试，未改生产依赖或冻结协议。

V0.5 四阶段计划的跨运行时安全整数缺口已复现并在候选层修正（2026-09-26）：此前 Python 计划校验器会接受 `retryIntervalMs=2^53` 且算术完全自洽的合成计划；`2^53` 本身可表示，但派生的 `...+1` 超出安全整数域，而 JS `Number` 会舍入该结果；直接 JSON 数值 `2^53+1` 经 `JSON.parse` 也会舍入为 `2^53`。现阶段计划 Schema 与 Python 校验器都将数值限制在 JCS/IEEE-754 安全整数上限 `9007199254740991`；同时对 completion guard、阶段/累计预算、拒绝分支累计、租约释放和 `V_R/V_C` 终态发布相加等派生结果做越界失败关闭。Node 复核显示 `JSON.parse('9007199254740993') === 9007199254740992`；同一自洽超界计划现被 Schema 与 Python 校验器双双拒绝。Focused suites **26/26**、完整 V0.5 候选套件 **122/122** 通过，覆盖超界输入、中间结果溢出、sidecar/ timing-contract 发布预算与 Schema 拒绝。仅修改未冻结的 V0.5 候选文件，不修改生产 Schema/枚举；该上限是跨解析器算术一致性约束，不是任何现实计时参数的硬界资格，发布/远程实验状态仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

V0.6 固定成员 N 方隔离候选的 JCS epoch 边界也完成一次本地一致性修正（2026-09-26）：内存协调模型原先允许 admission epoch 增至 `MAX_SAFE+1`，使状态先被修改、随后决定 JCS 摘要序列化失败；现已在入口要求 `currentEpoch < epoch <= MAX_SAFE`，测试覆盖接受最后一个安全整数 epoch、拒绝再递增并确认 admission 未变化。candidate suite **49/49 通过**。此处只保证候选内存模型的边界与本地合同相符；V0.6 方案 B、生产资源 epoch、目标存储/外部控制器、负责人批准与真实 D/Rmax/跨主机资格仍未关闭。

V0.6 固定成员 N 方隔离候选随后补上冲突投票的接收时刻因果性（2026-09-26）：此前语义冲突投票及同一 `messageAttempt` 异内容会锁存 `VOTE_CONFLICT`，但没有保存冲突包 `receivedMs`，因此候选模型可被传入较早的 `nowMs` 并过早产出 ABORT。内存模型与 SQLite journal 现在保留准备态中冲突观测的最大接收时刻，并拒绝 `nowMs` 早于该时刻的 finalize；冲突事件携带时间戳，旧候选 SQLite 表通过追加可空列迁移。新增回归覆盖递增的冲突时间、同 attempt 异内容、旧候选库迁移与早终结拒绝。聚焦测试 **34/34**，完整 V0.6 候选套件 **51/51** 通过（Python 3.13.9、jsonschema 4.25.0、Node 可用，无 skip）。这只修订未批准的候选实现，不改生产 Schema/枚举，不选择 PROBE 线上拒绝语义，也不证明远端时钟/持久介质/目标控制器/无线资格；N 方范围 B 与其余 owner 决策仍 OPEN，发布状态仍 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

V0.6 N 方候选随后新增内存协调器与 SQLite 单权威 journal 的直接交叉一致性测试（2026-09-26）：逐一运行 8 种 ACCEPT/REJECT 向量与 6 种成员到达顺序，比较两模型的完整决定对象、决定摘要及本次提交导致的资源占用增量，共覆盖 48 条合成轨迹；该检验防止两个各自通过的参考模型在核心投票终态上悄然分叉。V0.6 完整候选套件现 **52/52 通过**。它仅是同语言、同 JCS 合同下的模型/journal 本地一致性，不等于独立实现互操作、认证签名、目标存储恢复或真实无线资格；V0.6 方案 B 未获批准，发布状态不变。

V0.6 N 方参考模型交叉一致性随后扩至失败终态（2026-09-26）：除原有 48 条投票向量/到达顺序轨迹外，新增内存模型与 SQLite journal 对投票冲突及其接收时刻因果性、admission epoch 变化、租约恰到期 ABORT 的决定体与摘要核对，并检查失败路径不产生资源占用。交叉测试 3 项通过，完整候选套件 **54/54 通过**。这仅证明两个同语言候选实现对这些局部抽象轨迹一致，不覆盖独立运行时实现、签名/来源认证、目标数据库故障、无线时限或任意分区；未更改生产 Schema/枚举，方案 B 与发布资格仍未批准。

V0.5 最新候选套件在第二套本地运行时/依赖组合下复验（2026-09-26）：使用 Anaconda Python 3.13.9、`jsonschema` 4.25.0、`cryptography` 46.0.3、`PyYAML` 6.0.3 和 Node.js v24.15.0，完整 discovery **122/122 通过，无 skip**。此复验覆盖候选四阶段计划的安全整数输入与派生算术负例，以及 Node/Python 承载/签名向量；较早固定 `requirements-test.txt` 的 118/118 是未加入相关安全整数测试的历史快照，README 已标清先后。不同依赖版本的通过增强软件兼容性证据，但不替代固定依赖环境、生产端点、硬时间界或真实网络资格，状态仍 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

D7 v2 candidate 增加独立 Node.js 身份链审计（2026-09-26）：Node 程序从 stdin 接收 Python 生成的 schedule、registry、plan、evaluation 原始字节，独立复算相邻 SHA-256 pins 与六字段完整 identity multiset，并拒绝链文件中的重复 JSON keys。跨运行时测试覆盖有效链/正确预注册原文、下游 pin 重算后的 `faultStratumId` 替换、重复键、缺失或错误预注册原文；候选全套现为 **27/27 通过，无 skip**。Node 侧只复核身份和字节投影，不替代 Python Draft 2020-12 Schema 验证、审批/签名 pin 或真实统计流水线；`MISSING_EVIDENCE` 仍不构成观测。D7 v2 仍为未批准隔离候选，未改变 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 或正式实验门禁。

V0.5 四阶段组合算术新增异构阶段回归（2026-09-26）：各阶段分别使用不同双向 burst bound、retry interval、clean exchange budget、phase deadline 与 transition budget，校验器复算拒绝响应界 167 ms、提交响应界 330 ms；发布成本加入后满足 187<200 与 370<400，恰达 deadline 的负例均被拒绝。timing-contract B 聚焦套件 **8/8**、V0.5 完整 Python 候选套件 **128/128 无 skip**、Node 签名/紧凑承载 **13/13** 通过。此项只验证每阶段异构候选数值的组合算术，未证明任何 `C_i/Δ_i/V_i` 实际上界、端点时钟、资源提交或跨主机资格；B 合同仍未获负责人选择，生产 Schema/枚举未改，发布状态不变。

V0.5 四阶段计划新增独立 Node.js arithmetic/shape checker（2026-09-26）：Node 从原始 UTF-8 输入拒绝 duplicate object keys、fraction/exponent number spelling，并使用 `BigInt` 独立复算阶段尝试/guard、拒绝与提交组合界、报文计数、lease-release 加法和 safe-integer 中间边界；Python harness 将同构 B=2 及异构四阶段字节分别送入 Node 与 Python，对照正例和截止、尝试数、溢出、重复键、非整数及越界整数负例。新跨运行时用例 **4/4**、V0.5 完整 Python 套件 **132/132 无 skip**、Node 签名/紧凑承载 **13/13** 通过。校验器所有输出均保持 `fullProtocolQualified=false`；这不是独立 schema implementation、生产端点/运行时、D/Rmax硬界或跨主机资格，未改生产 Schema/枚举，发布状态不变。

V0.5 本地资源账本新增持久回执摘要自洽审计（2026-09-26）：候选 SQLite 保存 `receipt_context`，`inspect_invariants()` 由其反向重建稳定 COMMIT 请求、核对 `commit_fingerprint`，并调用严格回放合同复算持久回执摘要；输出检查条数及布尔结果。正例、单点上下文篡改、坏摘要和缺列旧库拒绝均通过；账本 **25/25**、完整 V0.5 Python suite **134/134 无 skip**、Node 签名/紧凑承载 **13/13**。该审计对同一未认证数据库只证明内部自洽，不能抵御数据库所有字段被一致重写，也不证明真实资源效果、存储真实性或外部控制器状态；旧库无隐式迁移。没有改生产 Schema/消息枚举，`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`、D1–D11 与真实 D/Rmax/跨主机资格结论不变。

V0.5 资源账本进一步补足发送 attempt 身份门禁（2026-09-26）：原业务指纹刻意排除阶段、attempt 和签名，不能单独保证同一 attempt 重发的是同一签名逻辑消息。候选 SQLite 现于资源事务中记录每个请求 attempt 的 `SHA-256(JCS(完整已签名逻辑对象))`、消息 ID 和 nonce；同一 attempt 异内容、跨 attempt 复用消息 ID/发起者 nonce，以及超过绑定阶段计划上限的尝试均失败关闭。缺历史表的旧候选库拒绝隐式迁移。新增三项正/负测试后账本 **28/28**、完整 V0.5 Python suite **137/137 无 skip**。此门禁不核对原始线缆字节、不独立验签、不解决冲突的线上回复/终态；生产 Schema/枚举未改，真实 D/Rmax、跨主机资格与 D1–D11 决策仍开放，状态继续为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

V0.5 候选消息对/HTTP 入站校验器新增错误方向消息门禁（2026-09-26）：先前一条本身符合闭合 Schema 的响应若被放入请求位置，代码会在读取 `messageAttempt` 时抛 Python 缺字段异常。现先核对请求/响应消息族再读取方向专属字段，错误方向统一返回 `valid=false` 与说明；新增两项负例覆盖入站、消息对及组合 HTTP 审计。聚焦 **11/11**、完整 V0.5 Python suite **139/139 无 skip**（Anaconda Python 3.13.9）。系统默认 Python 3.14 因未装 `jsonschema` 的导入失败保留记录，未将其误报为通过。该修订只改善本地候选的失败关闭行为；没有真实 HTTP 端点、生产验签/资源效果、跨主机资格或生产 Schema/枚举变更。D1–D11、真实 D/Rmax 和发布阻断仍未关闭。

V0.5 线缆重发合同另新增发起端字节历史候选审计（2026-09-26）：给定同一阶段按发送顺序排列的完整请求原始字节序列，检查相同 attempt 原字节一致、首次出现序号连续、不同 attempt 消息 ID/nonce/签名值唯一、业务字段与计划绑定不变并遵守阶段上限；输出每个 attempt 的 raw-byte SHA-256。新增四项正负测试后，消息对聚焦 **15/15**、完整 V0.5 Python suite **143/143 无 skip**。这补上之前仅由资源账本验证 JCS 逻辑对象、不能检查 JSON 排版字节差异的本地可测试缺口，但函数不读取 PCAP，也无法证明所给序列来自真实端点、捕获完整或签名有效；资格标志维持 false。生产 Schema/枚举、D1–D11、真实 D/Rmax 与跨主机阻断均不变。

V0.5 四阶段终态消息对与发送字节历史的联合候选审计（2026-09-26）：新增函数要求终态使用的每个阶段请求，逐字节存在于对应完整请求序列；即使单独通过的消息对与历史分别结构有效，遗漏选中请求或只提供其不同 JSON 排版也被拒绝。成功/拒绝分支、遗漏、排版差异和阶段数量负例通过；终态消息对聚焦 **8/8**、V0.5 完整 Python suite **146/146 无 skip**。这个历史快照只检查调用方提供的合成视图之间的绑定，不证明 PCAP/端点来源、真实发包与到达、签名、时延或资源效果；当时终态 trace 尚未直接加入逐 attempt 序列，后续增量已补充。生产 Schema/枚举未改，D1–D11、D/Rmax、跨主机资格及 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 不变。

V0.5 候选联合账本现覆盖终态与未知效果恢复（2026-09-26）：新增 trace↔消息对↔逐阶段发起端原字节序列审计，对成功、拒绝、冲突 INTENT 恢复及初次/重放 COMMIT 无回执恢复均核对请求字节、跨阶段 ID/nonce 和发包数量。随后的预算审计纠正了只数不同 attempt 而漏记同一 attempt 额外发送的问题：每条提供的原始 egress 请求均占用请求数据报上限，示例 10 条重复发包不能通过 9 条阶段预算。新增六项正负测试后相关聚焦 **26/26**、V0.5 完整 Python suite **152/152 无 skip**。调用方序列的真实捕获来源、完整性、去重、签名、时延、响应交付和资源效果仍未证实；`requestAttemptsSent` 的实际发包计数约定待与正式端点/捕获点核对，不能把合成联结说成网络资格。生产 Schema/枚举、D1–D11、真实 D/Rmax、跨主机门禁及 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 状态不变。

V0.5 重试前提新增明确反例与本地 API 检查（2026-09-26）：若有效到达的重试请求被服务端静默去重、不产生响应，双向连续丢包界仍可成立但 `(Bq+1)(Br+1)` 的成功保证失效；有限状态检查器的可选抑制分支给出失败轨迹，根目录测试 **8/8**。资源账本候选对四阶段各 9 个有效请求逐次返回同一持久决定/回执体，预约和提交各仅一次；账本聚焦 **29/29**、完整 V0.5 Python suite **153/153 无 skip**。这只说明本地账本 API 不抑制这些响应体，不证明实际网关每次签名并发送响应、真实响应到达或 `C_i` 最坏界。生产 Schema/枚举、D1–D11、真实 D/Rmax 与跨主机阻断继续不变。

V0.5 新增调用方提供的单阶段到达—响应映射审计（2026-09-26）：同一请求字节重复到达按独立事件计数，每次都必须恰好关联一条结构与摘要有效的响应；缺失、额外、错阶段回复和超出阶段预算的到达事件拒绝。新增三项测试后消息对聚焦 **19/19**、完整 V0.5 Python discovery **156/156**。此映射并非真实入站/出站捕获；来源、完整性、逐次 egress、签名和 `C_i` 硬界均仍未获证，资格标志恒为 false。发布仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`，无生产 Schema/枚举更动。

V0.5 资源事务原子回滚负例（2026-09-26）：首次预约写入后再触发全局 `messageId` 冲突、首次提交写入后再触发同发起者 nonce 冲突，均确认 SQLite 事务完整回滚且后续合法请求可以完成。账本专项 **31/31**、V0.5 完整 Python discovery **158/158**。这不证明外部资源控制器与数据库的分布式原子性或真实崩溃时的效果一致性；跨端资源效果线性化仍需实现和证据，发布状态不变。

D7 v2 独立候选补上源层身份注入性门禁（2026-09-26）：先用两个不同 `stratumId` 却相同 runtime/fault ID 对、完整下游 claim 与重算 SHA pin 的合成样例复现 Python 审计错误接受；现 Python/Node 双审计器均拒绝这种下游无法区分的别名。候选目录 **29/29** 测试通过，Node v24.15.0 实际执行。此约束只属于以 runtime/fault 对为源层身份的待选方案；若负责人需要同对不同层，须显式将源 `stratumId` 保留到下游并重定身份合同。D7 政策、统计独立性、p/c/M/N、审批和真实运行资格仍未解决。
