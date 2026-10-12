# RDINP — Independent Theorem Review

2026-10-09 · READ_ONLY_RESEARCH · Owner D1=A / D2=A / D3=A。
对象：已验收 RDINP-A1-CANDIDATE-2 及前轮独立 L1–L5 / T_joint / F_suff。本文不是冻结协议的修订或新验收决定；没有运行协议、测试、仿真、枚举或证明器。

## 1. 重要告警：L1 的计数结论不能直接推出现有时间界

**发现：合法额外 attempt 与回复生成重排，能够反驳当前普遍的 `N≥K ⇒ H=(K−1)R+C` 主张。** 不是超售、双提交或签名伪造反例；是已验收合同 C5 / 条件证明 T1 的适用范围风险，须交 Owner 判断。不能仅以“环境前提违例”归档。

按前轮JOINT-THEOREM-AND-PROOF.md第25行明确的生成流定义，对 request 发送流给连续损失界 q，对实际生成 response 流给界 r；冻结T1允许重排、Contract允许N大于K。取一个阶段，q=0，r=1，K=2，N=3，R=1，C=10，阶段 origin=0，严格 cutoff=12，lease 充分长，时钟/存储/处理界均正常。原算术 H=11<12。若将response burst另定义为按请求编号排列而非实际生成流，那是不同且更强的限制，需要Owner明确，不能静默更换前提以排除本反例。

| attempt | due / 实际发送 | 权威生成回复时刻及顺序 | 回复损失 / 客户端观察 |
|---|---:|---|---|
| 0 | 0 | 0.25，第一份 | 丢失 |
| 1 | 1 | 3.25，第三份 | 丢失 |
| 2 | 2 | 2.25，第二份 | 在11.8完成验签，private upper观察为12；达到 cutoff，不得 winner |

请求全送达，q=0；生成顺序为 0→2→1，损失序列为 L,D,L，最长连续损失1；每个合法请求恰生成一回复。唯一非丢失路径 due 2→private upper 12，用时10，不超过 C。调度、验签、持久化可选择在各声明界内；无崩溃、无超售、无尾段超界。前 K 个请求的两份回复虽均丢失，在生成流中却**不连续**，因为额外 attempt 2 插在中间。它打断丢失串，但自己的最迟可用时间为 2R+C=12，而不是 H=11。表内时间相对phase origin；嵌入immutable start时可取s=0、Ibar=I=1、phase origin=1、所有表内时刻加1、绝对cutoff=13，则P0=12<13，而upper=13仍等号失败，其他phase/lease可给充分余量，不改变本反例。

private upper恰cutoff，程序丢弃该draft，是合法 fail-closed；不能反过来把 C 定义成“已经合法 winner 才有的时长”，借此排除反例。如此定义只会把待证明的成功写入前提，产生循环。此轨迹是纸面时间分配，不是新执行结果或精确的 Python 调度复现；需要单独授权才能做实现见证。

### 影响、精确范围及候选处理（未批准）

- **计数下界本身未被推翻**：总计至少 K 个有效请求机会的单回复模型，需要 K 才能保证至少一份回复最终送达。错误是把“前 K 的回复”当成生成流中的连续完整集合，进而保证它们有一份在 H 内可用。
- N=K、同阶段没有其他应用回复、每个请求恰一回复时，所有该阶段回复均来自前 K：原计数与 H 上界可保持。当前 example_contract 的 N=K=4 未被这条反例推翻。
- 源码 `Contract` 允许 `attempts>K`；成功前主循环继续发送，服务器为线程式 HTTP，响应签名/egress 不在单一请求序列锁内。因此不能静态排除该重排；没有已实现的 generation-order 不变量可直接引用。
- 本轮**不撤销 Owner 的 A 验收记录、不改代码或 G1–G6**，也不声称有限52项回归证明已覆盖本反例。A 的条件式成功合同是否须收窄/重审，由 Owner 决定；不能继续在论文中照抄普遍 H 主张。
- 候选 A：仅在 N=K 的显式证明域使用原 H；最小研究收窄，需 Owner 批准涉及正式合同的解释/修订。
- 候选 B：保留任意 N≥K，以 `(N−1)R+C` 给保守全流上界，并重新检查 cutoff/lease；可能拒绝更多配置。只是候选证明，不是已验收合同。
- 候选 C：增加回复生成有序性/首K不被额外回复穿插等条件；必须证明或实现，不能新增无法辩护的环境假设。本轮不推荐。

## 2. 三个独立判断

