# Joint Time–Resource–Effect-Knowledge Model and Proof
2026-10-09；独立数学研究草案。未改合同/源码，未运行测试、仿真、枚举或定理证明器。
PROVEN 在本文只指明示抽象模型内的手工证明；CONDITIONAL 指依赖实现细化和环境前提；TESTED_ONLY 指历史有限样本；UNRESOLVED 不作已成立处理。没有获得新的运行域资格。

## 1. 模型、事件与假设
两个固定主体、一个诚实资源权威；持久状态不回滚、不丢失，签名/授权/绑定正确，没有旁路写入。资源效果是 SQLite 逻辑配额，不是 CPU/无线带宽执行。任意停机、任意调度延迟、伪造 boot、介质损坏、Byzantine 权威不在成功活性前提内。

时间先统一用 client clock 单位表示；做 lease 计算时显式转换到 server clock。不能直接相减两台机器的 monotonic timestamps。

| 事件/参数 | 起止边界 / 不重复计费 |
|---|---|
| s，D | immutable start 与相对最终 deadline；实际绝对界为 s+D |
| I，Ibar | s→第一阶段 origin o0；包括初始构造/持久化/start trace/初次 serializer；0≤I≤Ibar |
| o_i，R_i | 阶段 origin；attempt j 的 due 为 o_i+j R_i。due 不是实际网络发送 |
| C_i | due→成功验证的 private draft upper observation u_i；包括签名/发送抖动、交付、server queue/SQL/sign、验签、效果知识持久化和 private 检查 |
| w_i | u_i 后 official winner 成功持久化并可被主循环消费；u_i≠w_i |
| d_i | u_i→o_(i+1)，包括 w_i、serializer、必要 commitPossible write-ahead；只对非最后阶段计 |
| V | 最后 u→终态持久化→结果 queue publication；包括最后 w，不另加 d_last |
| b_i | 从 s 起算的有效严格 phase cutoff，含成功发布和失败发布预留 |
| a，L，t，τ，ε | server lease anchor、lease 长度、最终提交检查、全部剩余提交尾段上界和 margin |
| J，X，G | 到期后 cleanup dispatch、completion、允许总清理预算 |

C 不是 RTT，也不是单线程空载服务时间：必须在声明的全部并发 attempt/竞争负载下界定。RTO 仅产生新发送，不使旧 attempt 在 b_i 前退役。每个计划 attempt 至多一次应用发送，无透明 retry/redirect/应用复制。错误/problem 不自动成为业务成功回复。

损失模型：对每一 negotiation/phase 的 request **发送序列**，至多 q_i 连续项丢失；对该阶段实际生成的 correlated replies 序列，至多 r_i 连续项丢失。每个合法、可处理请求在有界执行下生成恰一个有效相关回复。响应可重排。此定义不是无线 packet loss、TCP loss、跨会话聚合 burst 或独立 Bernoulli 概率。

身份键及永久结果保留同冻结合同；“新的 negotiationId”不是未知效果的安全重试。
业务活性另需容量准入，或稳定容量拒绝；不把“语法有效”当作必然获得资源。

## 2. L1：有界双向损失的计数与紧下界 — PROVEN（受限模型）
设 K=(q+1)(r+1)，计划次数 N≥K。若此前尚未收到有效回复，前 K 个请求可分为 r+1 组，每组 q+1 个。每组至少一个请求送达，因此至少生成 r+1 个回复；其中不能全部连续丢失，至少一个送达。响应重排不改变总数结论；验证/处理合法性由模型前提承担。

下界：N<K 时，取请求损失模式 (L^q D) 重复，使前 N 项只有 floor(N/(q+1))≤r 个送达；丢失这所有回复，并在之后扩展为合法不超过 r 的 response burst。客户端在前 N 次无法获回复。q=0 或 r=0 同样适用。因此 K 是**单请求/单回复、该流约束下保证至少一回复的最小请求数**。

具体 q=r=1：前三请求 L,D,L，唯一回复 L；第四请求 D、回复 D。前三失败仍完全满足两个 burst≤1。不能使用 D,L,D 且两回复都丢失作为合法见证：后者违反 r=1。

