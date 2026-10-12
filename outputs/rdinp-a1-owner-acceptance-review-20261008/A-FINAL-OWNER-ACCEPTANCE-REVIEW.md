# RDINP A 最终 Owner 验收审计

日期：2026-10-08。审计角色：固定候选的独立验收复核（同一工作会话的第二轮审查，**不是外部第三方认证**）。

**建议：REJECT_AND_FIX。OwnerAcceptance=PENDING；releaseApproved=false；BQualified=false。**

字节与归档一致，已保存的 39 项回归通过事实成立；但发现一个暂存 winner 异常清理缺陷及一个截止充分条件的成本覆盖缺口。它们属于 A，不应以“B 尚未测时间界”掩盖。此前 A1–A6 的 CANDIDATE_PASS 是提交方结论，不是本轮验收结论。本轮没有修改候选、执行协议/测试、生成新协议运行或签署验收。

## 1. 固定基线与实际复核

| 身份 | 本轮复算结果 |
|---|---|
| sourceSnapshotId | `sha256:4183c7e7239be7099adb929593b02bc10d4358f184678582e871a43b046e1ca0`，一致 |
| runArtifactId | `sha256:d7f81937930e854783a6248f514af35c9c89e2759db8377c3c5bca1d4fa35022`，一致 |
| archiveId | `sha256:9f1cbb5c4f6b93a68ae4a9c4fd8e606687f7c65ccf51f492b6a46f81ee610b71`，一致 |
| 外部 deliveryId | `sha256:49205e34a20b97f50934d6f087121dc809e5318cd09489ab30ca8cf2061dbe44`，一致 |
| Git HEAD | null；本轮只读 git 检查仍返回非 Git 仓库，未初始化 |

直接读取最终 `run/source`，不以当前实现替代历史源。独立新增离线程序不导入候选或原 reviewer，不启动端点；只读文件，SQLite bytes 在私有 query-only 内存数据库中读取。

- 25 个捕获源码文件及当前对应文件全部匹配；最终 run 的 259 个 manifest artifacts 匹配。
- 叶归档 1,345 个路径及 delivery 11 个路径的对象长度/SHA 通过；所有现存 runs/reviews 文件均有叶归档条目；v30 原 SHA 一致。
- 原 execution 的 stdout/stderr Base64/SHA、39 tests / 21.021 s / exit 0 一致。历史六代运行分别保留，包含 093828Z 的 exit 1；失败 reviewer v1 保留。没有把历史通过数加总为最终测试数。
- 再次独立验证 257 个已保存 ES256 消息、127 项关联响应、75 次 SQLite integrity、37 个最终资源容量/重复提交检查；33 个已保存 client winner 均找到对应 latch 观察。
- 原 `final-review-v1.json` 的 6,815 项计数、reviewer 源哈希及 source/run 身份相符；本轮没有把它当作本轮重新执行的检查或完整性证明。
- 未发现必需冻结源码/最终运行文件缺失或未披露的失败删样。已披露的早期失败 reviewer 完整源码缺失仍存在，**不能复现该失败检查器**；其 SHA/traceback 保留且不支撑最终 PASS，故不单独阻塞 A。

复核产物：[OFFLINE-BASELINE-AUDIT.json](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-owner-acceptance-review-20261008/OFFLINE-BASELINE-AUDIT.json)；[离线程序](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-owner-acceptance-review-20261008/offline_baseline_audit.py)。结论仅为 `PASS_SAVED_BASELINE_COHERENCE_ONLY`。

**报告纠偏（非独立 blocker）：**`phase1-static-audit-v3.json` 实际有 **21** 项，不是提交报告/矩阵的 22 项。其 sourceSnapshotId `2303e720…` 是 8 文件 pins 对象的子集身份，不是最终 25 文件快照身份；8 个实际 pins 均匹配最终源，因此可引用为同内容合同子集审计，不能称一次 25 文件整版审计。叶归档内封装前进度文档与 delivery 最终报告的状态差异已明确披露，非混版运行证据。上述历史 bytes 本轮均未改写。

## 2. A 范围阻塞：不得在冻结版内修补

### A-B01 / 高：post-store 上界采样异常使暂存 winner 逃逸

**来源：**冻结 `initiator.py:80–99, 119–123, 144–160`；`events.py:15–19`；`CONTRACT.md` C3/C4；签名/事件补充的 latch 条款。

代码先在 81/86 行写入 `self.winners[phase]` 与持久状态对象的 winner，再在 88 行读取 post-store 上界。只有“正常返回且 >= cutoff”才执行回滚。若上界采样抛出 ClockError，97–99 行仅记 REQUEST_FAILED/notify，**不删除 winner、不恢复 state、不把故障送达主调度器**。Clock.now 检测回退时抛错但不永久锁死；后续合格样本可以恢复返回。主循环只检查 winner 是否存在，不检查该 winner 是否完成上界验证/持久化。