| 项目 | A 数学正确性 | B 相对已有工作新颖性 | C 研究价值 |
|---|---|---|---|
| L1 K紧请求数 | **受限计数模型成立**；原一般 H 推论不成立，见§1 | 不是已核实原创；有界ARQ/BRP近邻，符号不同不是创新 | 有用设计预算；重排反例揭示组合边界，但未成新强理论 |
| L2 I/H/d/V串行组合 | 给定各阶段真正有效的 H 与事件界，归纳正确；套原L1普遍H则未闭合 | 基础串行时序组合，KNOWN/工程细化 | 精确事件与遗漏检查对工件有价值 |
| L3 strict-tail / guardability | 尾段蕴含正确；独立成功guardability仍有完整前提义务 | 实时提交/预留已有；精确合同组合不是已核实首创 | 防止把INSERT/后监测误作事前持久时限保证 |
| L4容量/唯一效果 | 抽象事务归纳正确；源码静态路径与之相容，非全程序证明 | KNOWN：串行原子事务/持久幂等 | 必要的正确性支撑，弱独立理论贡献 |
| L5知识保持 | 不可逆、真实、永久证据模型内成立；范围必须限定 | RIFL/BRP已覆盖未知结果基础，KNOWN | 防止确认失败丢失已知效果；不是新共同知识理论 |
| T_joint | **普遍实例化 UNRESOLVED**：§1已反驳其一个被引用的H前提推导；修正后可作条件组合 | ENGINEERING_INTEGRATION；未证明新的提交算法 | 合同/实现方法候选，而非强理论主贡献 |
| F_suff | 含“真实有效H”的定义可成立；原N≥K/H算术集合不能独立认证成功 | 组合充分域；必要域/最优域未建立 | 可检查保守域，不能称实际可行域或全局最优 |

PROVEN只指下述明示抽象论证；CONDITIONAL指外部界/实现映射；TESTED_ONLY只指历史运行。这里的人工独立复核不是机器证明或外部第三方认证。

## 3. L1 重新逐步审查

若**总发送 cap 恰 K**，将 K 个请求分 r+1组，每组q+1，至少r+1个送达。全部生成回复属于此集合；若无有用回复，全部均丢，违反 r。每个送达非丢失回复的 due→可用观察≤C，最大due=(K−1)R，得H。N<K时请求 `(L^q D)` 前N项只送达 floor(N/(q+1))≤r，全部回复可合法丢失；这是紧请求cap下界。q=0或r=0也成立。

q=r=1、N=3：请求L,D,L，唯一回复L，完全合法而无结果；第四次请求/回复D才保证。请求D,L,D且两回复L不是r=1合法见证。本次§1另取q=0/r=1/N>K，专门击穿时间推论。

计数紧界不等于协议整体最优：主动重复回复、编码、不同流分组、不同服务均不在模型。固定网格H的“可达”还需各最大成本可共同实现；C必须对并发/队列负载有效，实质可能是C(R,N,load)，不能固定C再任意减R。全网络聚合burst不自动推出逐negotiation/phase burst；丢包率亦不推出连续丢包界。

## 4. L2：事件预算、等号和失败发布

固定 s；`I=o0−s`；`P_i=Ibar+Σ(j≤i)H_j+Σ(j<i)d_j`。若o0≤s+Ibar、每个合法阶段u_i≤o_i+H_i、o_(i+1)≤u_i+d_i，归纳得u_i≤s+P_i。要求P_i<b_i且P_last+V<D。I=Ibar允许，u=b或publication=D不允许。

u是验证后的private upper，w是其后durable winner；w必须先于主循环消费，不承诺w<b。d包括中间winner持久化及commitPossible；V包括最后winner、terminal持久化及queue publication；不得额外再加d_last。服务器tail在C的请求路径内，同时在lease独立约束中出现，不是同一路径总时间重复相加。

失败触发要单独证明：真正需要 `F+J_fail+V_fail<D`，或以正margin给严格余量；把margin也加进严格不等式是更强充分条件。**静态映射缺口**：Schema允许deadlineSafetyMargin=0，cutoff可能恰为D−J−V；此时F=cutoff、dispatch=J、publication=V可使发布恰D。构造器的成功prefix检查不证明所有失败路径严格发布。此反例不满足前轮额外的严格失败不等式，故不是推翻明示L2，而是说明“构造器接受=完整F_suff认证”不成立。example margin=10不被此等号反例推翻；保持独立Owner待审，不自行改Schema。

还应区分公式与实际目标：如果final failure cap为有效最小项，cutoff=D−J−V−margin，即使margin>0也只得到F+J+V+margin=D，不能满足冻结T2写出的更强严格式；但margin>0时实际发布界D−margin<D仍可成立。这是证明/构造器的余量归属不一致，不是正margin本身导致非法晚发布。最小勘误应明确严格的目标事件不等式，不靠重复扣margin“证明”对齐。

如果I/最终persist永久停滞，根本不能保证按时发布；恢复后fail-closed≠deadline termination。时钟异常下没有可信时间戳，不能凭错误分支运行过就声称deadline已证明。

## 5. L3：尾段、lease锚与非循环推导

同一server boot/clock内，t+τ+ε<a+L且真实全部tail≤τ，得到durable return≤t+τ<a+L。持久效果不得晚于return；SQL执行不是持久点，commit返回/后采样是保守上界观察。已提交而后发现超时不能改成NOT_APPLIED。

令 `S=Ibar+H0+d0+H1+d1`；必要COMMIT due上界为S+(K2−1)R2——**只有相应H条件确实成立时可用**。以client下速α/server上速β转换，独立bound为：

`Bcheck=ceil((Sns+(K2−1)R2ns+jitter_c+error_c)β/α)+ceil(delivery_real_ns β/10^6)+precheck_s+error_s`。

