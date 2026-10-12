# V0.5 待决：预约失效后的同一 INTENT 重放语义

状态：**发现的候选规范—参考账本不一致；尚未获研究负责人决定**。不改动既有消息 Schema、线上枚举、参考账本或原始实验证据。

## 可复核事实

1. [V0.5 状态机](6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-STATE-MACHINE.md) 的输入合同写明：“相同幂等键与相同规范内容 MUST 重放原决定/回执”，未声明预约过期或服务器重启例外。[线缆接口](6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-WIRE-INTERFACE.md) 也规定同一逻辑 INTENT 的重放读取原决定。
2. [参考账本](6g-rdinp-v0.5-reliability-candidate/resource_ledger.py) `handle_intent()` 对原行状态为 `EXPIRED` 的相同请求返回 `RESERVATION_EXPIRED` 错误，不返回原 `RESOURCE_OFFER` 决定。`boot_id` 变化也可使旧未确认预约进入 `EXPIRED`。
3. [资源账本测试](6g-rdinp-v0.5-reliability-candidate/tests/test_resource_ledger.py) `test_server_local_lease_expires_once_and_never_resurrects` 明确要求这种错误；2026-09-25 本地单测 1/1 通过。故“规范 MUST”与实现当前行为确实不一致，不是测试缺失。
4. 示例计划在共享时钟模型中设置总截止 `2000 ms`、租约 `2100 ms`，正常满足条件的四阶段运行应先于租约过期结束。**这不能消除接口问题**：网络/处理假设破坏、重启失效或截止后的恢复查询仍会遇到失效重放。当前 `INTENT_DECISION` Schema 也没有“原 OFFER 已失效”这一可签名语义变体。

## 方案与互操作影响

| 选择 | 线上行为 | 安全与兼容影响 |
| --- | --- | --- |
| A：始终重放原 OFFER | 保持稳定 `decisionDigest`，但客户端必须从可信服务器状态判断该 OFFER 是否仍有效；不可仅用跨主机壁钟 `reservationExpiresAt` 作安全判定 | 最贴近当前绝对 MUST；若客户端把失效 OFFER 当作新承诺，会误入 COMMIT 并可能超时，需明确失效检测和恢复语义 |
| B：版本化失效决定/回执 | 新增可签名 `INTENT_DECISION` 失效变体、摘要前像和终态转换；原 OFFER 与失效通知形成单调状态演进而非同一体重放 | 互操作信息最明确，但改变消息枚举/Schema/实现与重放不变量，必须由负责人批准并双端更新 |
| C：保留当前 `RESERVATION_EXPIRED` 错误（推荐当前候选范围） | 明确把“原决定字节/语义重放”限制在预约有效且服务器未失效的原协商窗口；失效后错误只是本地失败/恢复线索，不是权威拒绝或新的 OFFER | 最小改动且保守，不会复活容量；需修订状态机的绝对 MUST，并定义错误的签名/承载/客户端恢复处理。此错误不能伪装成四阶段按时终态 |

建议先按 C 作为下一轮**评审提案**，因为它保留参考账本的 fail-closed 行为而不复活过期资源；但这里没有代替负责人确认，更没有冻结线上错误合同。若最终要支持有界的跨主机恢复，则 B 可能更适合，但须另给消息、计时、lease/epoch 与认证证明。

为使 C 可审阅，另提供[隔离的 HTTP problem/本机终态映射样例](6g-rdinp-v0.5-reliability-candidate/expired-intent-replay-candidate-c/README.md)。它仅演示 `RESERVATION_EXPIRED → 410` 后不将错误升级为权威拒绝：COMMIT 从未可能发出时本机超界，可能发出时恢复。现有 INTENT OpenAPI 尚未声明 `410`；样例测试不代表 C 已获选择、端点已实现或问题具有服务端签名。

## 放行门禁

研究负责人选择 A/B/C 并明确作用范围（原协商截止前、截止后恢复、服务器重启/epoch 变化）。随后必须同版本更新状态机、线缆接口、Schema/OpenAPI 错误合同、双端实现、合成/跨语言负例、恢复期限和 claim registry。选择前，不能将“任何相同 INTENT 永远返回原决定”或“失效错误是权威资源拒绝”写作已实现性质；协议状态仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
