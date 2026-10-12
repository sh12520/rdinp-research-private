# V0.5 多智能体资源账本安全合同（候选）

`resource_ledger.py` 是单主机 SQLite 参考实现，不是已资格验证的 6G 资源控制器。它接收**上游已验签**的 V0.5 请求，并再次检查 Schema、发送主体、接收主体、完整计划原始字节 SHA-256 与 Profile 摘要。仅传入 `verified_principal` 参数不构成实际密码学认证；调用方必须先完成信任根与签名校验。

## 原子性与状态

INTENT 重放在返回持久决定前会重新核对决定体的状态/预约绑定及其摘要；损坏时返回 `CORRUPT_DURABLE_DECISION`，不会把数据库中的任意字节当作有效决定。新增正/负两类决定体的篡改测试。该检查依赖本地账本记录与已绑定的原请求字段；不等于对外部数据库攻击、签名密钥或真实存储故障的独立资格验证。

COMMIT 路径在使用持久 OFFER 前核对其闭合字段、`RESOURCE_OFFER/RESOURCE_RESERVED` 状态、reservation/epoch/fencing 与账本行的一致性。候选数据库现额外保存初始 INTENT 响应的稳定上下文和独立 `initial_decision_digest` 列；COMMIT 路径可据此复算持久 OFFER 的历史语义摘要，并确认其仍等于最初记录的摘要。受控负例改写 `reservationExpiresAt` 并重算 OFFER 体中的摘要，或单独改写保存的上下文，均在提交前返回 `CORRUPT_DURABLE_DECISION`、不产生新资源效果。旧候选数据库缺少这两列时显式拒绝打开，**没有隐式迁移**。两列仍位于同一未认证 SQLite 文件中，恶意者若可同时重写整行与审计记录仍能伪造一致字节；这不是抗恶意数据库改写、原签名留存或外部存储完整性资格。

所有资源操作使用 SQLite `BEGIN IMMEDIATE` 串行化；`synchronous=FULL` 下先提交持久决定/回执，再返回给网络层。以 `(negotiationId, intentId, initiatorId)` 和排除 `phaseId`/attempt/签名的稳定业务指纹识别同一逻辑意图。相同 INTENT 或 COMMIT 的 INITIAL/REPLAY 返回持久化的同一语义体；指纹不同即 `IDEMPOTENCY_CONFLICT`，不产生第二次资源效果。崩溃后用同一数据库、计划字节、Profile 和响应者身份重启；身份/计划不一致时拒绝打开。本地回归包含两个独立进程在数据库提交后、不关闭连接而直接退出的样例；它检验进程崩溃后重放，不等于断电/存储介质故障证明。决定与回执摘要亦与 Node 实现对照。

业务指纹不代替单次发送身份。候选 `request_attempts` 表在同一资源事务中持久记录 `(negotiationId, phaseId, messageAttempt)` 对应的完整已签名**逻辑对象**的 `SHA-256(JCS(message))`、`messageId`、发送者与签名 nonce。相同 attempt 重放须匹配该记录；内容、消息 ID 或 nonce 变化时返回本地 `IDEMPOTENCY_CONFLICT`。不同 attempt 不得复用已有消息 ID 或同一发起者的 nonce；`messageAttempt` 还必须不超过已绑定计划中该阶段的 `maxAttempts`，而非仅满足 Schema 全局上限。身份冲突在同一 SQLite 事务中回滚本次资源效果；缺少此表的旧候选库显式拒绝打开，须另行设计迁移。这里比较的是解析后 JCS 逻辑对象，不是原始 HTTP/CBOR/PCAP 字节；账本仍不自行验签，也没有定义冲突时的线上错误枚举或对端终态。

本地负例进一步覆盖了身份登记**发生在资源写入之后**的冲突：第二个协商首次 INTENT 复用已有 `messageId` 时，刚建的预约及审计事件随事务回滚；首次 COMMIT 复用同一发起者旧 nonce 时，刚写的确认状态及提交事件同样回滚。随后使用未冲突身份可正常预约/提交。账本专项 **31/31**、V0.5 完整 Python discovery **158/158** 通过。此测试证明当前 SQLite 事务路径的回滚行为，不证明外部资源控制器也能与数据库原子回滚；真实适配器必须另行给出资源效果线性化或补偿机制与故障证据。

