# 预约失效后 INTENT 重放：C 方案接口样例（未决）

状态：**仅供研究负责人比较 A/B/C；不改变当前 V0.5 Schema、OpenAPI、状态机或账本**。本样例假设参考账本在同一 INTENT 幂等键预约已失效后给出本地 `RESERVATION_EXPIRED`；若未来选择 C，HTTP 适配层可将该**本地异常**映射为 `410 application/problem+json`：

```json
{"type":"urn:6g-rdinp:problem:reservation-expired","title":"Reservation expired","status":410}
```

该 problem 不带服务端签名、决定摘要或持久未提交证明。它**不是** `RESOURCE_REJECTED`、不是新的 `RESOURCE_OFFER`、不是完整四阶段的按时成功；`410` 本身也不证明 COMMIT 未生效。只有当本机确认这条响应关联尚未完成的 `INTENT_REPLAY`，且本机没有可能发出 COMMIT 时，候选分类器才转到本机 `ASSUMPTION_BOUND_EXCEEDED` 并保留旧 OFFER/租约证据；若 COMMIT 可能已发出，则转到 `RECOVERY_REQUIRED`，保持幂等键并等待另行定义的权威恢复流程。关联失败、字段不匹配或其它错误不由此分类器裁决，必须由通用失败关闭规则处理。

分类依赖稳定的 `type` 与 `status`，不依赖供人阅读、允许本地化的 `title`；三个字段之外的内容失败关闭。类型匹配也不等于验签：此 problem 的可信度至多来自当前承载连接和本机请求关联，不能上升为远端资源状态证明。

选择 C 后仍需版本化修订：状态机当前无条件“同一键同内容 MUST 重放原决定”的文字；INTENT OpenAPI 的 `410` 与 problem type；HTTP/UDP/A2A 映射；问题可重试性、截止/重启窗口、真实端点与客户端测试。若负责人选择 A 或 B，本目录不成为协议合同。即使选择 C，真实 D/Rmax、资源释放时限、信任根与远端效果仍需单独资格证明。参见[待决卡](../../rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)。
