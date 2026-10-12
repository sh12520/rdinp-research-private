# 统一候选合同 / 仅供审批，不修改当前协议

本稿依赖DECISION-REGISTER推荐组合，不是已冻结MUST。这里的“必须”只描述拟议验收条件；无线上枚举或正式Schema已变更。

## 1. 身份与事件

NegotiationKey=(protocolRevision,authorityId,initiatorId,negotiationId,intentId)。phase绑定固定计划和不可变业务内容。双方需保存对应完整签名请求的逻辑JCS hash与独立raw wire hash；raw重发只允许已缓存原bytes。新attempt必须新messageId/nonce，不滑动任何deadline。SQLite现有逻辑身份约束保留；新增wire绑定只能在后续获准实现。

客户端事件：SEND_SCHEDULED、SEND_ACTUAL、RECEIVE、VERIFY_DONE、PHASE_WINNER_LATCH、TERMINAL_PERSISTED、TERMINAL_PUBLISHED、TIMEOUT_DUE、TIMEOUT_DISPATCH。服务器另记INGRESS、AUTHORIZED、LEASE_ANCHOR、FINAL_COMMIT_CHECK、DURABLE_COMMIT_RETURN、RESPONSE_EGRESS、RELEASE_DONE。每条事件含role/boot/clockId/unit/phase/attempt/rawSHA及operation-local ordinal；服务器事件不能直接减客户端事件。完成trace新代际用latch，不改旧completedAtMs。

## 2. 客户端候选算法（伪代码，不可执行）

~~~text
start only after fixed plan/profile/trust/timing-contract verification
persist negotiation identity, immutable deadlines and state
for each required phase:
    deadline = min(stage_absolute_deadline, final_publication_reserve_cutoff)
    retry timer schedules next request, does NOT retire earlier sent attempts
    before COMMIT first possible egress:
        persist commitPossible=true and immutable commit key/request context
    send each attempt at most once under the registered logical-send budget
    on response:
        parse/schema/route/authority/signature/request-binding/semantic checks
        in one operation serializer:
            sample monotonic; if now >= deadline or winner exists: no new winner
            else latch the fully verified candidate and unique ordinal
    on phase failure / overall failure trigger:
        same serializer chooses one immutable local result
        conflicting authoritative evidence OR COMMIT possibly sent
            => RECOVERY_REQUIRED; otherwise assumption failure
        preserve effect knowledge separately from confirmation completeness
    publish only after persistent local result; publish cost has separate budget
    transition only on the required two consistent decisions/receipts
~~~

不在网络I/O或慢验签期间持有winner锁。valid候选验签完成后、锁前再发生deadline越界仍失败。较早response晚验签不抢占已经有效锁存winner。未知/HTTP错误不会构造权威拒绝。客户端crash恢复只恢复同键/证据或UNKNOWN，不重新计时继续正常阶段。阶段success latch与最终业务terminal是两个不同对象。

## 3. 响应方候选算法

~~~text
strict bounded parse, route and pinned configuration verification
cryptographic authentication + authorization + timing-contract recomputation
BEGIN IMMEDIATE (single authority, logical quota only)
    identify immutable business request and request-attempt history
    reject altered same-attempt signed object OR raw wire bytes
    replay existing stable authoritative body if its state permits
    enforce persisted processed-phase prerequisites for FIRST state transitions
    INTENT_REPLAY cannot create a missing decision
    COMMIT_INITIAL requires prior handled INTENT_REPLAY
    COMMIT_REPLAY cannot apply a first commit; it reads a prior outcome
    allow stable historical INITIAL/replay responses without new resource effects
    else atomically decide reject/reserve or commit exact existing reservation
    immediately before first commit transition:
        sample server monotonic/boot; require check + T_tail + epsilon < expiry
    persist decision/receipt/effect journal AND attempt/nonce/wire identity
COMMIT transaction; if status unknown: no manufactured NOT_APPLIED
sign an attempt-correlated response using persisted body/context
exactly one logical response per admitted arrival; no silent dedup
~~~

