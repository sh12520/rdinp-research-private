# V0.3 变更说明

## 规范性变化

1. `GuaranteeProfile` 从对称网络参数改为 I→R、R→I 两组边界。
2. 新增 `timingProfileId` 和 `timingProfileDigest`，OFFER、COMMIT、成功证书和失败决定均绑定同一Profile摘要。
3. 显式增加 `maxRecoveryExchanges`、方向物理发送预算和总物理发送预算。
4. OFFER 的 `commitBy` 与 `reservation.validUntil` 成为必须联合验证的时间窗口。
5. COMMIT 新增签名覆盖的 `signedAt` 和 `timingProfileDigest`。
6. `Reservation.validUntil` 明确表示暂态预留可接受COMMIT的最后时刻；`leaseValidUntil` 表示提交后的业务资源租约结束时刻。
7. 签名对象新增固定 `scope=RDINP-LOGICAL-MESSAGE-V0.3`。
8. OpenAPI 增加跨字段公式和同一时刻COMMIT优先规则。

## 新增失败码

- `TIMING_PROFILE_MISMATCH`
- `COMMIT_WINDOW_CLOSED`
- `RESERVATION_WINDOW_INVALID`
- `UNEXPECTED_MESSAGE`
- `TERMINAL_DECISION_CONFLICT`
- `RECOVERY_REQUIRED`

## 不兼容性

这是有意的不兼容升级。V0.2 的对称 `GuaranteeProfile` 不能无损解释为 V0.3 的方向Profile；缺少 `signedAt`、`timingProfileDigest` 或V0.3签名scope的消息必须拒绝，不能静默补默认值。

## 未完成

- 示例签名尚非真实密码学签名；
- 参考实现和持久化幂等账本将在下一阶段实现；
- COMMIT_ACK、TERMINATE和STATUS的完整关联轨迹尚未纳入本日25项回归；
- 动态智能体发现仍不在第一阶段范围内。
