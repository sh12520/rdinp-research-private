# V0.5 重试发送槽位与终态时间因果性：本地候选补正 v1

日期：2026-09-28。状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。仅修订隔离候选轨迹审计与测试；线上消息、生产 Schema/枚举、端点和旧证据不变。

## 反例与最小约束

[四阶段条件式证明稿](../rdinp-v05-four-stage-conditional-proof-v1-20260925.md)按阶段从 `s_i` 起在 `s_i+kR_i` 计划发送第 `k+1` 条**实际请求数据报**，并据此使用 `G_i=(A_i-1)R_i+C_i`。同一 `messageAttempt` 的额外实际发送也占一次计划槽和消息预算。原轨迹审计只要求完成时刻在阶段起点之后、严格早于阶段截止；因此现有合成 COMMIT_REPLAY 可写 `startMs=1437`、`requestAttemptsSent=9`、`completedAtMs=1836`，虽然第 9 个 `R=50 ms` 槽位在 1837。新增负例在补正前获得 `errors=[]`，显示这种不可能顺序被错误接受。未完成 COMMIT 也不能在声称已发第 9 条之前报告本机终态。

候选审计现计算 `earliestLastSendMs = startMs + (requestAttemptsSent-1)×retryIntervalMs`，并保持跨运行时安全整数门禁：

- 完成阶段须有 `completedAtMs >= earliestLastSendMs`；
- 未完成的最后阶段须有 `terminalAtMs >= earliestLastSendMs`。

这仅是**证明稿固定节奏模型**中的必要因果下界，不声称恰按槽位发包，也不检查响应处理的完整 `C_i`。若未来生产 Profile 允许比标称槽位更早发送或把本机抖动另行计入，必须经负责人决定并重算 `R/C/G` 与数据报预算；不能沿用此固定节奏结论。现有手填 `startMs`、`requestAttemptsSent`、`completedAtMs`、`terminalAtMs` 不具可信钟或抓包来源，因而不能把本地通过推为真实 deadline、D/Rmax 或无线资格。

## 本地验证

在 V0.5 候选目录运行：

- `D:\Anaconda3\python.exe -B -m unittest -q tests.test_negotiation_terminal_trace tests.test_negotiation_trace_transcript`：35/35，通过。
- `D:\Anaconda3\python.exe -B -m unittest discover -s tests -q`：194/194，通过。

正例仍接受既有合法轨迹；负例覆盖完成 COMMIT_REPLAY 提前于第 9 次发送、待决 COMMIT 在第 9 次发送前终止，以及两者穿过跨消息/请求历史审计时必须失败。精确文件摘要、测试范围和资格限制见[版本化测试记录](retry-send-slot-causality-test-report-v1-20260928.json)。D1–D11、尤其操作时间端点/调度假设，以及真实运行域硬界继续开放。
