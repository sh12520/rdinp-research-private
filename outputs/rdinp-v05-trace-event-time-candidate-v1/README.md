# V0.5 所选事件与 trace 时间线候选 v1

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。承接[事件索引 loss](../rdinp-v05-indexed-flow-loss-candidate-v1/README.md)和[独立 Node loss 对照](../rdinp-v05-indexed-loss-node-candidate-v1/README.md)。本版新增 Python 本地时间线组合；没有修改线上消息、终态枚举、生产 Schema 或既有接口。

## 输入与连接

`audit_trace_event_time_bytes(plan_raw, flow_raw, loss_raw, trace_raw, timeline_raw, expected_plan_sha256, expected_flow_sha256, expected_loss_sha256, expected_trace_sha256, expected_timeline_sha256)`：十参数必需，五个原始 bytes 与五个外部 SHA。固定既有候选 plan generation。分别限制 16/64/1/16/1 MiB，仅解析防护，不是 MTU/WCET。

timeline 为闭合 UTF-8 JSON，拒绝重复键、非有限数、附加/缺失字段。根对象恰有九字段：recordVersion（RDINP-V05-TRACE-EVENT-TIME-V1-CANDIDATE）、qualificationStatus、sourcePhasePlanSha256、negotiationFlowSha256、indexedLossRecordSha256、traceSha256、timingDomain（SHARED_MONOTONIC_CANDIDATE）、clockOriginId（1–128 字符的调用者标签）、phases。各来源摘要必须与外部原始 bytes 相同，clockOriginId **不是时钟来源真实性证明**。

每个 phase 行恰有 phaseId、requestSendAtMs、arrivalAtMs、responseSendAtMs、responseReceiveAtMs；四个数组分别按既有 initiatorEgress、arrivalResponseMappings、responderEgress、responderEgress 索引等长连接。时间为 0..2^53−1 严格整数；bool/float 不接受。仅 responseReceiveAtMs 可以 null，且恰在对应 loss 位为 true 时必须 null。

真正调用原 indexed-flow-loss 审计，再从确切 selectedArrivalIndex 取 request/response bytes、从 initiatorEgress 取全部原请求 bytes，调用旧 `audit_trace_transcript_attempt_histories_bytes`，连接阶段身份、摘要、类型、数据报数、重放和跨阶段身份。不是根据摘要重造消息。

随后检查提供的请求/响应**发送索引**时间非降序，请求发送在 trace 的 [phase start, completed] 内。arrival 行仅按身份索引连接，是否按时刻排序另行报告，不擅自要求行顺序等于发生顺序。逐个响应检查 request send ≤ arrival ≤ response send ≤ response receive（若送达）；相等 tick 仅表示算术非逆序，**没有证明同 tick 的运行时先后关系**。

所选确切响应发送的 receiveAtMs 必须等于 trace.completedAtMs，且严格早于 phase start + phaseDeadlineMs。旧 trace 原有阶段、transition、拒绝/总体 deadline 和声明资源效果检查保持不变。未选中的响应允许在阶段完成或截止时间后送达，以保留晚到证据；这不授权它改变资源或已锁定终态。

## 记录有效不等于假设成立

`traceEventTimeAuditValid=true` 只表示这些提供的记录连接与因果算术自洽，**不是协议及时成功或跨端终态知识**。

- `candidateRequestRetryCadenceHeldInGivenTimeline`：实际提供的请求发送索引是否恰为 start+i×R。i 是原请求数据报发送序号，不是 messageAttempt。采用既有 trace/history 对实际数据报计数的合同，仅报告匹配，不据此冻结同 attempt 复制为合法定时器行为。
- `candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline`：对每个报告送达的响应，用其原 request egress 索引计算 receive−request send 是否 ≤ 既有 C。报告丢弃的响应该值为 null，不能推断它潜在交换时延。无方向 D 参数，未擅自拆分 C 为上下行硬界。
- request/response loss 界状态直接保留旧有限 loss 结果。超 C、非 R 节奏或未选中晚到都可以形成**有效但不满足候选假设的观测**。
- 早于所选响应的其他送达事件单独列出；并不证明所选为“第一份可接受响应”，不实现端点 latch。D11 晚到/终态语义仍需决定，`firstEligibleResponseSelectedVerified=false`。

`sharedClockProvenanceVerified=false`，以及其余 capture、收发、验签、时限、资源、网络界、冻结/运行许可等，共 21 资格字段一律 false。trace.resourceEffects 只作为 callerDeclaredResourceEffectsOnly 输出，尚未连接真实或本地 SQLite 资源日志。新接口不支持 pending COMMIT / RECOVERY_REQUIRED 的时间线组合；旧接口完整保留，不据此缩小最终目标。

## 实际证据与限制

[新单元运行](local-run-v1-20261008.json)：7 unit / 4.034588 s / exit 0，failure/error/skip 均 0；51 输入记录，11 接受、40 拒绝（含 3 项私有依赖读入漂移）。275 来源 pins 前后相同；35 实际旧 indexed-loss、36 实际旧 trace/history 调用的完整 bytes 与输出保存。没有旧套件或实验重跑。

覆盖两/四阶段、同 attempt 多次提供的发送、初始请求两丢包、响应重排、送达/丢弃 null、因果逆序/发送时序、严格时间类型、闭合形状、外部来源 SHA、阶段/总体 deadline 等号、transition、阶段计数/摘要及声明资源效果负例。

反例实际旧 trace/history 返回 valid=true，但新所选 response receive 与完成时刻相差 1 ms，故新组合拒绝；旧合同本来没有逐条事件时刻，不能误报为旧函数违反自身合同。另保存 71 ms > C70、非 R50 节奏、未选中 500 ms 晚到、早于所选的送达等有限观测，均未改成真实网络结论。重排的旧响应等待较久，已有两条完整分支同时呈现有效记录但 C 不成立，不隐藏此点。

复核只重新计算保存的本地候选 bytes 与原 helper 输出、检查 7 历史报告和来源哈希；没有 Node 新时间线实现对照、真实捕获、跨时钟换算/不确定度、运行时顺序、SQLite 资源连接或条件式全协商证明。下一步先做独立跨运行时的时间线连接，并将资源日志与相同原始消息/所选事件身份无损连接。D/Rmax/C 与 lease 尾部安全裕量仍需证据，不能冻结合成数字。

D7 新操作域登记桥接继续停在负责人决定分支；D1–D11 尚待关闭，D7 v2/v3 是候选，不称获批冻结。V0.4 勘误和旧快照保留。无远端、正式实验、部署、sudo/namespace；完整目标未完成。