要求Bcheck+τ+ε<L。误差是整个区间转换误差，不能把单端点精度当区间界；precheck须含验签/事务锁/全部到最终check的工作；boot标记真实、速率区间界都不是软件单调检查或签名hash证明。a因果晚于s，使start-based界保守，不需跨主机offset相减。

避免循环：先给不依赖业务成功的调度/处理时间骨架，再证明INTENT_REPLAY在lease内、firstCOMMIT guard可满足，最后才能把有效业务回复代入L1/L2。仅称“C保证有效回复”不足以消除ORDER/EXPIRED/TAIL_GUARD；§1也说明phase预算的来源本身须重审。当前代码不验证实际C/速率/fsync WCET，全程序细化UNRESOLVED。

反驳必要性：I=1000在reserve之前，reserve后到commit工作10、tail10、lease100，真实lease可充足但start-based检查拒绝；故F_suff不是必要域。尾段例t80/expiry100/τ10/ε1、真实tail25是**PREMISE_VIOLATION**，不推翻条件尾段蕴含。

## 6. L4/L5与源码细化

资源归纳：U为RESERVED+CONFIRMED；准入x≤max(0,Q−U)，Q≤P；commit转状态不增U，expiry/boot只减tentative；得事务边界U≤P。Q下降至U以下不违P。同key不可变receipt/原子效果保证一次首commit，NOT_APPLIED永久禁止apply。新key、side writer、DB rollback或假签名不在该证明。confirmed没有本轮release生命周期，持续成功服务需额外准入条件；不能推出无限吞吐或任务执行完成。

知识采用永久不可逆效果E的可能集合S；真COMMITTED令S={1}，永久NOT_APPLIED令S={0}；timeout不缩小集合。临时“尚未发commit”不是永久{0}。第二同值真实receipt不再增加效果事实；confirmationComplete是独立政策。terminal后晚证据只供离线，不能声称在线吸收所有有效回执。请求丢失/已commit但回复丢失的不可区分前缀成立；无限无回复不能同时满足有限K/C/live全部成功条件。

| 精确冻结来源 | 本次静态观察 / 不能外推 |
|---|---|
| initiator.py:60 worker；85–90 receipt persist | 已知效果先存，再竞争winner；terminal后路径先返回，因此知识命题仅覆盖已纳入状态的证据 |
| initiator.py:96–125 | private draft→upper严格检查→persist→self.winners；ClockError sticky fault；未发现本次反例涉及ghost winner |
| initiator.py:152–200 | immutable start、I、write-ahead、N个非退役retry；没有N=K限制，§1适用范围不能被源码排除 |
| authority.py:84–148 | 串行BEGIN IMMEDIATE；receipt先于expiry重放；首次commit须intent_replayed；效果/receipt同事务 |
| authority.py:105起 / endpoint.py:20起 | authority业务串行不等于response生成顺序；handler并发、response签名/发送在process外 |
| authority.py:94–103 / events.py:11–19 | tail后监测保留效果；时钟只校验range/nondecreasing，不验证速率/boot真伪或hard bound |
| contracts.py:75–108 / contracts.schema.json:$defs.timing | N≥K与原H；margin可零；算术接纳不是全部前提的独立认证 |

本次未建立冲突权威决定、资源超售或两个不一致COMMITTED的合法反例；**不等于已证明此类反例不存在**。异常IO/trace失败、数据库commit歧义/进程退出需全路径细化，历史样本仍仅TESTED_ONLY。

## 7. 实现/证明差距与 Owner 处置

1. 高优先：§1的额外attempt/生成重排活性反例；正式合同H范围须Owner决定，论文不能继续引用普遍充分域。
2. 中优先：零margin失败发布等号；冻结样例不受影响，但通用配置认证不能扩大。
3. 研究义务：无循环guardability、负载相关C、区间误差解释、publication事件对应与Π模拟。不能以52项PASS替代。
4. B义务：实际clock/store/scheduler/loss界和断电/介质域，不能靠新增引理填补。

理论判断：基础引理正确部分可作为系统方法论文支撑；当前**没有可推荐P2的非平凡新最优性/必要性结果**。新反例增强边界分析价值，但不能凭发现自身证明缺陷就宣称新基础理论。已验收源码保持冻结；若Owner要求修订合同/验证该轨迹，须另行授权。

## 8. 来源与审计身份

前轮证明：[JOINT-THEOREM-AND-PROOF.md](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-paper-theory-research-20261009/JOINT-THEOREM-AND-PROOF.md)。
冻结源码：[source](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONTRACT.md)及同目录CONDITIONAL-PROOF.md、contracts.py、initiator.py、authority.py、endpoint.py、events.py、contracts.schema.json。
sourceSnapshotId=sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d；runArtifactId=sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6；archiveId=sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79。沿既有Owner验收身份，未重建旧archive；HEAD=null。

理论近邻与可核查来源集中于同目录NOVELTY-FINAL-AUDIT.md。本文的反例/归纳为本轮人工推导，未冒称既有运行结果。
