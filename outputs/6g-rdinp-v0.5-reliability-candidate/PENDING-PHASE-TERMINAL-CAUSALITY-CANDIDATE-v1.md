# V0.5 未完成阶段的终态时间因果性：本地候选补正 v1

日期：2026-09-28。状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。此补正仅修改隔离候选轨迹审计器与测试；不修改线上消息、Schema、枚举、原始证据或已归档报告。

## 发现

`negotiation_terminal_trace.py` 原已要求完成阶段的 `terminalAtMs >= completedAtMs`，却未要求未完成阶段的 `terminalAtMs >= startMs`。于是一个 `RECOVERY_REQUIRED` 轨迹可声称已发送待决 COMMIT，同时把终态时间写在该 COMMIT 阶段开始前。例如在现有合成计划中，`COMMIT_INITIAL.startMs=958`、`terminalAtMs=957`，或 `COMMIT_REPLAY.startMs=1437`、`terminalAtMs=1436`；其余相邻转换和整体截止仍满足原校验。此前两种前缀的新增负例均意外得到空错误列表。

这不是时钟硬界或消息送达证明，但即使在调用方手填、同一共享时钟坐标的合成轨迹内，也不能允许终态先于其所描述的未完成阶段。否则跨产物绑定会把不可能的事件顺序误标为本地一致。

## 最小补正及边界

现在当最后阶段 `completedAtMs=null` 时，审计器要求 `terminalAtMs >= startMs`，否则返回 `terminal timestamp precedes incomplete phase start`。基础轨迹和经 `audit_complete_trace_transcript_bytes` 绑定的真实候选消息字节均加了 `COMMIT_INITIAL`、`COMMIT_REPLAY` 负例；原先的合法待决 COMMIT 轨迹仍通过。

本规则只检查提供轨迹的内部因果顺序。`startMs` 和 `terminalAtMs` 均由调用方提供，未与可信单调钟、实际发包、验签或资源控制器独立绑定；相等时仅表示轨迹未违反这项最弱顺序，不证明请求已在该时刻发出，也不放宽原截止或恢复语义。

## 本地验证

修复前运行新基础负例：两个子情况均失败，审计器对两者返回 `errors=[]`。修复后在本候选目录执行：

- `D:\Anaconda3\python.exe -B -m unittest -q tests.test_negotiation_terminal_trace tests.test_negotiation_trace_transcript`：33/33，通过。
- `D:\Anaconda3\python.exe -B -m unittest discover -s tests -q`：176/176，通过。

精确文件摘要和资格标志见[版本化测试记录](pending-phase-terminal-causality-test-report-v1-20260928.json)。`fullProtocolQualified=false`；负责人 D1–D11、实际 D/Rmax 与跨主机资格仍开放。
