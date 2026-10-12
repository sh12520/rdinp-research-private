# V0.5 已知终态的轨迹—账本同源对账候选 v1

日期：2026-09-28。状态：`LOCAL_REVIEW_CANDIDATE / SYNTHETIC_ONLY`；非生产 Schema、线上消息枚举或正式资格变更。

## 缺口与最小本地补丁

`negotiation_terminal_trace.py` 只检查 `resourceEffects` 与终态的形状一致性；四个计数可由轨迹作者手填。`resource_ledger.py` 会持久化协商行、选中请求尝试、资源效果审计事件以及决策/回执正文，但原来的轨迹审计不会读取这些记录。于是一个形式上有效的 `RESOURCE_COMMITTED` 轨迹，单独看不能证明所声称的 reserve/commit 在参考账本中出现过。

新增 `known_terminal_ledger_binding.py`，仅对已经由现有 `audit_complete_trace_transcript_bytes` 判为有效的两个已知终态做同源对账：

| 轨迹终态 | 账本行 | 必需效果事件 | 决策/回执与身份 |
| --- | --- | --- | --- |
| `RESOURCE_REJECTED` | `REJECTED`，零保留、无回执 | 一次 `RESOURCE_REJECTED`，无其他效果事件 | 逐字节解码后的决策正文、稳定上下文、协商与意图 ID、选中请求的 JCS 摘要/消息 ID/nonce 一致 |
| `RESOURCE_COMMITTED` | `CONFIRMED`，非零资源与保留/围栏/租约身份 | 一次 `RESERVATION_CREATED` 和一次 `COMMIT_APPLIED`，详情与行一致，无其他效果事件 | 上述身份和请求约束，加持久回执正文/稳定上下文与四阶段消息一致 |

请求尝试匹配只覆盖轨迹选中的请求；额外实际重发须由既有完整发送历史审计另行证明，不可由本对账器推断。读取前执行 `inspect_invariants()`，随后在一个账本事务中读取行、事件、尝试；已知终态行的不可变性仍是本候选的局部前提。

`RECOVERY_REQUIRED`、`ASSUMPTION_BOUND_EXCEEDED` 和其他未知资源效果不在本对账范围。尤其不能凭终止之后看到的 `CONFIRMED` 行，回填一个截止前无回执的客户端轨迹；这会把事后事实误称为按时共识。对这些轨迹，对账器返回无效而非成功升级。

## 证据边界

通过本对账只表示 `ledgerTraceCoRecordConsistent=true`。账本行和审计事件来自同一可变 SQLite 数据库，不构成独立观察或防篡改来源；签名、网络到达、主机时钟桥接、真实资源控制器作用及跨端一致性均未验证。输出固定保持 `resourceEffectsIndependentlyVerified=false`、`signatureVerified=false`、`hostEvidenceQualified=false`、`fullProtocolQualified=false`。不能以此解除 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

独立资源效果证据若要进入最终科学主张，仍需负责人确定权威资源控制器、可认证效果日志/时间戳和未知效果恢复语义，并经正式双端计划验证。本候选不替 D1–D11 作决定。

## 本地负例

隔离测试覆盖提交和拒绝的真实参考账本行、缺失 `COMMIT_APPLIED`、缺失选中请求、篡改及损坏持久决策、错配意图身份，以及对 `RECOVERY_REQUIRED` 禁止事后升级。完整执行结果见同目录 `known-terminal-ledger-co-record-test-report-v1-20260928.json`。所有样例使用合成消息和假时钟，不是无线/跨主机实验。
