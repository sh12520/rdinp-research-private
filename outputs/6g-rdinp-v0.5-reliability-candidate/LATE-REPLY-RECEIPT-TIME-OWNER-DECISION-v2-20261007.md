# 收件、语义裁决与原子锁存：截止合同待决卡 v2

2026-10-07。评审提案；`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
保留 [v1 两事件提案](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v1-20261007.md)
及其有限检查，不改历史证据或当前测试源码。v2 取代 v1 的**推荐范围**，
不是负责人批准。

## 补充发现与推荐修正

进一步比对 [D11 登记表](../rdinp-v3b0-freeze-decision-register-v1-20260924.md)
§D11 和当前 B+L2+S1 候选：完成语义裁决与实际原子锁存不是同一事件。
已有登记表明确 L1 按 semantic decision、L2 按 terminal latch；L2 要求
锁存严格早于适用的 attempt cutoff 与 immutable operation deadline。
这仍为 OPEN；不把登记表的建议视为冻结，不重跑历史交错模型。

因此 v1 推荐的“验证/语义裁决严格早于截止”是必要的资格前提，但不足以
单独决定操作 winner。v1 表格已声明它仅有资格进入成功裁决、不自动成功；
v2 进一步明确必须同时选择并记录 latch 的期限和线性化点，避免 semantic
及时而 latch 恰好等于截止仍被接受。

为避免与 D11 的 A/B/C（attempt 生命周期策略）重名，收件提案改称
R1=ingress、R2=验证/语义裁决完成、R3=暂不扩展晚回复子集。
**推荐 R2+L2 的下一版候选**：完整验证/语义裁决先发生，唯一原子阶段
winner latch 严格早于该阶段 operation deadline；若同时选择 D11 的
attempt 退役策略，则还严格早于该 attempt cutoff。后续整体协商终态持久
发布必须满足独立总截止/V_R/V_C 合同，不能把 stage latch 代替最终发布。

该建议不自动选择 D11 的 RTO 策略 B、服务器存储 S1、统计 Rmax 起止点、
资源清理或恢复消息。不能用“R2 的 B”这一简称推断整个 B+L2+S1 已批准。

## 三事件反例

[新有限检查](late-reply-receipt-time-boundary-probe-v2-20261007.json)枚举
`0 <= ingress <= verified <= latch <= 4`，toy deadline=2，共 35 个次序。
ingress 早于截止 25 个、verified 早于截止 13 个、latch 早于截止 4 个；
verified 与 latch 判定不同的 9 个，最小边界反例为 0/1/2：
verified=1<2，但 latch=2 不严格早于截止。Python/Node 独立计数一致。
一般关系为 `latch < deadline => verified < deadline => ingress < deadline`，
逆关系不成立。枚举数量不是概率、独立样本或真实主机调度硬界。

## 最小合同的新增必要项

在 v1 sidecar 建议上明确三个不同事件，以及 phase-winner latch 和整体
negotiation-terminal publication 的区别。锁存需在同一串行临界区读取本机
monotonic 并分配唯一 operation-local ordinal；多个响应竞争时最多一个
winner，later reply 不重写 winner、原始响应或本机终态。
客户端自报锁已持有、ordinal 唯一或 source timestamp 精确，不等于证明。

拟议新版 `completedAtMs` 与 latch 的对应语义需要负责人明确并同版本
更新；当前 trace 没有 latch 字段，不通过重命名或回填旧字段制造证据。
计划 deadline 与 attempt cutoff 的边界、时钟精度/误差区间、重启身份、
事件来源/完整性与 durable publication 都分别保留 OPEN。
原始晚收件不是物理 drop，签名创建时间不是客户端时钟桥，成功资源效果
或真实及时性不能由该三事件算术推出。

## 负责人所需决定和停止边界

请明确是否选择 R2+L2，以及 phase deadline 使用 stage-winner latch、整体
终态发布仍使用独立总截止的范围。若采用 L1，则须版本化其相对总截止、
发布预算和竞争响应处理，而非假设与 L2 等价。
在明确选择前，此分支停止在评审提案，不实现新 online 接受域、wire
Schema/枚举、超时终态或资源回滚。不将上一问题中仅说“确认 B”解释为
已经批准 L2 或整个 D11；确认需引用 R2+L2 的明确范围。

513 项完整回归仍是原 session 66259/PID 95076；本卡与算术检查不增加
该 unittest 数目，也不改变其已启动源快照。真实 D/Rmax、D1–D11、
D7 实际执行器身份链及跨主机资格仍未关闭。