幂等不能抑制对有效重复请求的回复。候选回归对四个阶段各送入 9 个不同 attempt，确认每次本地 API 调用都返回同一权威语义体，且只建立一次预约、应用一次提交；这仅证明账本调用路径不静默吞掉这些请求。网络层仍须为**每个实际到达并被接受的请求发送**可关联且已签名的响应，并提供逐请求响应产生/发送及 `C_i` 时限证据。否则即使双向连续丢包界成立，`A_i=(Bq_i+1)(Br_i+1)` 的活性证明也不适用。

资源状态为 `REJECTED`、`RESERVED`、`CONFIRMED`、`EXPIRED`。新准入在事务内按 CPU 与带宽两个维度检查 `已预约+已提交+新申请 <= 当前准入容量`。两个智能体同时竞争最后一份容量时，至多一个获得 OFFER。管理 epoch 可降低**新准入容量**；旧预约/提交继续由不变的物理保护池覆盖。这里不模拟实际物理容量损坏、迁移或跨节点资源复制；这些故障不能伪装成普通 epoch 变化。若请求观察的 epoch 已过期，即使新容量仍足够也用 `RESOURCE_EPOCH_CHANGED` 权威拒绝，不能错误地标成“不可行”。

本地另枚举了两智能体各一次 INTENT、条件 COMMIT 和一次租约到期事件的 30 种合法顺序；每一步检查资源不超额、账本不变量和至多一次提交。这只是有限状态交错测试，不覆盖真实并行调度、外部资源控制器、无线链路或无限执行。

预约租约由**服务器本机单调时钟**计量，时长直接来自绑定的 phase plan。参考实现于 INTENT 事务内、写入持久预约**之前**采样起点 `now`，以 `now+lease` 作为到期点；因此它对可用租期是保守的，并不等于已经测得“实际持久预约时刻”。COMMIT 仅在尚未过期且 reservation/epoch/fencing/decisionDigest 精确一致时原子生效。`reservationExpiresAt` 是用于显示与审计的壁钟时间，不参与租约安全判定，不应让客户端据此直接比较跨主机单调时刻。重复 COMMIT 仅读取原持久回执。到期预约只能释放一次；同一旧意图不能因重放重新占用容量。拒绝、预约、提交、释放都有可审计事件。

账本曾只在 COMMIT 事务开头读取时间：若其后处理跨越租约边界，旧实现仍可能写入 `RESOURCE_COMMITTED`。新增受控单调时钟跃迁负例先复现此缺口，再要求在资源状态转换前**再次**检查 `lease_until_ns`；若已到期，同一事务内失效预约并持久化 `COMMIT_NOT_APPLIED`，不写提交效果。该本地修订只缩小读取—提交窗口；最终“持久提交必须在线性化点前于租约到期”的证明还需要该尾段事务的最坏耗时、时钟和外部资源控制器资格。不能因新增复查便把 `resourceLeaseProofStatus=OPEN` 改成已证明。

调用方还必须提供可信的**本机启动身份** `boot_id`。同一启动周期重开账本时沿用单调租约；检测到启动身份变化时，同一事务内递增资源 epoch、把所有尚未确认的旧预约标记 `EXPIRED` 并记录审计事件。旧 epoch 的新 INTENT 因此须刷新观察值，不能在重启后按原 epoch 直接得到新 OFFER。已确认提交保留在持久账本中，不会伪装成未提交，其历史幂等回执也保持原字节语义，不因 epoch 变化改写。此参考实现不负责从操作系统可信读取 boot ID，也未证明重启后外部资源控制器对已确认分配的恢复一致性；启动身份错误或外部控制器状态丢失仍会使运行域资格失败。旧版未记录 boot ID 的候选数据库拒绝直接打开且不隐式建表迁移，必须经过明确迁移，而不能假定同一启动周期。重启期间的释放时延也没有硬界证明。

若已持久预约进入 `EXPIRED`，且 COMMIT 精确绑定原 OFFER，账本可持久化 `COMMIT_NOT_APPLIED / RESERVATION_EXPIRED` 回执体：`commitApplied=false`、原 `reservationId`/epoch/fencing/`decisionDigest` 和稳定 `receiptDigest`。同一 COMMIT 的 INITIAL/REPLAY 返回同一回执体；不同业务指纹失败关闭。账本只构造**可供外层签名的语义体**，并未自行验签请求或签署响应。未知预约、错误绑定、被拒绝意图的虚构 COMMIT、已确认操作的冲突重放，均不能借此生成“未提交”证明。这一局部证明仍依赖账本作为该资源的唯一权威；它不证明外部资源控制器无旁路效果。