若签名/egress失败，持久效果不能回滚冒充未生效；客户端可能UNKNOWN。“每有效到达恰一响应”是存活/受界执行且可完成egress下的活性条件，不能在进程崩溃或签名失败时无条件兑现。过期problem不能当作T1所需可推进阶段的业务响应；lease覆盖必须保证有界成功分支不会依赖它。若源假设T_tail不成立，严格expiry性质不成立，但逻辑容量和至多一次仍须成立。cleanup只能把RESERVED→EXPIRED，不能动CONFIRMED。启动boot变化须在准入前原子失效tentative；持久commit不失效。无旁路更新/不可信DB、进程永久停机、外部控制器不在本安全模型内。

阶段前置条件只证明服务器处理过前置消息，不证明客户端收到它。此新候选不得追认旧ledger库或历史运行已经强制该规则。

效果知识与协议完成分开：首个真实、正确绑定的成功回执已证明权威提交，丢失第二回执只使确认未完成；不得把这类RECOVERY_REQUIRED写成“未提交”或“无任何效果证据”。没有成功/永久未应用的权威证据且COMMIT可能送出才是效果UNKNOWN。冲突证据触发隔离，不任选一份继续；所有原始回执保留。

## 4. 时间与消息预算

令C_latch_i覆盖计划发送→实际发出抖动→服务器处理/持久化/签名→传输→客户端verify+latch；否则拆为E_send+N_req+P_server+N_res+V_client+L_client。包含项不能重复计，不能漏timer dispatch。R仅安排发送，attempt eligibility截至phase deadline。

K_i=(Bq_i+1)(Br_i+1)，H_i=(K_i-1)R_i+C_latch_i。
H_i < phase deadline duration；总体ΣH+ΣΔ+V_success < T_success。
失败trigger F相对总deadline另满足F+J_fail+V_fail+epsilon<T_final；缺少有限J_fail则只能说“调度恢复时停止”，不能说“截止前发布”。不冻结数值。

2ΣA只计注册无复制profile的应用请求+响应消息。不覆盖TCP segment/retransmission、HTTP控制、IP分片、抓包行数或网络制造重复。若承载允许duplicate factor d，原消息界必须改写且loss作用域重新定义；本轮推荐不作该扩展。

## 5. timingContractDigest 前像草案

提议新domain ASCII("RDINP-A-TIMING-CONTRACT-DRAFT-1") || 0x00，后接integer-only JCS(P)，lowerhex SHA-256。不是现有0.5前像；批准后必须分版，禁止复用新domain伪装旧消息。

P恰含：protocolRevision、contractKind、phasePlanRawSha256、policyProfileDigest、timeUnit、successRejectPublishBudget、successCommitPublishBudget、failureDispatchBudget、failurePublishBudget、deadlineSafetyMargin。

policyProfileDigest引用闭合、独立的策略文档/对象，完整定义：RTO非退役、R2+L2事件范围、计时成本分解、logical message预算/no-dup作用域、单SQLite权威、strict-tail的T_tail/epsilon、lease/cleanup J/X以及时钟rate/boot条件。这些值若为参数则在精确policy bytes中逐项绑定；不能引用未固定的外部URL。闭合对象整数且派生值不越safe integer；单位显式。它不是“verified=true”证书。

依赖DAG：独立policy bytes → policy digest；独立plan bytes → plan digest；二者→timing P/digest；timing digest→INTENT body→签名请求→响应关联。policy/plan不得反含timing digest；release envelope最后绑定源码/信任配置/审批，不作为前向digest的自引用输入。Profile与plan若重复参数必须逐字段相等，拒绝不一致。

最小实现可把策略细节放Profile而不扩展主消息字段，但这仍需要审批、Profile schema及双端验证。旧timing-B候选提供思路，不足以认证新G1/G5语义。

## 6. 明确不承诺

本稿不保证共识、Byzantine authority安全、任意分区共同拒绝、实际CPU/带宽效果、在线关闭UNKNOWN、无界停机按期清理、真实hard bounds或生产PKI。两次相符回执是当前指定确认过程，不证明双方都知道对方已知道；服务端在COMMIT_INITIAL持久后可能早于客户端完成。