令 H=(K−1)R+C。若所有未失败的 due→u 时长≤C，且必要发送不被错误地提前取消，则 u≤o+H。只有 H 严格小于有效剩余 cutoff 才保证合法选择。
在固定发送网格、首 K−1 无有用回复、最后回复取 C、且各最大成本可共同实现的矩形模型内，H 可达；**不声称它是所有 ARQ、编码、重复主动回复或自适应算法的普遍最优时界**。处理时间依赖 R/并发时，不能未经验证将 C 固定并任意缩小 R。

反例：零丢失、C>R，每个回复都在 R 后但在 C 内到达。若 RTO 立即退役旧 attempt，每个回复都失去资格；非退役消除此反例，但不能消除截止前没有预算的情形。

## 3. L2：阶段/发布组合充分条件 — PROVEN 抽象归纳，落到实现为 CONDITIONAL
对 m 个串行有效交换（冻结成功 m=4，拒绝 m=2），定义：
H_i=(K_i−1)R_i+C_i
P_i=Ibar+Σ_(j=0..i) H_j+Σ_(j=0..i−1) d_j。

要求：
(1) N_i≥K_i；
(2) 对所有阶段 P_i<b_i；
(3) P_(m−1)+V<D_branch；
(4) 任意提前失败触发 F 满足 F+J_fail+V_fail+margin<D_final；
(5) 所有上述执行/存储/时钟界实际成立，且能生成该分支所需的有效回复。

证明：o0≤s+Ibar。L1 给 u0≤o0+H0。若 u_i≤s+P_i，则 o_(i+1)≤u_i+d_i，故 u_(i+1)≤s+P_(i+1)。由(2)各选择合法，由(3)发布早于 deadline。拒绝的最后阶段也只计算自己的 V；最后 winner persistence 不重复算 d_last。

**事件精度**：证明“u<b”，不是“所有持久化都在 b 前”。w 必须先于消费，但其耗时计入 d 或 V。冻结 trace PHASE_WINNER_LATCH 在 persist 前产生，不能将该事件当作持久 winner 证书。最终发布以持久终态后的 queue insertion 为准，调用者后来拿到结果不是同一事件。

I=Ibar 可以通过初始预算检查，但所有 P/b/发布不等式仍严格。I>Ibar 只能安全拒绝，不能滑动 s，也不能算成功活性。如果 I 或最终 V 无有限实际界，则不存在从固定 s 起算的普遍按时发布保证。

必要性边界：在可同时达到全部最大值的串行矩形成本模型内，P_last+V≥D 的合法最坏轨迹使严格截止保证不成立。但真实成本可能相关、最大值不可同时实现、可有并行重叠；因此这不证明当前可行性检查是物理执行的充要条件。

## 4. L3：strict-tail 与非循环 lease guardability — CONDITIONAL
在同一个真实有效 server clock/boot 中，最终 guard 为：
t+τ+ε<a+L。
若从该 t 观察到 durable commit-return 观察的**全部**实际尾段≤τ，则 return<a+L，因持久提交发生不晚于 return，得到严格租约内提交。ε及观测误差语义必须与声明时钟模型一致；软件单调性检查不证明钟速/测量真实性。

τ 包含 guard 后的 hashing、SQL、日志/attempt/metadata 写入、fsync/commit、return sample。检查 INSERT 时点或随后检测到 overrun 都不能建立事前硬保证。

冻结配置的可行性检查独立于成功结果：
S=Ibar+H0+d0+H1+d1；
W=S+(K2−1)R2+jitter_client+error_client；
α=clientRateLowerPpm，β=serverRateUpperPpm（均>0）；
B_check=ceil(W_ns·β/α)+ceil(delivery_real_ns·β/10^6)+precheck_server_ns+error_server_ns；
B_check+τ+ε<L。

此处假定时钟速率界在区间上成立，delivery 是真实时长，precheck 包含 server 验证/锁竞争/最终检查前全部成本，client 抖动只按合同算一次；C 中的这些成本已用于另一条 phase 约束，不是对同一路径总时间再累加一次。
误差项必须覆盖所需的**整个区间转换误差**。若外部资料仅给单次采样误差，必须先推导双端点/区间误差，不能直接把一个端点的误差代入。冻结源码只把声明字段用于算术，没有验证这层环境解释；这仍是条件证明的适用义务，不是本轮补造的已资格前提。所有 client deadline 结论首先在其声明 clock 域成立；外推真实时间还需可辩护的速率/观测界。
a 因果上晚于 s，故用从 s 起算的全 prefix 上界保守覆盖从 a 开始的 lease 消耗；不需要跨机时钟 offset 同步，也不声称 I 在资源建立前真的消耗 lease。