当前示例计划 `terminalDeadlineMs=2000`，但 `resourceLeaseMs=2100`。因此仅在租约到期后可出具的未提交回执**不可能是该计划截止时间内的正常资源终态**；它只可作为 `RECOVERY_REQUIRED` 后的恢复/审计证据。当前 `COMMIT_INITIAL/REPLAY` 的原阶段预算不能合法延长到此时；本地账本允许迟到查询，不等于已定义可互操作的在线恢复操作。到原截止时间仍未知效果时必须按未知效果终止，不能等待到期后倒填“按时拒绝”。若希望把这类证明计入有界恢复，需要另行版本化恢复消息/阶段、期限、清理调度及双端时钟证明。

`inspect_invariants()` 检查保护池超额、拒绝副作用、确认缺回执、重复资源效果及 `leaseUntilServerNs + resourceReleaseBudgetMs` 之后仍未释放的预约；任何超界返回 `valid=false`、`hostTimingQualified=false`。候选数据库现为每条提交/到期后的非提交回执保存精确的稳定 `COMMIT_RECEIPT` 上下文；审计器据此反向重建稳定 `COMMIT_REQUEST` 业务字段，核对持久 `commit_fingerprint`，并调用严格回放校验复算每条回执摘要。`durableReceiptDigestsAudited=true` 仅表示当前文件中每条持久回执与同文件保存的上下文、OFFER 和请求指纹自洽，`durableReceiptCount` 给出被检查条数；它不是独立可信锚点，能够同时改写同一未认证数据库中这些字段的攻击者仍可伪造自洽记录。旧候选数据库缺少 `receipt_context` 时显式拒绝打开，**没有隐式迁移**。重放路径另会核对持久回执的精确字段和摘要，损坏时返回 `CORRUPT_DURABLE_RECEIPT`，不能当作成功/未提交证据。目前释放是调用 `expire_due()` 或处理新消息时的**惰性操作**，没有经验证的周期调度器。因此不能声称满足计划中的有界释放截止时间，也不能把本地测试标为完整确定性协议资格。

将现有 plan 的 `resourceReleaseBudgetMs=G` 拆成候选证明义务：`J` 为 lease expiry 到释放事务开始的最大服务器本机单调时延，`X` 为从事务开始到权威资源释放完成的最大时延；必须有 `J+X<=G`。lease anchor `t_a` 是保守预约起点（本实现采于持久预约之前），于是 `leaseExpiry=t_a+resourceLeaseMs`、`releaseDeadline=t_a+resourceLeaseMs+G`。若调度器停机/恢复无法给出有限上界，`J` 不存在，不能作确定性按期释放主张。隔离 sidecar [`lease-expiry-scheduler-candidate-v1.md`](../rdinp-v05-lease-expiry-scheduler-candidate-v1.md) 对声明值做 Python/Node 算术复算，但不运行调度器、证明 `J/X`、或改变 `resourceLeaseProofStatus=OPEN`。仅适用于仍未提交的 tentative reservation；已提交资源的释放属于另一生命周期。

## 未关闭的协议义务

1. 资源账本 API 尚未与实际已验签的网络端点、PCAP、正式故障注入和独立数据库证据相连；现有测试采用上游认证前提与临时 SQLite 文件。
2. 到期后可构造有稳定摘要的“未提交”回执体，但网络端点尚未将其签名并交付客户端；其它异常不是权威未提交回执。客户端在 COMMIT 已发出但没有**已验签、已关联且与原 OFFER 精确绑定**的权威结果时仍必须报告 `RECOVERY_REQUIRED`，不能从 HTTP 错误或超时推断资源未生效。
3. 服务器进程必须提供具有最坏调度界的到期清理和停机恢复机制，且对释放时刻与计划做证据核验；当前惰性清理只保障被调用时正确，不保障一定准时被调用。
4. `resourceLeaseProofStatus=OPEN`，跨主机时钟/漂移与实际执行时延界未取得资格。物理容量变化、多个资源节点、密钥轮换和动态发现也不在本参考实现的安全主张内。

本地回归：`python -m unittest -v tests.test_resource_ledger`。通过结果只证明该单文件 SQLite 模型在所测交错与故障下的状态安全，不证明无线环境的确定性活性。
