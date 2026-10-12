# D7 指标证据与完整四阶段证明：边界对照 v1

2026-10-08。候选研究记录；`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
不是新 Profile、新线上枚举或负责人选择。
[机器可复算审计](audit_proof_bridge_v1.py)从 16 份固定源 bytes 取得
[算术/结构结果](proof-bridge-audit-v1-20261008.json)。

## 两套现有合同不能互换

| 项目 | D7 单操作合成 Profile | V0.5 四阶段合成计划 |
| --- | --- | --- |
| 起点 | 首次 sendtoReturnMonoNs | 计划阶段起点；发送抖动须在 C 或独立预算内 |
| 例子间隔 | RTO 80 ms | 每阶段 R 50 ms |
| 单操作/阶段预算 | A=9；deadline offset 720 ms | 每阶段 A=9；G=470 ms；deadline 480 ms |
| 响应指标 | matched send return→semanticDecision | 从计划发送到经验证裁决的完整 C=70 ms |
| 严格余量 | 8D+Rmax<RTO；D=0.1 ms，Rmax=70 ms，余量 9.2 ms | 拒绝/提交按 deadline 分配 970/1950 ms；另声明 V=10 ms，余量 20/40 ms |
| 完整终态 | 单操作 semantic 指标；并未证明 atomic latch | 两次稳定决定/回执、持久资源效果、总截止前发布 |

这是两套**不同的现有合成合同**，不是报告内部算术冲突。
不能将 80 ms 替成 50 ms 或将 720 ms 替成 480 ms，
也不能把 send-return 起点换成 scheduled-send 后仍保留原证据。
不能直接认定 Rmax=C：计时锚点、消息关联、安全处理、发送调度和资源事务边界不同。
所有数值仅是已有 examples；没有产生或冻结真实硬界。

四阶段实际源例中：响应守卫拒绝 950 ms、提交 1910 ms，
按 deadline 更保守分配 970/1950 ms；声明 V_R=V_C=10 ms 后严格余量 20/40 ms。
资源 lease=2100 ms、release budget=50 ms，均仍 OPEN；
lease 晚于客户端截止不能独立证明跨端可用租期或准时清理。
请求/响应预算为拒绝 36、提交 72 个数据报，仅在实际发送/响应和分片前提下成立。

## 已有局部证据与缺少的完整证明

1. **B1 来源/阶段连接。** [D7 raw Schema](../rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json)
   必填 42 字段，但不要求 V0.5 phaseId/negotiationId/签名原对象。
   [block](../rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json)
   的 11 项 sourceBindings 固定 D7 schedule/registry/plan/raw/profile/inventory/预注册来源，
   sourcePlanSha256 **不是** V0.5 phase plan。
   下一候选必须显式连接同一四阶段计划、已签名对象精确 bytes、逐发送 raw 和协商身份；
   不能只在外层添标签后就称 execution authenticated。
2. **B2 时间组合。** [四阶段证明稿](../rdinp-v05-four-stage-conditional-proof-v1-20260925.md)
   要求每阶段完整 C、转换 Δ、最后发布 V 和严格 deadline。
   [phase 算术](../6g-rdinp-v0.5-reliability-candidate/negotiation_phase_plan.py)及
   [发布 sidecar](../6g-rdinp-v0.5-reliability-candidate/terminal_publication_budget.py)
   只核对声明；D7 单操作不提供这些成本来源或跨端时钟换算。
   新合同须防止漏计/重复计成本，不能用有限观测最大值证明硬界。
3. **B3 活性/开销。** 每个合法到达请求恰产生及时、可关联响应，且丢包界作用于
   同 operation/phase 的实际请求与响应发送流；同 attempt 额外发送照计数据报。
   D7 配齐 payload record set 不证明 capture 完整、故障方向/执行或逐到达响应。
   V0.4 Day60 单方向初始丢包不能补此缺口。
4. **B4 稳定决定与 latch。** [状态机](../6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-STATE-MACHINE.md)
   两次决定/回执必须身份和稳定内容一致。
   当前 D7 晚 terminal 仍可 semantic PASS 的负例说明单操作指标不等同终态发布。
   R2+L2 及 D11 仍待决，不能以两个实现字节一致绕过唯一 atomic winner。
5. **B5 资源可行性。** [账本合同](../6g-rdinp-v0.5-reliability-candidate/RESOURCE-LEDGER-CONTRACT.md)
   依赖唯一权威、串行化持久事务、epoch/fencing、至多一次效果和外部控制器线性化。
   [签名/轨迹/资源交集 v2](../6g-rdinp-v0.5-reliability-candidate/cross_runtime_signed_trace_resource_v2.py)
   对 known/recovery/timeout 保留不同边界；回恢复/超时 resource=None 不等于资源释放。
   D7 metrics 和 signature/资源路径尚未形成同一来源链；不能从 timing PASS 推出资源可行。
6. **B6 预约与释放。** 服务端保守 lease anchor、真实 COMMIT 线性化、
   expiry→cleanup 开始 J 与完成 X，必须有 J+X<=G；停机不受界则无有限释放保障。
   对已提交资源另有生命周期。D7 clock 字符串身份/顺序不证明这些成本或时间换算。
7. **B7 科学/负责人。** 七字段分母和 full bytes 对照已可验证；
   faultStratumId/independentBlockId 是登记声明，不是实际故障或独立性证书。
   D-only/Rmax-only 能保留各自 key，不等于已选择联合/分离统计 claim。
   D1–D11、真实 D/Rmax 与正式双主机资格仍不成立。
8. **B8 多方。** 多个独立双边协商共享单一资源权威，
   不等于三个以上智能体对同一个意图的原子共同终态。
   本轮没有收窄最终目标，仍保留该扩展/范围选择义务。

机器审计 valid 仅表示这些固定源例的算术、结构缺口和 source pins 自洽。
protocolProofComplete/fullProtocolQualified/parametersFrozen 固定 false；
上述八项不是新增 D 编号，也没有关闭任何 D1–D11。
下一步优先 B1 的隔离版本化来源合同与负例；涉及线上状态/时间端点选择时停止该分支。