## 7. 前像字段的精确类型与策略闭合（候选语法）

P不含自由扩展字段。protocolRevision="RDINP-A-DRAFT-1"；contractKind="CONDITIONAL_BILATERAL_LOGICAL_AUTHORITY"；phasePlanRawSha256/policyProfileDigest为64个小写hex；timeUnit="MILLISECONDS"；其余五个budget/margin为0..9007199254740991整数、不是bool/float。成功publish预算允许0仅表示声明零开销，不能从示例推定实际可实现；所有派生和/乘/单位转换也须safe，否则拒绝合同。字符串/对象排序按项目integer/scalar-Unicode JCS定义，不使用json.dumps冒充一般JCS。

policyProfileDigest=lowerhex SHA256(ASCII("RDINP-A-POLICY-DRAFT-1") || 0x00 || JCS(policy))；policy恰含revision、clientRules、resourceRules、clockRules、transportRules。各子对象亦闭合：

~~~text
revision = "RDINP-A-DRAFT-1"
clientRules = {
  attemptLifetime: "UNTIL_PHASE_CUTOFF",
  completionEvent: "VERIFIED_PHASE_WINNER_LATCH",
  deadlineEquality: "FAIL_CLOSED",
  commitPossibleWriteAhead: true,
  onlineUnknownClosurePromised: false,
  firstEffectPhasePrerequisites: true
}
resourceRules = {
  authorityKind: "SQLITE_LOGICAL_QUOTA",
  leaseEvent: "DURABLE_COMMIT_RETURN",
  commitTailBudgetNs: UIntSafe, commitTailMarginNs: UIntSafe,
  cleanupDispatchBudgetMs: UIntSafe, cleanupCompletionBudgetMs: UIntSafe
}
clockRules = {
  clientUnit: "NANOSECONDS", serverUnit: "NANOSECONDS",
  bootBound: true, requireNondecreasing: true,
  maxTimestampNs: 9007199254740991,
  clientRateLowerPpm: PositiveSafe, serverRateUpperPpm: PositiveSafe,
  clientObservationErrorNs: UIntSafe, serverObservationErrorNs: UIntSafe
}
transportRules = {
  binding: "HTTP_JSON_ES256_DETACHED_JWS",
  messageAccounting: "LOGICAL_ENDPOINT_SENDS",
  applicationDuplicationInGuarantee: "NONE",
  transparentApplicationRetries: false, redirectsAllowed: false,
  sameAttemptRawIdentityRequired: true,
  admittedArrivalReplyPolicy: "ONE_CORRELATED_REPLY_UNDER_LIVE_BOUNDED_EXECUTION"
}
~~~

UIntSafe与PositiveSafe分别为闭区间[0,MAX]、[1,MAX]整数。rate字段是每百万真实时间单位的clock单位，用有理数进行保守ceil换算；任何实际硬界来源须单独资格，不允许以字段存在认证真实速率。证明如不使用跨clock速率引理，仍需选择并绑定另一时间模式，不能默用未知rate。J+X<=plan.G和lease可准入条件须跨字段检查，精确向上取整不减小预算。当前未选择任何参数值。

这是无歧义候选字节语法，不是实际生产Schema/新运行向量。本轮不计算新协议测试结果或冒称双方已签署。旧timing-B前像继续独立保留。

## 8. nonce / trust 与活性兼容义务

静态A信任配置必须固定role/kid/authority/revision及有效运行范围。合法同attempt且相同raw/JCS的重放，不能被一般“nonce已出现即丢弃”策略吞掉；它应读既存语义体并关联回复。不同attempt/业务键复用nonce仍拒绝。nonce/操作墓碑不得在本版保证期内清掉后重用；最小A建议不实现自动pruning/热换钥。createdAt只作签名/审计字段，不暗中当可信跨主机截止；若新增签名时效窗口，必须覆盖所有声称有效attempt/重放，否则T1前提失效。安全配置变更中断运行时只承诺安全本地终止，不保证原liveness。
