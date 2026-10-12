# 固定成员 N 方意图协商：方案 B 的隔离设计候选

2026-09-26 适用条件补正：逐成员、逐波方向丢包界必须在对应消息身份筛选后的序列上成立；混合并发流的全接口 loss-run 不足以推出 `A=(Bq+1)(Br+1)`，网络复制也会使 `2ΣA` 失去物理开销上界。见[流作用域勘误](../rdinp-v05-loss-stream-scope-erratum-v1-20260926.md)。旧候选计划尚无机器可判定的流作用域/复制政策字段。

状态：`DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。研究负责人尚未确认[多方范围选择](../rdinp-v05-multiparty-scope-gap-v1-20260925.md)；本目录不是 V0.5 修订、不是获批线上消息版本、不是 6G/跨主机实验资格。候选内容包括封闭的[两波计时计划 Schema](group-plan.schema.json)、[四类消息 Schema](group-message.schema.json)、[算术校验](group_plan.py)、[消息绑定校验器](group_wire.py)、[入口适配器](group_service.py)、[单权威状态模型](group_model.py)、[成员侧决定视图](member_model.py)、[成员回复重放缓存候选](member_reply_cache.py)与[SQLite 共享资源/journal 模型](group_journal.py)。没有可互操作 HTTP/UDP 绑定或双端程序；本地 SQLite 测试不构成目标文件系统上的持久性资格。

## 明确的安全范围

一个 `groupId` 绑定不可变 `intentId`、排序后的 N≥3 成员集合摘要、单个资源权威、共同资源向量、资源 epoch 和计划原始字节摘要。此候选把 `resourceEpoch` 定义为 admission policy 版本；占用量由每次最终 COMMIT 事务内重算并序列化，不靠 epoch 代替容量锁。协调者是该资源池的唯一非拜占庭权威；成员身份/签名验证、目标环境中的持久投票、协调者 journal、时钟和资源控制器正确性均为**外部待证明前提**。候选 `group_journal.py` 用本地 SQLite `BEGIN IMMEDIATE` 实现单权威事务参考，并测试并发提交/重开；它不证明目标主机的 fsync、崩溃恢复、介质故障或 OS/硬件行为。这里不解决多个资源权威间的原子提交、动态发现或任意分区共识。

1. **PREPARE 波**：协调者向每名固定成员发送同一意图的有界请求；成员持久记下 `ACCEPT/REJECT` 并返回经认证投票。权威按同一单调时钟域记录投票接收时间；`receivedMs < prepareCutoffMs` 才算按时，恰等于 cutoff 的票视为迟到。相同投票幂等；同一成员的冲突投票在提交前使 group 失败关闭。收到任一 REJECT 可准备 ABORT；到预注册的 `prepareCutoffMs` 仍缺按时票也只能准备 ABORT，不能臆造 ACCEPT。
2. **单点决定事务**：协调者在同一资源权威事务中复核 epoch、容量、租约和全部投票；只在全员 ACCEPT 且资源可行时持久 `COMMIT` 一次，否则持久 `ABORT`。`COMMIT` 后缺少决定 ACK **绝不回滚或改写成 ABORT**；未知端点只能恢复。
3. **DECISION 波**：协调者向全部固定成员重放同一已持久 group 决定。成员先验证并持久写入，再返回绑定该决定摘要的 ACK。协调者收到全部 ACK 才知道每名成员已持久观察决定；成员无需知道其它 ACK 才能持有自己的权威结果。欠缺 ACK 时协调者保留原决定，不能重新分配已提交资源。

候选消息类型为 `GROUP_PREPARE`、`GROUP_VOTE`、`GROUP_DECISION`、`GROUP_ACK`。闭合 JSON Schema 负责字段类型/额外字段门禁；本地校验器另外核对路由角色、成员集摘要、计划/意图绑定、资源向量、决定摘要与 ACK 目标。每条消息的 `attemptOrdinal` 进入逻辑 attempt key；同键同摘要是幂等重放，同键异摘要使本地 guard fail closed。当前候选明确要求 `canonicalization="JCS-RFC8785-INT-V1"`：消息、资源向量、决定和排序成员集的 SHA-256 内容摘要使用同一 RFC 8785 整数子集，并按用途做域分离；整数超出 I-JSON safe range、浮点数及 lone surrogate 均失败关闭。消息摘要覆盖该 canonicalization 字段且不含 `messageDigest` 本身；`planSha256` 另按原始计划文件字节计算。该 profile 是未批准候选，不是签名或来源认证；实际重试预算仍须对照计划中的具体阶段/成员。

在上述前提和两波实际发送流的双向连续丢包/处理界内，所有成员可在**协调者时间坐标**的界内收到同一决定；这不自动证明各成员本机均判为 `TIMELY_*`，还须通过[成员本机截止换算门禁](MEMBER-DEADLINE-BRIDGE-CANDIDATE.md)。这里的“一致”是同一决定，不是无限层次的共同知识。若协调者在持久 COMMIT 后崩溃、DECISION 波界失效或成员无法验证签名，部分成员可能只有 `RECOVERY_REQUIRED`；不能用本机截止推断全体 ABORT。ABORT 和 COMMIT 都须有可认证的共同决定；仅凭本机超时不是共同拒绝。

成员侧候选模型要求先由外部完成权威身份及决定签名验证，再核对完整 group/intent/成员集合/计划/资源/epoch 绑定与决定摘要。界内首次收到一致决定才是 `TIMELY_COMMIT` 或 `TIMELY_ABORT`；本机 deadline 到达但无决定时为 `RECOVERY_REQUIRED`，之后到达的 COMMIT 可保存为恢复证据，却不能追认成按时成功。同一摘要重放幂等；不同、即使分别通过外部验签的权威决定是 `INTEGRITY_FAILURE`，不能继续报告正常终态。该模型的摘要只是局部字节绑定，**不提供权威签名、全员投票证书或实际资源效果证明**；若要成员独立核查“全员 ACCEPT”，须在后续线上决定证书中加入可验证投票证据，或明确保留对单权威的信任假设。

## 尝试数、消息上界与截止

每名成员 `j`、每波 `w∈{PREPARE,DECISION}` 的一次请求–响应交换采用独立界：

```text
A[w,j] = (B_request[w,j]+1)(B_response[w,j]+1)
G[w,j] = (A[w,j]-1) R[w,j] + C[w,j]
```

请求/响应丢包界必须分别作用于**实际发送序列**；每个到达请求须在 `C[w,j]` 内产生且验证一条可关联响应。并行 fan-out 的最大发送偏斜分别记 `F_prepare/F_decision`。冻结 `prepareCutoff > F_prepare + max_j G[PREPARE,j]`；协调者决定事务上界为 `C_decision`，终态发布成本为 `V`，则保守全员终态条件为：

```text
T_terminal > prepareCutoff + C_decision + F_decision
             + max_j G[DECISION,j] + V