证明顺序不能反转：先用声明的前缀/速率/交付/锁预算界定必要 COMMIT 的最终检查，再由该不等式排除 lease/tail guard 拒绝，最后才将有效 COMMIT 回复用于 L1/L2。还需 INTENT_REPLAY 在 lease 内的合法处理；其因果选中路径早于该 COMMIT，且相关 processing bounds 成立。不能以“既然 COMMIT 成功”来证明 guard 可满足。

**保守性反例（不是冻结配置数值）**：初始化 I=1000 个共同时间单位，资源此后才建立；余下预留后工作仅10、tail10、lease100，则实际预留后20<100可能可行；从 s 算入 I 的检查却拒绝。故“配置拒绝⇒现实不可行”是错误命题。这里是符号模型见证，不调整任何 fixture。

**尾段前提违例**：t=80、expiry=100、声明τ=10、ε=1，guard通过；实际 tail=25，return=105。监测只能保留 committed 并标前提违例，不能撤销或伪造 NOT_APPLIED。这不反驳条件定理，却反驳“任意 SQLite/OS 下严格尾段已保证”。

## 5. L4：逻辑资源与唯一权威结果 — PROVEN 抽象归纳
保护容量 P 不变，0≤Q≤P。U=Σ RESERVED/CONFIRMED units；初始 U=0。
reserve 的串行原子转移只有 U+x≤Q 时增加 U；commit 将相同 x 从 RESERVED 转 CONFIRMED，U 不变；expiry/cleanup/boot invalidation 只删除 tentative 用量。归纳得事务边界 0≤U≤P。Q 后续降至 U 以下不违反 P。

每 key 首资源预留只允许 INITIAL；冻结合同额外要求已处理 INTENT_REPLAY 才首次 COMMIT_INITIAL；REPLAY 不首次生效。效果、不可变 receipt 与身份记录同事务持久化。COMMITTED 不到期回退，永久 NOT_APPLIED 禁止未来 apply。故同 key 不能有两个不同首效果或两个冲突不可逆回执。RESERVED 历史 decision 与 COMMITTED receipt 不是冲突终态，它们表示不同层级事实。

DB rollback/media loss、多权威旁路、假签名等排除条件必须公开；单 DB 串行化不是跨权威共识或物理资源保证。

## 6. L5：效果知识的保持与确认次数分离 — PROVEN 抽象，真实性/存储为 CONDITIONAL
令 E_k∈{0,1} 表示该永久 key 的不可逆效果是否已发生；客户端可能集合 S_k 初为 {0,1}。这不是协议状态枚举：
有效真实 COMMITTED receipt 将 S 交为 {1}；
永久 NOT_APPLIED receipt 将 S 交为 {0}；
timeout、HTTP problem、第二次确认失败不提供排除任一 E 的依据，保持 S。
每次证据更新 S'=S∩evidence，可知 S'⊆S。两份冲突证据导致空集，应 quarantine，不擅自挑结果。稳定真实单权威模型排除这种冲突。
跨系统转移也要保持这一点：S={1} 依赖效果不可逆；S={0} 只能由永久 NOT_APPLIED 建立，且此后禁止 commit。不能把“暂时尚未发生”也作为永久 {0} 证据，否则随后的合法 commit 会破坏这种单调表述。

NO_COMMIT_SENT 是“当前执行前缀尚无可能 egress”，不表示未来永远不提交；write-ahead commitPossible 可以保守产生 UNKNOWN，即使随后在发送前崩溃。知识记录和 winner/draft 应分离持久化；恢复保留已经获得的证据。
确认计数 n=0/1/2 与 S 正交：n=1 后收到真实 COMMITTED 已令 S={1}；n=2 相同真实回执不再缩小 S。第二次确认仍可作为应用政策/轨迹见证，但不是更强的资源效果知识或共同知识。

不可区分轨迹：请求丢失，与权威已提交但回复丢失，在未取得有效回执时可产生相同本地观察。这个比较适用于有限尚不足以保证回复的前缀或成功前提失效的运行；**不能将无限无回复轨迹同时说成满足 K/C/活跃全部条件的运行**。在全部成功前提与 deadline 条件成立时 L1/L2 已排除此类最终 UNKNOWN。

