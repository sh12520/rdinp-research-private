# V0.6 方案 B：协调者请求发送预算候选合同

状态：`DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。此合同仅解释候选计划的**应用层逻辑请求发送数**，不改变线上消息、Schema 或多方范围待决状态。

`group_plan.py` 给每个 `(wave, member)` 配置 `A=(B_request+1)(B_response+1)`，并给出 `maxWireDatagrams=2×ΣA`。这个上界成立的额外实现前提是：每个流至多实际发送 `A` 条请求、每条到达且有效的请求至多产生一条响应，而且没有未计入的控制包、承载副本或 IP 分片。同一 `attemptOrdinal` 的再次真实发送**仍占一个请求数据报**；幂等处理只排除重复资源效果，不豁免消息开销。某流把 attempt 1 原字节发送十次，即使从未创建 attempt 2，也违反示例的 `A=9`。

方向丢包界也须按目标 `(groupId, wave, memberId)` 及其合法 attempt/响应筛选；只有全接口混合流的连续丢失上界时，`A` 的活性前提并未成立。网络复制另可使响应数超过请求发送数。见[流作用域勘误](../rdinp-v05-loss-stream-scope-erratum-v1-20260926.md)。

候选接口 `audit_group_request_egress(plan_raw, request_bytes, coordinator_id, group_id, intent_id, resource_epoch, requested_resources)` 接受调用方给出的有序协调者出站消息原始字节列表。它严格解析 JSON、核对封闭消息 Schema 与计划原字节 SHA-256、固定成员/资源/epoch/路由、逐成员逐波的 `maxAttempts`，并要求首次出现的 ordinal 从 1 连续递增。相同 ordinal 重发必须逐字节一致，所有成员收到的 `GROUP_DECISION` 必须绑定同一个不可变决定摘要。每条列表条目都计入观测请求发送数，包括重复和最终被判无效的条目；只有所有检查通过才返回 `valid=true`。

返回的 `requestDatagramBudget=ΣA` 和 `wireDatagramBudget=2ΣA` 是**计划上界**，不是对实际无线包数的测量。当前接口不检查成员 `GROUP_VOTE/GROUP_ACK` 的真实出站、请求到达、响应一一映射、签名真实性、发送时刻、网络丢包界、MTU/分片或证据来源完整性；`completeEgressProvenanceVerified`、`responseEgressVerified`、`networkDeliveryVerified`、`fullProtocolQualified` 恒为 false。提供部分列表即使通过，也只代表该部分列表自洽，不能当作完整实验通过。

正式端点门禁需由独立捕获或可信出站日志固定完整的 `(发送方, 接收方, wave, attempt, 原字节摘要, 发送时刻)` 多重集；再与成员侧逐请求响应日志、网络证据、丢包/时延硬界以及资源账本联合核对。若捕获过滤器漏掉分片或端点可在审计之外重发，`2ΣA` 不能声称为实际网络开销上界。

本地合成测试覆盖六个流各九次发送、同 attempt 第十次发送失败、跳号、原字节变体、计划 pin 错误、错误消息族、重复 JSON 键及跨成员决定冲突。测试记录见 [`group-request-egress-test-report-v1-20260926.json`](group-request-egress-test-report-v1-20260926.json)。
