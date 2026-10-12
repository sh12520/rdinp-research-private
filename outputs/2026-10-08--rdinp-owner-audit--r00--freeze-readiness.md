---
type: results-report
date: 2026-10-08
experiment_line: rdinp-owner-audit
round: 0
purpose: freeze-readiness
status: audit-only-implementation-paused
source_artifacts:
  - rdinp-final-goal-v1-20260924.md
  - 6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md
  - 2026-10-08--rdinp-owner-audit--r00--source-snapshot.json
linked_experiments: []
linked_results: []
---

# RDINP Owner Status Report / 冻结与论文可用性 / 2026-10-08

## 0. 审计结论与范围

**现状：候选规范 + 较完整本地参考/审计实现；未形成获批、可互操作、具有指定运行域资格的发布协议。A/B/C 均未完成。** 不用测试数量换算完成百分比。

本轮只读审计并新增本报告及来源清单；没有改协议/Schema/实现、运行新测试、启动实验、删除证据或终止已有进程。目标管理状态已改为 `paused`，研究资格仍为 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`；两种状态不是一回事。r00 仅为本次审计占位编号，不代表新实验轮次。未进行 Obsidian 写回。

- 工作目录：`C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g`。
- **Git HEAD：不可取得。** 在该目录执行 `git rev-parse --show-toplevel`、`git rev-parse HEAD`、`git status --short` 均返回 `fatal: not a git repository (or any of the parent directories): .git`。不能声称 clean/dirty、当前 commit 或代码已受 Git 冻结；工作区其它第三方目录不替代此协议来源。
- 最新 PROTOCOL-CONFORMANCE-INDEX 为 **v30**；v29 是上一代事件索引 loss 导航。索引是导航/范围记录，不是批准 manifest。
- [Owner intake](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍是 `OPEN_FOR_REVIEW`；approved、protocolDecisionFrozen、formalHostRunAllowed 全 false，D1–D11 未填。既往“确认继续”已被[候选推荐记录](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-thesis-decision-recommendation-v1-20260926.md)限定为本地起草，不是冻结决议。
- 暂停前 Node 时间线运行已保存 exit=0 结果；原 session 74256 现不可用，局部进程查询未发现对应 runner/Node 进程。本审计未停止它，也未重跑。
- [39 个主要产物 SHA 快照](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/2026-10-08--rdinp-owner-audit--r00--source-snapshot.json)固定本报告依据；另只读复算该 Node 结果的 **283 个来源 pins，0 不匹配**。这证明当前字节匹配，不证明批准身份、运行来源或完整证明正确。

## 1. 对 final goal 的逐项状态

分类口径：DONE 仅表示该行限定组件/性质已有实现与相符验证；IMPLEMENTED_NOT_QUALIFIED 表示候选已有但未满足目标级验收；IN_PROGRESS 为暂停前未收束的工作包；BLOCKED 有明确决策/外部前置依赖；NOT_STARTED 指所选最终版本的该交付未启动，不能据此否认旧版历史工作。

| final goal 交付/门槛 | 当前状态 | 已完成与剩余差距 | 证据 |
|---|---|---|---|
| 修正 V0.4 双向重试过宽主张 | DONE（勘误与局部条件界） | Day60 限单方向初始丢包；单往返改为乘积界，未追认历史实验 | E04、E05 |
| 版本化协议规范、适用条件/限制 | IMPLEMENTED_NOT_QUALIFIED | V0.5 总规范/状态机齐备；过期重放、时间前像、latch 等仍 OPEN，未统一发布 | E02、E05、E14 |
| 消息类型、闭合 Schema、操作/API、错误码 | IMPLEMENTED_NOT_QUALIFIED | 候选四类逻辑消息/四阶段、OpenAPI 和关联审计存在；不是运行中服务；错误和恢复合同未闭合 | E02、E06、E14 |
| 身份/幂等/签名合同 | IMPLEMENTED_NOT_QUALIFIED | 原始 bytes/JCS 摘要区分、临时 ES256 跨实现、SQLite attempt 持久身份已有；生产信任根/撤销/来源未资格 | E02、E03、E06 |
| 参考实现及本地一致性/负例测试 | DONE（限定本地组件）；目标级 IMPLEMENTED_NOT_QUALIFIED | 旧 V0.5 513 项回归完成，独立 Node 是审计实现而非第二套完整网络端点；新组合不自动纳入旧回归 | E06–E10 |
| 资源可行性/至多一次/动态准入 epoch | IMPLEMENTED_NOT_QUALIFIED | SQLite 单权威并发、回滚、重开和容量不变量已测；实际 CPU/带宽控制器与严格提交尾段未闭合 | E03、E11 |
| 有限消息/轮次/截止时间的确定性机制 | IMPLEMENTED_NOT_QUALIFIED | 局部数学界和预算/边界检查已有；完整语义选择、时钟来源、发布/事务/清理界未闭合 | E05、E09、E11 |
| event 索引 loss→所选响应→trace 时间的跨实现连接 | IN_PROGRESS（已暂停） | Python 已复核；Node unit 已保存成功，独立保存结果复核/报告/索引归档未收束；尚无同链资源效果 | E08–E10 |
| D7 registry→plan→raw→block→evaluation 七字段链 | DONE（B0 本地候选）；V0.5 桥接 BLOCKED | B0 原始输入重算与分母保留已验证；B0 12 类/24 类型不能改名当作 V0.5 四阶段执行 | E12、E13 |
| 形式化或穷举边界分析 | IMPLEMENTED_NOT_QUALIFIED | 单往返一般计数证明、四阶段归纳草稿及有限交错已有；不是已关闭全部前提的全协议证明 | E04、E05、E03 |
| 两个或多个智能体、同一意图共同终态 | BLOCKED | 双边并发与 N-party V0.6 隔离模型均有；哪种验收范围尚未决定，N-party 无完整独立网络实现 | E15 |
| 预注册的真实网络试验与可复核证据 | BLOCKED；最终所选 V0.5 正式运行 NOT_STARTED | 有历史 Day60/V2 等归档；没有能迁移支持当前一般双向/四阶段目标的资格 | E01、E04、E13 |
| final goal 门槛 1：D1–D11→单一版本规范/registry/计划/双端 | BLOCKED | 候选链分散，Owner 决议和统一发布基线缺失 | E01、E07、E13、E14 |
| 门槛 2：条件定理/资源一致性/真实运行域结论分列 | IMPLEMENTED_NOT_QUALIFIED | 分层描述已有；完整证明与真实资格未取得 | E02、E05、E11 |
| 门槛 3：本地故障/跨运行时→获授权正式跨主机 | BLOCKED | 本地部分已完成；目标版本双端及外部门禁仍缺 | E06–E13 |
| 门槛 4：证据评审发布/修订/阻断 | BLOCKED | 没有最终发布 manifest/批准身份；当前适当结果仍是保持阻断 | E01、E07 |

## 2. 协议核心闭环

| 核心项 | 状态与可主张范围 | 未闭合点 / 证据 |
|---|---|---|
| system assumptions | IMPLEMENTED_NOT_QUALIFIED：双向每阶段 loss、恰一响应、处理/事务/时钟/信任/单权威前提明确 | 条件来源与最终批准范围未定；E02、E05、E07 |
| message/schema | IMPLEMENTED_NOT_QUALIFIED：闭合字段、角色、关联与摘要审计；临时签名跨实现 | 生产同版及承载互操作未成立；E02、E06 |
| state machine | IMPLEMENTED_NOT_QUALIFIED：两阶段拒绝、四阶段提交、未知效果区分已有 | 过期 replay、latch、在线恢复仍待决；E02、E14 |
| proposal / reserve / prepared / commit / final decision | IMPLEMENTED_NOT_QUALIFIED | 双边 INTENT≈proposal，OFFER 持久 RESERVED，决定重放后 OFFER_CONFIRMED，COMMIT/回执重放后终态。**没有据此实现同一意图多方 PREPARED 屏障**；V0.6 PREPARE/VOTE/journal/DECISION 是独立候选，B0 PREPARED→ACTIVATE 又是证书生命周期，不可混用；E02、E03、E15 |
| session/proposal identity | 本地 DONE；整体 IMPLEMENTED_NOT_QUALIFIED | negotiationId/intentId、逻辑 operation/request、phase、attempt、messageId/nonce 与 plan/Profile 绑定已测；生产端点和 D7 新域未贯通；E02、E08、E12、E13 |
| idempotency | IMPLEMENTED_NOT_QUALIFIED | SQLite 同键稳定语义/冲突回滚已测；“永远重放原决定”与过期返回错误矛盾未决；E03、E14 |
| commit uniqueness | 本地 DONE；整体 IMPLEMENTED_NOT_QUALIFIED | 持久回执重放/nonce 冲突事务回滚/重开测试支持本地至多一次；不证明外部控制器原子效果或客户端唯一 winner；E03、E06、E14 |
| no oversubscription | 本地 DONE；整体 IMPLEMENTED_NOT_QUALIFIED | 单 SQLite 权威物理保护池的有限并发/30 个合法交错；非真实 CPU/带宽控制、跨权威或物理容量损坏；E03 |
| deadline termination | IMPLEMENTED_NOT_QUALIFIED | 不滑动 deadline、严格边界与局部 trace 检查已有；接收≠验证≠latch≠终态发布，真实调度/发布界缺；E05、E09、E14 |
| reject / abort / expire convergence | BLOCKED（跨端/真实按期）；本地部分已有 | 已确认双边 REJECT 可终结；超时不是共同拒绝。双边 EXPIRED 为本地资源态，清理惰性；N-party ABORT 为独立模型，不能声称分区下全体收敛；E02、E03、E15 |
| retry / loss / timeout | IMPLEMENTED_NOT_QUALIFIED | 乘积 attempt 界及具体 event-index loss 检查有；实际逐入站恰一响应、发送计时/故障来源/未来界缺；E04、E05、E08 |
| clock/time-bound handling | BLOCKED（运行域资格） | 合成共享 monotonic、server-local lease、安全整数/算术桥有；标签不证明共享 clock，D/Rmax/C/Δ/V、T_commit/J/X 未资格；E05、E09、E11 |
| event-level trace | IN_PROGRESS（已暂停） | 所选 response receive 与 trace.completed 精确绑定已有；尚无 ingress→verify→latch→durable publication 全来源链，以及同链 SQLite 效果；E09、E10、E14 |
| conformance checking | 本地限定组件 DONE；目标级 IMPLEMENTED_NOT_QUALIFIED | Python/Node 完整/子集输出对照与拒绝负例有；不等于两个真实端点符合冻结协议或全输入等价证明；E06–E10 |
| fault/recovery validation | IMPLEMENTED_NOT_QUALIFIED | 双向有限 loss、重排、未知提交、SQLite 进程退出/重开、epoch/到期负例有；无目标主机断电/存储/无线/正式恢复资格；E03、E06、E11 |

## 3. 暂停时这一轮到底解决什么

| 工作包 | 对应协议 claim / 原 gap | 当前事实 | 能关闭 / 不能关闭 |
|---|---|---|---|
| indexed-loss-node | “丢包界、所选响应和实际消息预算必须作用于同一具体发送事件，而非相同 bytes 的多重集替身” | E08：7 unit，51 对照（16 完整成功、35 拒绝），86 Node calls；266 pins。Node 不执行 Python | 关闭有限向量中 request/arrival/response 索引、重排、loss 位、实际数据报计数的跨实现 gap；不证明真实丢包/捕获完整性 |
| INDEX-v29 | 将上述 claim、测试范围与 false gates 固定为可追溯导航 | E08 + v29；它不是新算法、冻结审批或统计资格 | 关闭“这轮验证了什么”的索引缺口；不关闭时间/资源/真实资格 |
| event-time trace + INDEX-v30 | “宣称阶段完成的时刻必须属于那一条已关联且送达的具体响应” | E09：7 unit，51 记录（11 接受、40 拒绝），275 pins；旧 trace 有效但所选 receive 差 1 ms 的输入被新组合拒绝 | 关闭提供记录中的消息身份/loss/时间自洽 gap；C 超界、非 R 节奏及未选中 500 ms 晚到仍作为有效但假设不成立观测保留 |
| 独立 Node event-time 对照 | 上述时间连接不能仅依赖 Python 自证 | E10 已保存：7 unit / 28.600530 s / exit 0；66 对照（19 完整成功、47 拒绝），106 Node calls（96 exit 0、10 CLI exit 2），283 pins 当前一致 | 单元层已完成有限跨实现连接；保存结果独立复核和版本化报告/索引尚未结束，**本轮不补做** |

因此，这轮收束后最多关闭 **event-index loss 与事件时间连接的有限跨实现证据 gap**。仍不关闭：真实共享时钟、第一份 eligible 响应/原子 latch、验签与 event-time 的统一连接、资源效果/提交尾段、pending/recovery 时间链、在线端点、全协商定理或正式跨主机资格。

旧 513 项回归于其启动快照完成；不能写成“513 + 新测试 = 最新统一套件通过”。所有上述计数都是 unit/vector/process 计数，不是独立试验样本或成功率。

另需 Owner 特别注意时间策略相容性：当前合成例子为 retry interval R=50 ms、完整交换界 C=70 ms；若把该 interval 同时用作 attempt 退役 cutoff，不能直接沿用“所有 C 内合法响应均可推进”的原活性前提。D11 的 B/R2+L2 与 V0.5 预算必须一起审阅、重证或调整适用条件；这是一项依据现有参数的兼容性风险，不是本轮新实验结论。

## 4. 剩余关键路径：仅 MUST-HAVE

工作包是**待 Owner 放行的计划，不是本轮执行授权**。主路径：
`P0 K0 → P1 K1 → K2 → K3/K4 → K5 → K6 → K7`。
K3/K4 可以共享证据、交叉审阅，不要求为了工具数量另起增强。P2 不在 MUST-HAVE 内、不自动执行。

| ID / 优先级 | 为什么必须做；不做哪条 claim 不能成立 | 明确交付 | 估计工作量* | 服务器/实验 | 主要失败风险 |
|---|---|---|---|---|---|
| K0 / P0 blocker | 没有确定范围/语义/主张层级，就没有可冻结协议；不能解释 D7 分母或超时终态 | Owner 决策包：范围、D1–D11 适用项、E14/E13 新待决；不适用项明确记录。指定发布基线与批准来源 | 1–3 人日；Owner 排期另计 | 不需 | 选择互斥或课题仍要求多方/真实硬保证，时间估计失效 |
| K1 / P1 | 现有规范—实现已知矛盾；“同版互操作/同幂等语义/正确截止”不成立 | 单一规范/Schema/API/状态机/错误/摘要前像与 claim 表；逐 OPEN 项接受、修订或明确排除，所有排除经 Owner 批准 | 3–5 人日 | 不需 | latch/RTO 与乘积活性证明不兼容；旧消息兼容破坏 |
| K2 / P1 | 审计器不是运行中协议；每入站及时恰一回复、唯一 latch、容量与资源效果无法作端点 claim | 选定承载的可运行客户端/服务端参考实现；验签/授权→事务→回复；重试计数、严格截止、提交线性化、清理与重启合同一致。不额外要求第三套完整存储引擎 | 6–10 人日 | 本地实现可先完成；目标主机验证在 K5/K6 | 网络层静默去重、双 latch、外部效果不原子；T_commit/J/X 不可辩护 |
| K3 / P1 | 分别 valid 的消息、时间和账本不证明同一次协商 | 收束现有 Node 结果；同一原始签名消息/event/clock/latch/SQLite 效果的不可变证据链与独立重算；覆盖 known/timeout/unknown 及所选过期策略；D7 只接所选操作域 | 3–5 人日 | 本地可做；真实来源须 K6 | 身份丢失、JCS/wire 混用、未配数据被静默删出分母、投影冒称全资源等价 |
| K4 / P1 | 局部单往返界不能推出全协商资源可行/一致/总截止 | 冻结语义上的一般条件证明 + 所选有限模型边界；处理响应恰一、重排/退役、发布余量、lease 尾段、清理/故障边界。证明假设与检查逐项映射 | 3–5 人日 | 不需 | 发现合法界内失败轨迹或假设与实现不可兼容，必须修订而非删负例 |
| K5 / P1 | 没有版本/信任/目标时间与 capture 资格，不能解释真实样本 | 不可变发布 source manifest（Git/tag 或经批准等价来源）；目标运行域、密钥/批准身份、时钟/boot 来源、MTU/capture、资源权威边界；登记预注册/所需硬界或统计假设 | 3–5 人日；协调等待另计 | 是，需单独授权目标主机只读/有限门禁 | 平台/存储/抓包不符；一般 OS 上找不到硬界，不能靠更多样本“证明” |
| K6 / P1 | final goal 明确要求真实预注册网络验证；本地合成不能给指定域资格 | 获授权后执行所选版本跨主机正/负与故障验证：双向界内/B+1、重排/超时、重复、epoch/资源竞争、进程重启、提交丢回执；保留失败/PCAP/配置和全部计划槽。统计路线另执行批准样本计划 | 技术执行/诊断 5–10 人日；统计采样及环境排期可能另需数周 | 是；当前未授权，不能启动 | 独立单位不成立、PCAP 不完整、边界/lease 违例；失败须诊断，不以盲重跑清除 |
| K7 / P1 | 通过记录仍不等于论文可复核与可发布规范 | claim→假设→定理→实现→原始证据→结论矩阵，负结果/统计附录（若适用）、复算说明、冻结评审与论文方法/限制；确认不可支持的 claim 不出现在摘要 | 5–10 人日 | 不需新服务器；依赖 K6 | 证据与论文表述不一致、真实资格被夸大、冻结审批缺失 |

*为一名熟悉现有代码的研究者的有效人日估算，不是测量结果或承诺；范围改变/失败诊断/Owner 等待不含在各包工作量内。K5 的硬界来源可能永远不可取得；对此不存在可承诺的工期。

**P2 可选增强（本轮仅登记）：**动态发现、多资源权威原子提交、额外承载/第三实现、自动在线恢复、更多性能/消融矩阵。N-party 若 Owner 决定“同一意图 N≥3 方”是验收要求，则它变成 K1–K6 的 MUST-HAVE，不得藏在 P2，也不得沿用下述双边时间估计。

## 5. 三种完成及保守时间

以下从 **Owner 完成 K0 并明确批准恢复工作之日** 起计；现在处于暂停，无自动推进或可承诺完工日。时间是假设单人稳定投入、单权威双边核心、一个承载、不要求一般 6G 硬界、截止后未知效果允许保持未知、不新增范围后的工程估计。

| 完成定义 | 还缺什么 | 保守剩余时间（累计，不相加） |
|---|---|---|
| A. Protocol implementation complete | K0–K4：同版无已知语义矛盾的规范/Schema/API、可运行双端与故障行为、本地证据闭环、相符条件证明；真实运行域可以仍未 qualified，但实现不再靠未实现前提 | **4–8 周**。纯文档候选冻结可能先完成，但不得代称 A |
| B. Research-qualified protocol complete | A + K5/K6 + 初步证据评审：所选指定域有可复核运行/故障/时钟/资源/信任证据。统计资格只能支持登记的概率/置信度结论，不能证明硬界；若主张硬保证，还需可辩护硬界来源 | **累计 10–20 周，条件式估计**；前提是授权、主机和独立样本设计可用。没有界/独立性/环境来源时 **无法给有限上限** |
| C. Paper-ready evidence complete | B + K7：可审阅 claim 表、原始数据/复算/版本、负结果、方法/统计/限制与论文叙述一致；不保证期刊录用 | **累计 12–24 周**；相当于 B 后约 2–4 周整理与评审，证据失败则顺延 |

若 Owner **明确改为“条件式协议规范论文 + 实验仅描述、暂不要求 B 的真实/统计资格”**，另一条 paper-ready 路线可能在 A 后 2–4 周，即累计 **6–12 周**；它不满足当前 final goal 的全部资格门槛，不能自动把 B 标为 DONE。

若坚持同一意图多方：现有 V0.6 有本地模型，不是完整端点；A 预计至少再加 **4–8 周**，B/C 需重新估算。若坚持“真实普通无线/OS 域无条件确定性”，当前证据没有给出可实现路线，不能报倒计时。

## 6. 现在需要 Owner 决策

以下均是建议，不在本报告中选定；基础选项详见 E07。A/B/C 是表格方案编号，D2 等正式 intake 名称仍按源文件记录，不能直接把本表编号写回正式记录。

| Decision | Option A/B/C 与各自影响 | 推荐 |
|---|---|---|
| 协议验收范围 / 多方 | A：独立双边 + 单权威并发，最快但须批准 final goal“多个智能体”的窄解释；B：同一意图固定 N≥3，共同决定，需完整多方端点/证书/证明；C：双边为本版、多方明确后续交付，当前总目标不全完成 | 严禁 scope creep 的论文第一版选 A；长期多方另版本。此前文档推荐 B 是长期范围，不代表已批准 |
| D1 主张路线 | A：仅条件定理；B：指定域统计资格；C：两条独立结论，统计不能替代条件前提 | C，主论文以条件定理为核心；是否实际做统计资格另明确 |
| D2 retry profile | A：统一 RTO，简单但可能不适配所有操作；B：按操作/阶段族 profile，证据与预算更清楚；C：仅保留选定 V0.5 主协议族，B0 测量操作不自动成为线上协议 | B，限定哪些族进入发布；不冻结 50/80/250 ms 合成值 |
| D3 界来源 | A：取得指定域硬界才能宣称实际确定性；B：统计观测且不称硬界；C：真实 deadline guarantee 暂不作，只保留条件模型 | 当前 C；若 B 为验收要求，再选择真实可执行的资格路线 |
| D4 PROBE attempt 内容冲突 | A：专用 REJECT 即时通知，增加 wire enum；B：本地锁存 invalid，在 FINISH ACK 报告，须统一终态/迟到规则；C：仅诊断，对端信息不足 | B；只在 B0 PROBE 所选用途适用，不将其映射到 INTENT |
| D5 证书生命周期 | A：PREPARED→ACTIVATE，寿命从 activation 起；B：未来生效锚点，增加时钟/调度依赖；C：独立版本化消费契约或排除正式消费资格，减少本版范围 | 若本版使用 B0 证书则 A；若不使用，显式不适用；10s/8s 不自动 qualified |
| D6 界外终态 | A：本地未确认 + TTL，诚实保留未知；B：只宣称终止可确认域内一致；C：增加协调/轮次，扩大实现与证明 | A，并把假设内一致与界外未知分开；TTL 按期仍须有界清理来源 |
| D7 统计设计/身份 | A：分别登记完整 runtime/fault/source strata 与独立 block，样本负担可能增加；B：仅在独立性/依赖模型可辩护时按另定设计评估；C：本版不做统计资格，仅保留审计身份链 | 资源有限时 C；若必须统计，A 且预先批准 p/c/M/N，不从已有重复次数倒推 |
| D8 retry 覆盖 | A：若 claim 覆盖 A=9，每 block 覆盖 8 个 timeout→dispatch；B：较少转移并收窄 claim；C：D 依外部硬界，另作符合性检查 | 只有声称最坏路径时 A；不可用无重试 block 当 D=0 |
| D9 payload/MTU | A：应用 cap，不能单独保证无分片；B：cap + 指定路径 MTU/无分片/capture，目标域清晰；C：PMTU/no-fragment 机制，增加平台处理 | B，数值和路径证据需正式确认 |
| D10 批准/来源 | A：组织签名密钥；B：受控发布/CI provenance；C：双人不可变批准账本；可组合，裸 SHA 不是身份 | 有条件 B+C；否则 C 明确保证边界，不伪称密码学执行认证 |
| D11 / R2+L2 | A：RTO 后旧 attempt 仍可胜出，协议与 timing 结论分开；B：到 RTO 退役 + verify 后唯一 latch 严格早于 cutoff/deadline，行为保守；C：接收后 reserve 准入，须有额外执行硬界（与 A/B 正交） | 评审 B + R2+L2 + S1 同源串行化读/锁存；semantic 和 latch 分别记录；先验证与活性证明相容，不自动批准 |
| timingContractDigest | A：移除，改签名对象/兼容；B：明确独立域分离前像并复算，闭合时间参数身份；C：降级应用标签，不能用于资格 | B，绑定参数不等于证明参数真实 |
| 过期 INTENT 重放 | A：永远原 OFFER，需可信失效判定；B：签名失效变体，改 Schema/状态机；C：重放只在有效协商窗口，过期错误仅恢复线索，最小修订 | C，修订绝对 MUST 与错误合同，不称权威拒绝 |
| 截止后未知 COMMIT | A：保持 RECOVERY_REQUIRED，截止后只离线审计；B：原 COMMIT 上新增独立有界恢复 profile；C：新 RECOVERY_QUERY/RESULT 操作 | 本版 A；在线恢复若课题必需则选 B/C 并重估，不偷偷补功能 |
| B0↔V0.5 / D7 登记域 | A：独立版本化 V0.5 四阶段 registry/plan/raw/evaluation，保留 B0；B：两条链并行暂不桥接，无统一资格；C：别名/改旧域，混淆 initial/replay 与分母且破坏来源 | A；新的 M、分层/独立单位仍需 D7 单独决定 |
| 资源效果与 lease 线性化 | A：仅 SQLite 逻辑保护池；明确权威线性化点，严格持久完成 claim 以 T_commit 为条件；B：真实 CPU/带宽控制器，须外部原子/补偿及故障证据；C：放宽到期性质，缩小科学 claim | 第一版 A，严格尾段/清理条件不能假称已具硬界；B 若论文声称真实资源则 MUST-HAVE，C 必须改命题 |
| 冻结与论文的验收终点 | A：只要 A/条件规范论文，真实实验描述而非 qualified，需明确改目标；B：要求本报告 B/C 的指定域研究资格，需服务器/预注册；C：坚持一般 6G 硬保证，当前无可估工期 | 可实现论文建议条件定理 + 有限目标域实证；Owner 明确选 A 或 B，不将 A 冒称原目标全部完成 |

## 7. 证据、统计与负结果的审计边界

- 稳定发现：双向一般重试需要乘积界；资源幂等不允许静默抑制每个有效入站响应；具体相同 bytes 的不同发送事件不可互代。
- 新增负结果：E11 的 8 条 SQLite 路径观察仅 5 种不同 timing witness，4 个反例表明最终复查通过后，状态写入/持久提交仍可恰在或晚于 lease expiry。不是 1 ns SQLite 实测，也不是 4 个独立科学样本。需要明确 `t_recheck + T_commit < expiry` 或经 Owner 批准的另一权威线性化合同。
- E09 的接收时间连接只约束提供记录；E14 的 ingress/verify/latch 三事件不能混成 completed。二者不能拼接为已经证明真实及时性。
- E12 无损七字段链在 B0 本地成立，但 E13 证明 B0 与 V0.5 操作域不匹配；直接改名不是桥接。
- 统计验证：本轮不计算通过率/置信区间。D7 未选 p/c/M/独立单位，缺所选最终协议的真实分析 bundle，故**无可支持的统计资格结论**。原登记的 546/615 blocks-per-claim 等仅是候选计划算术，不能作为当前样本数；独立性不是哈希唯一性。
- 图逐项解释：不适用，本轮无新图、性能比较或消融分析；不以占位图/附录制造 paper-ready 证据。
- 历史 Day60 72/72 支持限定旧场景，不给 V0.5 全双向保证；旧跨主机/PCAP 资料保留且不迁移为本版 qualification。
- 这次审计改变的判断不是“还差几项测试”，而是：**剩余主要是统一语义、实际端点/资源/时限前提与 Owner 验收范围，不是继续叠加审计器数量。**

## 8. Artifact / Reproducibility Index

以下 E 编号供上表定位；所有路径均为当前工作区真实文件。原文件未改；E10 尚无独立 validator/归档报告，不把本审计的读取/哈希核对冒称其完成。

| ID | 入口 / 测试 / 报告 |
|---|---|
| E01 | [final goal](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-final-goal-v1-20260924.md)；[Owner intake](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json) |
| E02 | [总规范](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md)；[state machine](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-STATE-MACHINE.md)；[wire interface](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-WIRE-INTERFACE.md)；[message Schema](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/negotiation-message.schema.json)；[OpenAPI](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/negotiation.openapi.yaml)；[error matrix](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-OPERATION-ERROR-MATRIX.md) |
| E03 | [resource contract](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/RESOURCE-LEDGER-CONTRACT.md)；[SQLite reference](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/resource_ledger.py)；[resource tests](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/tests/test_resource_ledger.py) |
| E04 | [V0.4 erratum](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)；[finite bound checker](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/check_rdinp_bidirectional_retry_bound.py)；[tests](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/test_rdinp_bidirectional_retry_bound.py) |
| E05 | [full obligations](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-full-negotiation-proof-obligations-v1-20260924.md)；[conditional proof](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-four-stage-conditional-proof-v1-20260925.md)；[phase-plan checker](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_phase_plan.py) |
| E06 | [signed/trace/resource joint entry](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/UNIFIED-SIGNED-TRACE-RESOURCE-ENTRYPOINT-v2-20261007.md)；[513 historical full-suite report](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/cross-runtime-signed-trace-resource-test-report-v4-20261007.json)；[joint-entry tests](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/tests/test_cross_runtime_signed_trace_resource_v2.py) |
| E07 | [D1–D11 register](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-freeze-decision-register-v1-20260924.md)；[candidate recommendations](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-thesis-decision-recommendation-v1-20260926.md) |
| E08 | [indexed-loss-node contract](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-indexed-loss-node-candidate-v1/README.md)；[saved run](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-indexed-loss-node-candidate-v1/local-run-v1-20261008.json)；[saved validation](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-indexed-loss-node-candidate-v1/validation-v1-20261008.json)；[INDEX-v29](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v29-20261008.md) |
| E09 | [event-time contract](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-event-time-candidate-v1/README.md)；[saved run](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-event-time-candidate-v1/local-run-v1-20261008.json)；[saved validation](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-event-time-candidate-v1/validation-v1-20261008.json)；[latest INDEX-v30](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md) |
| E10 | [Node timeline implementation](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-time-node-candidate-v1/trace_time_node_v1.js)；[7-unit runner](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-time-node-candidate-v1/run_local_trace_time_node_v1.py)；[existing 106-call result](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-trace-time-node-candidate-v1/local-run-v1-20261008.json) |
| E11 | [lease-tail finding](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-commit-lease-tail-audit-candidate-v1/README.md)；[SQLite observations v2](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-commit-lease-tail-audit-candidate-v1/local-run-v2-20261008.json)；[7-unit report](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-commit-lease-tail-audit-candidate-v1/test-report-v1-20261008.json) |
| E12 | [D7 raw→evaluation](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-d7-identity-evaluation-candidate-v1/README.md)；[21-unit report](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-d7-identity-evaluation-candidate-v1/test-report-v1-20261007.json)；[local regression report](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-d7-local-regression-candidate-v1/test-report-v1-20261008.json) |
| E13 | [new operation-domain decision](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md) |
| E14 | [R2+L2 decision](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.5-reliability-candidate/LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)；[expired INTENT](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)；[timing digest](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-timing-contract-digest-open-v1-20260925.md)；[post-lease recovery](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-post-lease-commit-recovery-owner-decision-card-v1-20260928.md) |
| E15 | [multiparty scope gap](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-v05-multiparty-scope-gap-v1-20260925.md)；[separate N-party candidate](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/6g-rdinp-v0.6-nparty-option-b-candidate/README.md) |

审计方法：读取上述规范/报告及新运行记录；核对当前 Git 可用性、索引最大版本、Owner false gates；对现有 Node 运行的来源 SHA 做当前字节复算。未执行任何 unittest、runner、保存结果 validator、网络/服务器命令或统计分析。

## 9. Executive Summary（9 行）

1. 已有完整度较高的双边候选规范、SQLite 参考与本地审计证据；不是冻结发布，A/B/C 均未完成。
2. 最新索引 v30；v29 完成 event-index loss 的有限跨实现连接，不代表协议资格。
3. Git HEAD 不可取得：此工作目录不是 Git 仓库；当前以版本化文件和 SHA 追溯。
4. 最大 blocker 是 Owner 验收/语义选择与运行域前提，不是再增加测试数量。
5. 当前轮 Node event-time unit 已成功留档；独立保存复核/归档未收束，后续扩展已暂停。
6. next Owner 节点：双边/多方与 A/B/C 验收终点；随后 R2+L2、过期/恢复、资源线性化与 V0.5 登记域。
7. 严格双边单权威且立即决策/放行后，A 保守 4–8 周。
8. 有主机授权与可辩护资格路线时，B 累计约 10–20 周，C 12–24 周；硬界不可取得则无有限完工上限。
9. 本轮不继续实现、补新功能或启动实验；下一步仅等待 Owner 裁决并明确何时解除暂停。