最小静态执行轨迹（**源码推导，未运行新测试**）：

1. 某阶段合法验签完成；pre-check 为 cutoff−1，尚无终态。
2. pre-check 后被抢占，实际暂存 winner 已在 cutoff 后执行。
3. post-store 时钟样本瞬时回退/无效，88 行抛 ClockError；临时 winner 留存。
4. REQUEST_FAILED 的记录或下一次采样恢复有效；主循环没有收到 ClockError，看到 winner 即推进下一阶段。
5. 后续阶段可正常完成并把该未通过上界验证的 winner 一并持久化；其 latchNs 仍是旧 pre-check 值，且不存在该阶段 PHASE_WINNER_LATCH 成功观察。

**影响：**不能成立“未取得合法 post-store 上界则失败关闭、不推进阶段”的 A4 实现主张；不能用 pre-check 数值证明 cutoff 内锁存。这个反例涉及已检测时钟故障时的实现行为，**不是反驳非递减时钟前提下的计数定理**，也不能声称真实网络已经发生该故障。A 承诺处理时钟失效，故不应整体推给 B。

现有覆盖不足：V8 仅覆盖正常读到 >= cutoff；V5 client clock failure 在 `before_latch` 即触发持续错误，未覆盖暂存后单次错误再恢复。本轮 33 个已保存 winner 全有正常 latch 观察，不排除未执行的异常分支。

**最小修复路径（需另行授权、新版本）：**在同一 serializer 内使 provisional selection 对 post-store 采样异常必回滚；明确将时钟失败传播到协商控制器，不能被普通 request failure 吞掉；保留先前真实回执知识，不回退为 UNKNOWN。不得仅补日志或让审计器忽略缺失 latch。

**所需最小新增验证（本轮未执行）：**在 INTENT/COMMIT 的 post-store 位置发生一次 ClockError、随后时钟恢复；确认无该 provisional winner/无后续阶段首次发送，终态失败关闭且已有 COMMITTED 知识保留；重开 client DB 核查没有幽灵 winner。还应保留现有等号、迟到回执、成功回执后二次失败回归。

### A-B02 / 中：全协商截止充分条件漏显式覆盖初始持久化前缀

**来源：**冻结 `initiator.py:129–140,149`；`contracts.py:78–87`；`CONDITIONAL-PROOF.md:29–37`。

固定 start 在初始 client state 持久化之前采样；首阶段 `phase_start` 却在持久化/NEGOTIATION_START trace 之后采样。所有 cutoff 仍相对原 start。合同累积预算从 `prefix=0` 开始；T2 的 d_i 定义为 **latch→durable winner/下一阶段 setup**，不覆盖首次 latch 以前的初始持久化。C 的明确定义是 **scheduled send→post-store latch**，也不能自动覆盖第一个 scheduled send 起点之前的耗时。

最小数学时间线（**不是新增运行/实验**）：使用已声明示例首阶段 cutoff=1000 ms、R=40 ms、C=120 ms、K=4、H=240 ms；令固定 start 后的初始持久化/首阶段准备耗时 I=900 ms。首阶段 due 为 900/940/980/1020 ms，每个请求的合格回复都在各自 due+120 ms，双向没有丢包，时钟单调。前三个回复均晚于 1000 ms，第四个 due 已越 cutoff，不能发送。静态 `H=240<1000` 检查通过，但不能推出此阶段按期成功。I 是有限、未被现有公式约束的成本，不需要无界暂停或存储损坏。

**影响：**正常截止检查仍会拒绝迟到响应，故此项本身不是资源安全反例；缺口是 T2 的充分条件和代码/配置映射尚不完整。不能将“未定义某段预算”与“B 尚未资格该预算数值”混为一谈。T1 的抽象计数引理不受影响。

**最小闭合路径（需另行批准修订）：**保持 immutable start，显式定义 I 的起止事件、成本和条件，并计入各 phase cutoff/最终发布可行性；或在首发送前证明剩余窗口可行，否则安全拒绝并明确不能主张成功活性。若改变 start 的语义，须 Owner 单独批准；不可偷偷刷新 deadline。Lease guardability 应另按 reservation anchor 推导（初始延迟可能抵消），**不因本项直接宣称 T3 已被反例推翻**。

**所需最小新增验证（本轮未执行）：**初始持久化前缀可行/等号/不可行三个边界；检查不滑动 start、不以调大 fixture 数值补洞，且合同条件与拒绝行为匹配。具体时间界取证仍属 B。

## 3. 七项核心安全/一致性复核