lease > prepareCutoff + C_decision
wireDatagrams ≤ 2 × Σ_j(A[PREPARE,j] + A[DECISION,j])
```

最后的 datagram 是逻辑应用请求/响应上界；若签名、证书或成员集合导致 IP 分片，一条逻辑消息可能不再是一条无线数据报，必须另设实际字节/MTU 门禁。示例 N=3、每方向 B=2、每波 A=9、R=50 ms、C=70 ms，给出 `prepareGuard=475 ms`、`prepareCutoff=500 ms`、`terminalGuard=1025 ms`、候选截止 1100 ms 和最多 108 条逻辑数据报。所有值仅为合成算术样例；`C/F/V`、跨主机时钟换算和资源事务尾段**不是**已取得的硬界。

## 本地测试环境

在此候选目录运行测试前，安装 [`requirements-test.txt`](requirements-test.txt) 中的测试依赖：

```text
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -q
```

`jsonschema` 是 wire/service 校验测试的必需依赖；`test_group_jcs_interop.py` 会在 PATH 存在 Node.js 时额外运行跨运行时向量，没有 Node.js 时该单项会被跳过。该清单仅供隔离候选测试使用，不是生产/协议依赖声明，也不固定运行时环境或形成互操作资格。

## 当前可复核内容与下一门禁

本地模型穷举 3 名成员的 8 个投票向量 × 6 个到达顺序，共 48 条，检查仅全员 ACCEPT 可 COMMIT、至多一次资源效果、所有成员可 ACK 同一不可变决定；另有缺票截断、epoch 变化、租约到期、冲突投票和缺 ACK 后不得回滚的负例。成员侧另测三名成员观察同一决定、按时 ABORT 与本机超时分离、迟到 COMMIT 不追认为按时成功、冲突决定及重哈希篡改失败关闭。`group_plan.py` 校验完整成员覆盖、每波双向重试、严格截止、lease 和消息上界；`qualified=false` 恒成立。按“本地测试环境”段先安装测试依赖，再运行 `python -m unittest discover -s tests -q`。

候选包含单 group 内存状态机、SQLite 单权威资源 journal、消息 Schema/绑定校验器和入口适配器。适配器先要求调用方提供已认证主体，再校验 GROUP_VOTE/GROUP_ACK 的路由和绑定，并在同一 journal 写事务中持久记录消息 attempt 与投票或 ACK；journal 自身复核消息摘要和资源请求绑定。历史全套候选快照 **43/43 通过**。该快照不代表下面的最新改动已通过整套测试。进程退出测试仅覆盖 SQLite 返回持久决定后的进程级重开路径；不覆盖提交事务中断、操作系统/主机崩溃、断电、目标介质故障、生产密码学或实际无线时限。适配器不监听 HTTP/UDP、不验签、不签发输出消息，也没有定义 attempt 冲突的远端拒绝报文。Schema 现在显式固定候选 canonicalization id，但该算法尚未获协议评审批准；信任根、密钥身份、授权撤销、承载编码和对端实现仍缺失。负责人若选择多方范围 B，还需目标存储资格、签名与信任根合同、已知成员可信注册、端点集成、客户端状态机/HTTP 或 UDP 接口、两端独立实现、失败注入和正式预注册跨主机证据；若选择 A，本候选不应混入双边发布主张。

### 2026-09-26：投票 cutoff 时间模型对齐

内存参考模型现在与 SQLite journal 显式绑定 `createdMs < prepareCutoffMs < leaseDeadlineMs`，并为每张投票保留首次本地接收时间。`receivedMs < prepareCutoffMs` 才算及时；恰等于 cutoff 的票为迟到。相同投票重放不覆盖首次接收时间；全员及时票可以在 cutoff 后、lease 前完成决定；任何实现都不得用早于已记录投票接收时间的 `nowMs` 终结 group。内存模型移除了调用方布尔值 `prepare_cutoff_reached`，避免让调用方伪报 cutoff 已到。

安全整数边界复核还发现内存模型的 admission epoch 更新少了 journal 已有的上限检查：`MAX_SAFE+1` 会先改变本地模型，随后在 JCS 决定摘要序列化时抛错。现更新入口在状态变更前要求 `currentEpoch < epoch <= MAX_SAFE`，并加了状态未变负例。该修复仅作用于隔离方案 B 候选；需继续由一致性测试确认，不是生产状态迁移或跨运行时/真实资格证据。

最初默认环境的聚焦验证为 35 项执行、34 通过、1 跳过；完整 discovery 因缺少 `jsonschema` 有 14 个依赖错误。为让该候选的 wire/service Schema 测试可复跑，现已新增仅候选使用的 `requirements-test.txt`。在隔离 Python 3.12.14 venv 安装该文件（本次解析为 `jsonschema 4.26.0`，PATH 中也有 Node.js）后，完整 discovery **48/48 通过**，包括 cutoff 边界、迟到票、首次收票时间重放保留、接收时间因果性以及跨运行时 JCS 向量。之前缺少依赖的失败快照保留为环境限制记录，不再代表最新测试状态。该依赖文件不是生产协议依赖声明；以上变更仍只属于隔离候选，不修改生产 Schema/枚举。

随后在同一 JCS 安全整数边界审阅中发现内存参考模型的 admission epoch 更新缺少 `MAX_SAFE` 上限；传入 `MAX_SAFE+1` 会先改变模型，之后生成决定摘要时才被 JCS 拒绝。现已将上限前置到状态变更前，并验证最后一个合法 epoch `MAX_SAFE` 可被接受、再递增会失败且 admission 不变。全套候选测试现 **49/49 通过**。这是与 journal 边界一致性的候选模型检查，不改变方案 B 待审批状态，也不构成生产 epoch/存储或网络资格。

### 2026-09-26：投票冲突接收时刻因果性

复核发现，语义冲突投票或相同 `messageAttempt` 的异内容冲突虽会锁存 `VOTE_CONFLICT`，此前却未保留冲突包的接收时刻；模型允许调用方用早于该证据接收时刻的 `nowMs` 生成 ABORT。内存模型和 SQLite journal 现保留准备态中已观察冲突的最大 `receivedMs`，`finalize(nowMs)` 在 `nowMs` 早于该值时失败关闭；journal 也记录冲突时间，并为既有隔离候选数据库提供追加列的本地迁移。测试覆盖重复/递增冲突时刻、同 attempt 异内容、旧候选数据库重开迁移及因果边界。聚焦套件 **34/34**、当时完整候选套件 **51/51** 通过；随后新增内存模型↔SQLite journal 对全部 8 种投票向量 × 6 种到达顺序的交叉一致性检查，逐条比较精确决定、决定摘要与资源占用增量，扩展后完整套件先为 **52/52**。再将此交叉检查扩至冲突因果性、资源 epoch 变更及租约到期的终态/摘要一致性，最新完整套件 **54/54** 通过（Anaconda Python 3.13.9、`jsonschema` 4.25.0、Node.js v24.15.0；完整运行无 skip）。只修订未批准的 V0.6 方案 B 候选内存模型与 SQLite journal；不修改生产 Schema/枚举、不定义 wire 冲突回复，也不证明目标存储、远端时钟、双端或无线资格。方案 B 和所有发布门禁仍待负责人/证据关闭。

### 2026-09-26：成员端请求—回复重放缓存候选

N 方重试界依赖“每个成功到达的 PREPARE/DECISION 请求都产生一条可关联的 VOTE/ACK”。现有 coordinator-side service/journal 记录收到的投票与 ACK，却没有成员侧回复构造/缓存接口，不能据此证明重复请求不会被静默抑制。新增隔离的 `member_reply_cache.py`：相同 attempt 的 JCS 等价重放返回原回复字节；新 attempt 得到 attempt 匹配、语义稳定的 VOTE/ACK；同 attempt 异内容、跨 attempt 请求/回复语义漂移和错误关联均失败关闭。focused tests 覆盖 PREPARE/VOTE 和 DECISION/ACK。候选套件现为 **63/63**（Anaconda Python 3.13.9、`jsonschema` 4.25.0；独立 Node JCS 子套件 4/4 也实际运行），详见[本地测试报告](member-reply-cache-test-report-v1-20260926.json)。此缓存仅为进程内、未签名候选，要求调用方先认证请求并持久固定语义决定；它不证明崩溃重启恢复、签名/传输包装、真实发包或到达。生产实现仍需在 egress 前持久缓存最终认证后的回复表示；没有新增消息类型，也没有修改生产 Schema/枚举。

### 2026-09-26：成员端请求—回复重放缓存候选

N 方重试界依赖“每个成功到达的 PREPARE/DECISION 请求都产生一条可关联的 VOTE/ACK”。现有 coordinator-side service/journal 记录收到的投票与 ACK，却没有成员侧回复构造/缓存接口，不能据此证明重复请求不会被静默抑制。新增隔离的 `member_reply_cache.py`：相同 attempt 的 JCS 等价重放返回原回复字节；新 attempt 得到 attempt 匹配、语义稳定的 VOTE/ACK；同 attempt 异内容、跨 attempt 请求/回复语义漂移和错误关联均失败关闭。focused tests 覆盖 PREPARE/VOTE 和 DECISION/ACK。此缓存仅为进程内、未签名候选，要求调用方先认证请求并持久固定语义决定；它不证明崩溃重启恢复、签名/传输包装、真实发包或到达。生产实现仍需在 egress 前持久缓存最终认证后的回复表示；没有新增消息类型，也没有修改生产 Schema/枚举。

### 2026-09-26：成员侧 SQLite 回复 outbox 候选

新增隔离的 [`member_reply_journal.py`](member_reply_journal.py)，将成员投票或已观察决定与相应**未签名**的规范 JSON 回复放在同一个 SQLite 写事务里，提交后才返回回复字节。相同 attempt 在进程重开后仍逐字节重放；新 attempt 沿用已持久投票/决定并产生相应 ordinal 的回复。COMMIT ACK 需要成员已有持久 ACCEPT；同 attempt 异内容或重开后相冲突的决定使该成员 outbox 锁存失败关闭。测试还注入提交前故障，确认投票和回复同时回滚。此前协调者侧 journal 没有覆盖这一成员出站路径；此模块也不修改它。

此结果只验证本机 SQLite 进程级重开与本地事务行为。`signature_verified` 由调用方宣称，模块**不执行**签名验证；缓存也没有保存最终签名、密钥身份或传输表示，不证明真实请求一定送达、回复发出、目标文件系统在断电后持久，也不证明跨主机时限。生产接口还需要外部验签、出站最终认证表示的持久化与原子 egress 规则，以及目标环境故障注入/资格证据。仍为 `DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`；未新增线上消息类型，未改生产 Schema/枚举，方案 B 未获冻结。见[本地测试报告](member-reply-journal-test-report-v1-20260926.json)。

### 2026-09-26：成员 outbox ↔ 资源权威入口合成贯通

新增 [`tests/test_member_authority_roundtrip.py`](tests/test_member_authority_roundtrip.py)，以各成员独立 SQLite outbox 产生真实候选消息字节，再交给协调者的 Schema/绑定入口及资源 journal。覆盖三成员全员 ACCEPT→持久 COMMIT→逐员 ACK、成员重开后同 attempt 逐字节重放及新 attempt 同语义投票；另覆盖全员 ACCEPT 但 admission 容量不足→持久 `RESOURCE_INFEASIBLE` ABORT→逐员 ACK 且资源占用为零。两个路径都检查权威 journal 完整性。该测试证明当前**本地候选接口**可按此消息形状拼接，不证明外部验签、两端独立实现、时钟/丢包硬界、故障主机持久性或真实网络资格。结果见[贯通测试记录](member-authority-composition-test-report-v1-20260926.json)；不改变方案 B 的待决地位。

### 2026-09-26：成员持久截止分类候选

成员 outbox 原先只保存决定摘要/回复，重开后无法判断首次决定是按时观察还是仅作迟到恢复证据。现为隔离候选增加冻结的本机 `terminal_deadline_ms`、持久 `decisionObservedMs`/`lastObservedMs` 和 `PENDING`、`TIMELY_COMMIT`、`TIMELY_ABORT`、`RECOVERY_REQUIRED`、`INTEGRITY_FAILURE` 分类。首次决定恰在或晚于 deadline 时不得追认成按时成功；无决定时本机截止只能进入恢复，不得推断 group ABORT；同一决定在截止后重放不改写原分类。晚到的新 PREPARE 不生成新投票，已有 attempt 仍可重放原回复。所有观测时刻由调用方提供，必须在同一可信本机单调时钟域内非递减；时钟重置、跨主机截止换算和稳定硬界仍属外部资格条件。旧 outbox 格式在初始化写入前失败关闭，单元测试核对拒绝后旧 DB 字节不变；未迁移或覆盖历史证据。见[新版测试记录](member-terminal-outbox-test-report-v1-20260926.json)。这仍非正式线上行为冻结。

### 2026-09-26：跨本机截止的算术桥接门禁

新增[未冻结的截止桥接合同](MEMBER-DEADLINE-BRIDGE-CANDIDATE.md)与纯算术接口 [`member_deadline_bridge.py`](member_deadline_bridge.py)。若外部先合格地建立整个协商期间的成员−协调者时间区间 `[L,U]`，成员的保守本机截止为 `D+L`；在协调者投送上界 `G` 内保证成员仍判按时，另需严格 `D−G>U−L`。当前合成示例 `G=1025 ms,D=1100 ms` 只有 75 ms 裕量；以**假设性** `[-100,+100] ms` 区间压力测试，200 ms 宽度使该门禁失败，最小整数毫秒截止为 1226 ms。`audit_plan` 的通过不能代替跨主机成员本机按时资格，也不能从旧 V3-B0 wall-offset 证书直接推导本式 monotonic 区间。有限域穷举及边界测试通过；见[桥接测试记录](member-deadline-bridge-test-report-v1-20260926.json)。没有改示例计划、生产 Schema 或线上枚举，也没有宣布任何时钟/网络正式资格。

### 2026-09-26：协调者实际请求发送预算

新增[候选请求 egress 合同](GROUP-REQUEST-EGRESS-ACCOUNTING-CANDIDATE.md)与 [`group_request_egress.py`](group_request_egress.py)。计划的 `2ΣA` 是附条件的应用层逻辑数据报上界；同一 attempt 的额外真实发送仍计数，不能靠幂等标签免费豁免。隔离审计对调用方提供的逐条原字节列表核对计划、消息 Schema、成员/波次预算、连续 ordinal、相同 attempt 的字节稳定性及跨成员决定一致性。5 项聚焦测试与完整候选 **89/89** 通过；记录见[测试报告](group-request-egress-test-report-v1-20260926.json)。列表来源/完整性、成员回复、真实收发、签名、时限、无线分片均未验证；这不提升当前 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 状态。

### 2026-09-27：单次请求—回复配对接口

新增[隔离的抽象操作合同](GROUP-EXCHANGE-PAIR-CANDIDATE.md)和 [`group_exchange_pair.py`](group_exchange_pair.py)：在已绑定成员、group、计划、资源与波次的前提下，`GROUP_VOTE` 只可回应同一成员同一 attempt 的 `GROUP_PREPARE`，`GROUP_ACK` 只可回应同一成员同一 attempt、同一持久决定摘要的 `GROUP_DECISION`。单条合法但对应未发送 attempt、错误成员和错误决定摘要均失败关闭。5 项聚焦、全候选 **94/94** 本地测试通过，详见[版本化测试报告](group-exchange-pair-test-report-v1-20260927.json)。这只核对调用方给出的两份字节，仍不证明实际发送/接收、认证、成员落盘、时限或资格；线上承载与错误枚举未定，未修改生产 Schema。

### 2026-09-27：权威入口的本地出站登记门禁

新增[隔离候选合同](GROUP-CORRELATED-SERVICE-CANDIDATE.md)与 [`group_correlated_service.py`](group_correlated_service.py)：协调者先在同一 SQLite journal 登记每个拟发送请求的原始字节，再接受同成员、同波、同 attempt 的 VOTE/ACK；未登记回复不得进入该包装层的权威写入路径。重复登记同一 attempt 也消耗预算，异字节重放失败关闭。初版 6 项聚焦、全候选 **100/100** 的[历史测试报告](group-correlated-service-test-report-v1-20260927.json)保留；新增成员 outbox 与该门禁的双端本地贯通、双方重开及新 attempt 测试后，最新为 7 项聚焦、全候选 **101/101**，见[新版测试报告](group-correlated-service-test-report-v2-20260927.json)。旧入口与 journal 仍可绕过此包装层；登记不证明实际发送、接收或验签。因此仅是本地候选门禁，不提升正式资格状态。

### 2026-09-27：租约回收后的时间倒退反例

发现共享资源 journal 在回收租约后，仍可用早于被回收租约截止的 `now_ms` 终结另一个 group 或请求资源快照，导致已回收 group 在过去时间坐标的占用被隐去。已为隔离候选的终结、回收和快照入口增加[持久租约回收边界门禁](GROUP-LEASE-RECLAMATION-TIME-BOUNDARY-CANDIDATE.md)。测试先复现失败，再验证进程重开后倒退时间被拒绝、恰在边界可继续；本地完整套件 **102/102** 通过，见[版本化测试报告](group-lease-reclamation-boundary-test-report-v1-20260927.json)。该修正不等于全局时钟资格或历史快照保证，不改变正式阻断状态。

### 2026-09-28：计划与 journal 时间起点绑定

协调者入口现核对 journal 的绝对准备 cutoff 与租约截止是否严格等于 `created_ms` 加已绑定计划的相对时长，并拒绝派生安全整数越界。[增量合同](GROUP-PLAN-JOURNAL-TIME-BINDING-CANDIDATE.md)记录原 fixture 租约与计划不符的反例及范围限制；当前本地完整套件 **103/103**。下层 journal 可绕过包装层、起点来源与真实时钟仍未资格验证，故状态不变。
