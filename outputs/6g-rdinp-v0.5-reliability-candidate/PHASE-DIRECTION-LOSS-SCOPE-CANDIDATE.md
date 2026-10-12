# 四阶段方向流损失作用域诊断（候选）

日期：2026-09-28。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

`audit_phase_direction_loss_scope` 是有限、调用方提供事件的本地诊断。它按操作 ID、四阶段 ID 和请求/响应方向筛选实际发送条目；同一 attempt 的重复发送按多条发送计数，不能借其它阶段或并发操作的成功条目打断目标流的连续丢失。函数解析并校验传入的四阶段计划原始字节，要求所检查方向的 `Bq/Br` 与计划相同、目标发送的 `attemptOrdinal` 不超过该阶段 `maxAttempts`，并输出计划 SHA-256。重复 JSON key、错误计划、作用域错误和超 attempt 均失败关闭。

这不是链路资格门禁：`planTrustVerified=false` 表示尚未认证计划来源；`captureProvenanceVerified=false` 表示事件顺序、完整性、真实发包/丢失分类都由调用者声称；`requestResponseCorrelationVerified=false` 表示未核对响应对应到达的请求；`futureLossBoundQualified=false` 表示有限轨迹的最大连续丢失值不构成未来执行的硬界。`phaseDirectionBoundHeldInGivenTrace=true` 仅断言这份输入轨迹里的数值关系。即使所有本地测试通过，仍不能得到 `C_i/Δ_i` 硬界、物理开销上界、端点资源副作用或正式跨主机资格。

已覆盖的负例：同一操作其它阶段的成功响应在聚合流中遮蔽本阶段三连丢；方向交错和同 attempt 再发送；错误事件字段、计划不符的方向丢失界、目标阶段 attempt 超限、重复键计划。后续正式证据需要预注册流身份筛选、独立端点 egress 与 ingress/响应关联、捕获完整性、并发及复制政策，并将冻结计划摘要与双方实现绑定。该函数不修改线上消息或生产 Schema。