| 性质 | 独立结论及精确代码位置 | 限制/负证据 |
|---|---|---|
| 冲突权威决定 | 未发现诚实单权威、保留原 DB 下的 COMMITTED/NOT_APPLIED 冲突路径；Authority.business:107–146 先返回永久 receipt，决定/效果/回复同事务 | 不覆盖 DB 回滚、side writer、恶意签名；历史 RESERVED 与后来 COMMITTED 是不同对象，不是冲突终态 |
| 超售/重复提交 | BEGIN IMMEDIATE；准入 units<=max(0,Q−U)；COMMIT 转移而不新增 U；receipt 优先使首次提交至多一次（authority:78–146） | 逻辑配额，非物理控制；离线 37 个 DB 无超售/重复提交，仅有限支持 |
| deadline 后非法成功 latch | **FAIL：A-B01**；正常 >= cutoff 分支安全，但异常退出使 provisional winner 可被主循环采用 | 已保存正常/等号记录通过不覆盖单次错误恢复分支 |
| 严格持久提交尾段 | CONDITIONAL：authority:137–146 guard 严格 `< lease`；process:91–98 commit-return 后监测全尾段超界并保留效果 | 不能在不可界定 fsync 时保证硬截止；原 intentional STRICT_TAIL 违例保留，非资格通过 |
| crash/restart/迟到/重复 | 已保存有限路径支持稳定重放、boot 过期 tentative、保留 confirmed、旧 boot fence（authority:34–48,70–85,150–168；initiator:164–169） | 进程退出不是 OS/断电；错误 boot 标签/回滚存储不支持；A-B01 的异常路径另阻塞 |
| UNKNOWN 与成功知识 | 正常路径 correctly write-ahead；有效首 receipt 知识独立于二次确认（initiator:71–91,138–139,164–169） | HTTP error 非 authority reject；终态后 receipt 只作审计；A-B01 修复也不得丢失已知知识 |
| 首次效果阶段顺序 | authority:110–117,121–134 强制初始 INTENT、processed INTENT_REPLAY、首次 COMMIT_INITIAL；COMMIT_REPLAY 不首次生效 | prepared 是服务端处理标志，不证明客户端已收到回复，也不是分布式共识 |

## 4. 条件证明逐项裁决

| 证明项（冻结 CONDITIONAL-PROOF.md） | 本轮裁决 |
|---|---|
| S1（9–13） | 抽象容量归纳成立，units>0、串行事务、保留数据库是前提；实际程序仍 CONDITIONAL/TESTED_ONLY。Q<U 时无新正单位准入，不应误读为既有 U 也必须 <=Q。 |
| S2（15–19） | 抽象不可逆决定/首次效果转移成立；与已检查 authority 分支一致。不是全程序机器证明或跨权威共识。 |
| K1（21–25） | timeout 不可区分请求丢失与回复丢失的论证成立；真实性依赖诚实密钥/权威/存储。正常知识保留有证据；“invalid/late 不成 winner”的全路径实现映射受 A-B01 限制。 |
| T1（27–31） | K=(Bq+1)(Br+1) 计数成立，须同阶段/方向流、每个有效入站产生响应、无应用复制、live bounded endpoint；有限 11,533 流只是 TESTED_ONLY。H 从阶段调度起点起算，不能跳过初始前缀。 |
| T2（33–37） | **UNRESOLVED implementation alignment**：A-B01 异常锁存与 A-B02 初始前缀均未闭合。正确的条件公式必须覆盖所有事件区间；“CONDITIONAL”不是缺项公式的豁免。 |
| T3（39–45） | 尾段条件式推导有效：实际全尾段<=声明界才推出 durable-return<expiry；不可循环以成功提交反证预算可行。数值 guardability 有接口，但真实 rate/delivery/precheck/tail 界均未资格。 |
| R1（47–49） | 仅在正确 boot/单调时钟、保留 SQLite、有效调度 J/X 内成立；代码有清理/恢复路径，有限退出证据支持。不可推广到任意停机、断电/介质故障。 |

## 5. A1–A7 最终 Gate 裁决

下列 PASS 仅针对对应门禁的最小本地范围；任何一行不能替其他行放行。

