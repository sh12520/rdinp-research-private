# V0.5 候选操作—输入—输出—错误矩阵

状态：未冻结的接口解释，不能由此推定 HTTP 状态码、签名或恢复时限已在真实端点实现。`negotiation.openapi.yaml` 给出路径与消息形状；本矩阵限定**语义类别**，避免把 transport problem、资源决定与本机终态混为一谈。

| 操作 | 输入门禁 | 可推进的正常输出 | 错误/异常的含义 |
| --- | --- | --- | --- |
| `getBoundPhasePlan` | 已知计划 ID；取得可信来源、确切原始字节及其摘要 | 阶段计划候选；客户端验证后才可开始协商 | `404`/无法验来源：本地不准入；不是资源拒绝 |
| `exchangeIntentDecision`（INITIAL） | 签名 `INTENT_REQUEST`、双方身份/路由/Profile/plan/epoch、资源向量、唯一 attempt 与 nonce | 签名且与该 attempt 关联的 `RESOURCE_OFFER` 或 `RESOURCE_REJECTED`；第一决定只暂存 | Schema/验签/路由/计划错误：不产生资源效果；HTTP 问题或超时：决定未知，不能写成 `RESOURCE_REJECTED` |
| `exchangeIntentDecision`（REPLAY） | 与 INITIAL 相同逻辑 INTENT；新 phase/attempt/messageId/nonce | 与首次语义和 `decisionDigest` 相符的决定；REJECT 才可作为终态，OFFER 才可进入 COMMIT | 决定冲突进入 `RECOVERY_REQUIRED`；预约失效后返回原决定还是错误仍是[待决项](../rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)，不能暗中解释为新 OFFER/拒绝 |
| `exchangeCommitReceipt`（INITIAL） | 两次相符 OFFER 后的签名 COMMIT；reservation/epoch/fencing/decisionDigest 精确绑定 | 已持久的 `RESOURCE_COMMITTED` 回执只能暂存，尚需重放确认；到期后才可出现的签名 `COMMIT_NOT_APPLIED` 仅为恢复证据 | 超时或 HTTP 问题：COMMIT 可能已生效，进入 `RECOVERY_REQUIRED`；`410` 本身不是“未提交”证明 |
| `exchangeCommitReceipt`（REPLAY） | 同一逻辑 COMMIT、独立 attempt 关联 | 两次相符的 `RESOURCE_COMMITTED` 回执才形成成功终态；若预约已失效且账本证明从未提交，可得 `COMMIT_NOT_APPLIED` 回执，**仅作恢复证据** | 不一致/不可关联回执进入恢复；HTTP 错误不证明回滚，不得生成第二次资源效果 |
| `getLocalTerminalEvidence` | negotiation ID；读取本机诊断轨迹 | 仅本机 `RESOURCE_COMMITTED`、`RESOURCE_REJECTED`、`ASSUMPTION_BOUND_EXCEEDED` 或 `RECOVERY_REQUIRED` 的候选记录 | `404`/本机无记录不能推断远端状态；当前返回结构是合成审计 Schema，不是生产共识查询 |

## 三层输出不得混同

1. **权威签名资源决定/回执**是 `INTENT_DECISION` 或 `COMMIT_RECEIPT` 的闭合消息体，并须通过摘要、签名、主体、计划、attempt 与持久账本门禁。`RESOURCE_EPOCH_CHANGED` 与 `RESOURCE_INFEASIBLE` 只有成为两次相符、权威的 `RESOURCE_REJECTED` 决定时才可构成客户端拒绝终态。
2. **HTTP/传输问题**目前是 `application/problem+json` 的 `type/title/status`；它不在签名资源决定枚举内。`400/409/410/422` 是候选绑定中的可见响应状态，不代表账本中的 `IDEMPOTENCY_CONFLICT`、`RESERVATION_EXPIRED` 等具体错误已完成稳定的 HTTP 映射。即使服务端本机判断未提交，客户端在没有验签、绑定且持久的权威证据前仍不能把一个 HTTP 错误解释为全局未提交。
3. **本地终态**由客户端状态机在截止、证据和资源效果规则下形成。`ASSUMPTION_BOUND_EXCEEDED` 与 `RECOVERY_REQUIRED` 只说明本机安全停止或需要恢复，不保证两个端点具有相同资源判断。

参考账本当前抛出的 `IDEMPOTENCY_CONFLICT`、`RESERVATION_EXPIRED`、`UNKNOWN_RESERVATION`、`NO_OFFER_FOR_COMMIT`、`COMMIT_BINDING_MISMATCH`、`NO_LIVE_RESERVATION`、`CORRUPT_DURABLE_DECISION`、`CORRUPT_DURABLE_RECEIPT` 等是**本地实现错误标识**，不是已冻结的 wire error registry。生产接口仍需由负责人决定稳定 reason、HTTP/UDP/A2A 映射、可签名性、可重试性及客户端状态转换；在此之前一律 fail closed，不能为方便互操作把它们合并为权威资源拒绝。