限定：冻结协议 terminal 后不自动吸收晚证据为新在线终态，晚证据只供离线审计；知识保持命题针对已持久化、已纳入在线状态的证据。数据库丢失或权威回滚时不能延用上述证明。

## 7. T_joint：组合合同定理 — CONDITIONAL
若 L1 的流/有效回复条件、L2 的全部严格前缀/发布条件、L3 的 lease guardability/真实尾段界，以及 L4/L5 的身份/串行持久/真实证据前提共同成立，则：
(a) 所有已提交效果满足逻辑容量和单 key 唯一性；
(b) 容量准入分支在合法 lease 内提交，并在其 deadline 前完成冻结的两次效果确认与发布；
(c) 稳定容量拒绝分支在拒绝 deadline 前发布拒绝；
(d) 已获得 COMMITTED 知识不被后续确认失败撤销；
(e) tentative 清理在活跃调度 J+X≤G 时不晚于 expiry+G。

证明依赖图：持久/身份→L4；流与有界有效处理→L1；独立 guardability→L3→COMMIT 有效处理；L1+事件预算→L2；真实性+持久证据→L5；取共同适用条件的交集。boot 改变的原子 invalidation/epoch fencing 保持安全，但 crash/restart 不能自动维持原在线成功 deadline；离线恢复不续期。

这是一套可一般化到串行 m 个单权威交换的组合证明，不是新分布式原子提交算法。L3 植入不同阶段时需重算 S，不可直接套冻结四阶段索引。

## 8. 联合可行域及尚不成立的命题
固定 q/r 和可独立辩护的各成本上界，定义 F_suff 为：
N_i≥K_i、P_i<b_i、P_last+V<D、B_check+τ+ε<L、J+X≤G、0≤Q≤P 及安全整数约束的交集。
去掉整数 ceil/离散配置后，固定系数的时间不等式是线性半空间（严格界形成开边界），便于解释 slack；整数实现域有阶梯边界。不声称对变化的负载、q/r、C(R) 或业务容量的全局凸性/最优性。

安全性可以在成功可行域之外继续成立；没有成功可行域不等于不安全。某份合同在 F_suff 内不证明部署实际满足参数。
目前不能证明：F_suff 必要且充分；四阶段最少；C 可从测试最大值推得；普通 SQLite tail 存在已资格硬界；两次回复产生共同知识；所有 UNKNOWN 在线关闭；本定理是文献首次；Python 全程序 refinement。

## 9. 实现映射及证据层级
固定 source 路径：
C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/

| 本文义务 | 冻结精确来源 | 可保留的证据等级 / 缺口 |
|---|---|---|
| L1/L2 配置算术 | contracts.py:63–108；CONTRACT C5；CONDITIONAL-PROOF T1/T2 | 算术静态对应；流/C 前提未资格 |
| private selection≠durable winner | initiator.py:85–125，特别112/114/119；C4 | 只读核查顺序；历史 A-B01 样本 TESTED_ONLY；非全异常路径机检 |
| immutable s、I、commitPossible | initiator.py:152–177；C5；Proof T2 | 与历史 A-B02 证据对应；不运行测试 |
| L3 | contracts.py:90–100；authority.py:138–148 与 commit-return；Proof T3 | whole-tail 前提不可由后监测证明；B未资格 |
| L4 | authority.py:107–148、cleanup/__init__；Proof S1/S2 | 抽象归纳 + 历史有限 SQL/竞争见证 |
| L5/终态 | initiator.py:85–90、128–150、202起；Proof K1 | receipt persist 早于选择；离线恢复/terminal不可变；假设持久真实性 |
| 时钟 | events.py:11–19；CONTRACT C3/C5 | 只检查数值/单调，boot/rate/observation bounds 是外部条件，非代码证明 |

原39+13测试、运行/归档身份不变；未将任何历史有限样本升级为 PROVEN。本轮手工审查曾修正“D,L,D 两回复全丢”的无效反例，改用 L,D,L；同时明确 upper/latch 与 durable persistence 不同。仍需独立外部数学审查/机检与最近实时事务全文比较。

## 10. 理论价值判断
本项目新增 tight-count 推导和组合域描述具有说明价值；容量归纳、串行预算相加、证据集合交集均属基础方法。尚无足够依据将其包装为强纯理论原创。可争取的研究贡献是精确假设、事件细化、保守/不可行区别、端到端证据义务的一致交付；其新颖性需由 prior-art 对照，而不是定理命名建立。