| Gate | 裁决 | 来源与验收范围 | 未覆盖/阻塞 |
|---|---|---|---|
| A1 单一合同 | **BLOCKED** | 固定 source 的 CONTRACT、SIGNING、三 Schema/OpenAPI；8 文件 static pins 匹配 | A-B01 已承诺 fail-closed 的实现不符；A-B02 时间成本未闭合。非仅改报告即可全门通过 |
| A2 真实双端 | **PASS** | 最终 cases 中 `test_v2_actual_four_phase_chain-c2c72d29/fixture-0`、`test_v2_standalone_cli_real_dual_endpoint-763fcdbf/standalone`；真实 HTTP→SQL→签名→client | 仅已保存正常/拒绝与 CLI 本地链；非跨语言/远端资格或所有异常完备性 |
| A3 资源安全闭环 | **CONDITIONAL_PASS** | authority.py；`test_v7_concurrent_commit_at_most_once-951719f6`、`test_v7_concurrent_capacity_and_admission_shrink-eb523384`、V5/V6/V10/V11 保存记录 | 仅 SQLite 逻辑池；严格尾段/清理时限依赖声明前提，实际硬界属 B |
| A4 截止/唯一终态 | **FAIL** | initiator.py:80–99 与 A-B01；原 V8 等号/抢占、V9 UNKNOWN 有保存证据 | provisional winner 异常逃逸；A-B02 又阻塞充分条件，不可签实施闭合 |
| A5 证据贯通 | **PASS** | 固定 run manifest、inputs/events/SQL；本轮离线 257 验签/127 关联/33 winner 对齐及原 final review | 只对已保存执行；应用边界时间非内核时间，SHA 非执行真实性认证，不排除未覆盖分支 |
| A6 条件证明相符 | **BLOCKED** | CONDITIONAL-PROOF S1/S2/K1/T1/T2/T3/R1；本报告第 4 节 | T2 与故障处理映射未完成；不以缺乏全程序机械证明本身阻塞 A |
| A7 同版可追溯交付 | **CONDITIONAL_PASS** | 25 源、最终 run、失败源/输出、叶归档和 delivery 均一致 | 技术归档闭合；整体验收取决于 A1/A4/A6，OwnerAcceptance 仍 PENDING；没有正式 release |

## 6. Owner 最终决策包 / 最短路径

1. **冻结身份和归档一致吗？**是，按固定 source/run/archive 复算一致；报告的 22→21 属描述错误，不是丢失第 22 项证据。
2. **A1–A7 全满足吗？**否，A1/A6 BLOCKED，A4 FAIL；其余裁决见表。
3. **有未解决 A blocker 吗？**有 A-B01、A-B02。没有发现需立即放宽容量/不可逆权威决定语义的反例；这不是全程序无反例声明。
4. **条件证明边界？**只接受抽象引理及明确完整条件下的推导；具体实现有限记录为 TESTED_ONLY。T2 暂不接受其现有完整映射。硬时界/OS/存储/执行真实性均未证明。
5. **哪些不应继续阻塞 A？**真实主机/网络/loss/rate/C/T_tail/J/X 的资格、统计样本方案、生产密钥治理、断电与介质域、跨主机性能。这些仍属 B/独立扩展；多方、物理控制、在线恢复不属本 A。不得借此排除 A-B01/A-B02。
6. **推荐接受当前 implementation-complete 基线吗？****不推荐。REJECT_AND_FIX**，不建议仅加限制就接受已承诺 fail-closed 却未完成的固定实现。
7. **能否作为后续 B 输入？**可以保留为可追溯的未接受研究候选/负证据输入；**不能作为已验收 A 的正式 B 资格基线**。应先有新候选关闭两项、保存同版最小边界验证和既有回归，再提交 Owner；B 冻结本轮未解除。

若 Owner 后续授权，最短顺序为 **A-B01 异常原子性修复 → A-B02 条件/预算闭合 → 必要定向验证与整版回归 → 新 source/run/archive → 重新验收**。必须新版本/新快照，不改本次三个固定 ID，也不删除任何失败。两个问题都不需要服务器、网络注入或 B 实验；本轮仅申请所述最小修订与验证的后续单独授权，未执行。

## 来源定位与新增产物边界

冻结源根：`outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/`；最终证据根为同 run 的 `cases/`。表内 case 名称是实际唯一目录，不是新造轮次。

- [冻结 initiator.py / 暂存与异常](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/initiator.py:80)
- [冻结 events.py / 时钟异常](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/events.py:15)
- [冻结 contracts.py / prefix 预算](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/contracts.py:78)
- [冻结 authority.py / 资源事务](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/authority.py:78)
- [冻结条件证明 / T2](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/CONDITIONAL-PROOF.md:33)
- [冻结合同](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/CONTRACT.md)
- [冻结签名/事件合同](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/runs/20261008T094027Z-be8db6aa/source/SIGNING-AND-PREIMAGES.md)
- [原静态审计 21 checks](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-20261008/phase1-static-audit-v3.json)

本轮只新增本独立目录中的报告、离线 checker 及其结果；没有写回候选 README/INDEX、验收状态或归档，也没有修改 G1–G6。OwnerAcceptance=PENDING 是状态记录，不是签署。
