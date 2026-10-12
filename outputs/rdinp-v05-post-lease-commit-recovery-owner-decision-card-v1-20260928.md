# V0.5 负责人待决：租约到期后的 `COMMIT_NOT_APPLIED` 如何上线

状态：`OWNER_DECISION_REQUIRED / CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。本卡只梳理本地候选的协议分界，不修改消息枚举、生产 Schema、OpenAPI、双端实现或原始实验。它不替代 D1–D11 决策；尤其涉及 D6 的未知对端效果、D10 的签名来源和 D11 的截止/线性化约定。

## 已复核事实

1. V0.5 `negotiation-message.schema.json` 已有 `COMMIT_RECEIPT` 的 `COMMIT_NOT_APPLIED / RESERVATION_EXPIRED` 体，要求 `commitApplied=false` 和可复算的 `receiptDigest`。这只是候选结构与摘要，不证明签名或权威效果。
2. `resource_ledger.py` 对已过期、与原 OFFER 精确绑定且从未提交的预约，在持久事务中记录此回执体；同一逻辑 COMMIT 的重放返回同体，错误绑定失败关闭。聚焦 `test_server_local_lease_expires_once_and_never_resurrects` 本地通过。但账本只提供可供外层签名的语义体，且外部资源控制器无旁路效果尚未独立证明。
3. `negotiation.openapi.yaml` 的现有 `POST .../commits/{phaseId}` 允许 HTTP 200 承载这一回执，同时声明它仅是恢复证据、不是按时四阶段成功。它未给出原阶段截止后的重试窗口、查询截止、最大额外数据报、身份/nonce 生命周期或客户端将 `RECOVERY_REQUIRED` 关闭的完整转换合同。HTTP 410 本身不是未提交证明。
4. `negotiation_terminal_trace.py` 将 `terminalAtMs` 限在原总截止内；未确认 COMMIT 的 trace 必须保留 `disposition=UNKNOWN`。`negotiation_trace_transcript.py` 也明确排除把租约后 `COMMIT_NOT_APPLIED` 填入按时阶段消息对。聚焦未确认 COMMIT 测试本地通过。因此现有终态 trace **不能**承载截止后的权威恢复结论，更不能追溯改写为按时 `RESOURCE_REJECTED`。
5. 示例共享时钟计划的 `terminalDeadlineMs=2000`、`resourceLeaseMs=2100` 只是合成算术；跨主机租约覆盖、真实 D/Rmax、可用性与恢复时限没有硬界或资格。此前 INTENT 过期重放也有单独[待决卡](rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)，不能在 COMMIT 分支绕过该决定。

本地复核命令：`D:\Anaconda3\python.exe -B -m unittest -q tests.test_resource_ledger.ResourceLedgerTests.test_server_local_lease_expires_once_and_never_resurrects tests.test_negotiation_trace_transcript.TraceTranscriptBindingTests.test_outstanding_commit_request_binds_unknown_effect_recovery`，结果 **2/2**。它们分别验证账本和未确认前缀，**没有**验证两者之间真实通信或一条完整的截止后证据链。

源文件 SHA-256（2026-09-28 本机读取；用于明确本卡讨论的候选快照）：

| 文件 | SHA-256 |
| --- | --- |
| `negotiation-message.schema.json` | `bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd` |
| `resource_ledger.py` | `ff0c3be39b73302b8172c702bc3b0e9315040e50ca86e173af1f7e4069170e6c` |
| `negotiation_terminal_trace.py` | `547dbdc1b776c75a3dca9d9fe207740dd17b2dc8a35556762adc68606fef6beb` |
| `negotiation_trace_transcript.py` | `1e1c1e1445cbfaf80727fcef3645cfbc17aab336bc11d8f4d7289a4836234465` |
| `negotiation.openapi.yaml` | `2aa5af68fb5f1002e98f6416925439578a71172c9274a61753e12607669b43bb` |

## 互斥的发布选择

| 选择 | V0.5 发布语义 | 必需的版本化工作 / 代价 |
| --- | --- | --- |
| A：保留本地未知终态，截止后回执仅作离线证据（当前推荐） | 按时四阶段保证止于原截止；超界或未确认 COMMIT 保持 `RECOVERY_REQUIRED`，不承诺在线关闭。`COMMIT_NOT_APPLIED` 账本体可供事后审计，但不能被当前 OpenAPI 的 200 描述误读为已完成的标准在线恢复操作。 | 发布前修订/分版 OpenAPI 和状态机，清楚区分非规范实验性回执与互操作保证；论文把恢复活性列为限制。实现最小，不伪造新的时限或一致性。 |
| B：复用原 `COMMIT_REQUEST/RECEIPT` 做有界在线恢复 | 截止后以同一逻辑 COMMIT 键查询，签名的 `COMMIT_NOT_APPLIED` 可关闭未知效果，但**不**改变原按时终态。 | 增加独立恢复 Profile、绝对恢复截止/重试和消息预算、服务器持久记录保留期、跨重启身份/nonce/密钥规则、响应签名与资源效果证明；双端实现、Schema/OpenAPI、trace 和测试同步分版。现有四阶段 `A_i/G_i` 不可直接复用。 |
| C：新增显式 `RECOVERY_QUERY/RESULT` 操作 | 把正常 COMMIT 与恢复语义分离，响应可明确区分已提交、未提交和仍未知。 | 新消息/摘要/签名枚举、API、状态机和形式化边界；必须证明查询本身的权威性与租约/控制器效果，工程和论文工作量最大。 |

建议研究负责人先选 **A 作为当前可发表的条件式 V0.5 范围**：在假设成立时给严格限定的两/四阶段终态；假设失效时明确输出 `RECOVERY_REQUIRED` 并保留证据，不声称有限时间内跨端一致。若论文必须提出“自动关闭未知 COMMIT 效果”，则应明确选 B 或 C，另做一套可测的恢复协议，而不是靠当前 HTTP 200 或本地 SQLite 回执推断已完成。

## 放行输入

请负责人确认 A/B/C，以及：是否要求截止后在线恢复；若要求，其独立绝对截止与允许的额外轮次/数据报、持久记录保留期、签名信任根、资源控制器权威范围、`EXPIRED`/已提交/未知三态的对外映射。还需与原 INTENT 过期重放决定保持一致。收到确认后方可将相应选择写入同一版本的规范、Schema/OpenAPI、客户端状态机、服务端账本、跨实现负例与 claim registry；当前不冻结任何一个选项。
