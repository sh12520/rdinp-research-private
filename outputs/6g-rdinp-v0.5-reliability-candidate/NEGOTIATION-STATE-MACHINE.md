# RDINP V0.5 候选：双向丢包下的资源意图协商状态机

状态：规范候选，尚未冻结或跨主机验证。本文沿用 V0.4 的四种逻辑消息、资源状态和签名合同，只修订可靠性交换的适用条件与终态区分。`MUST` 表示候选下一版本的验收义务，不追认 V0.4 历史实验覆盖范围。

## 输入与固定身份

发起方在发送任何业务消息前固定 `negotiationId`、`intentId`、不可变 Profile digest、资源向量、各阶段的幂等键、绝对截止时间和方向丢包界。响应方先验证闭合 Schema、签名、nonce、线长、Profile 与身份，再进入资源事务。相同幂等键与相同规范内容 MUST 重放原决定/回执；相同幂等键与不同内容 MUST fail closed，不能产生第二个资源效果。IP 分片、未登记传输绑定或运行中降级 Profile 不受本候选保证。

## 发起方状态转移

| 当前状态 | 已核验事件与守卫 | 下一状态 | 资源/终态约束 |
| --- | --- | --- | --- |
| `IDLE` | Profile 与本地运行条件可准入 | `INTENT_PENDING` | 固定 t0、幂等键和所有阶段预算 |
| `INTENT_PENDING` | `INTENT_DECISION` 在阶段截止前通过签名、身份和 digest 检查 | `DECISION_PROVISIONAL` | 决定尚不可对外宣告 |
| `DECISION_PROVISIONAL` | 以相同规范 INTENT 内容发起第二个有界往返 | `DECISION_REPLAY_PENDING` | 不得更换资源向量或 Profile |
| `DECISION_REPLAY_PENDING` | 重放决定的稳定语义字段与 `decisionDigest` 和第一决定一致，内容为 reject | `RESOURCE_REJECTED` | 只在确认权威拒绝后终结；不发送 COMMIT |
| `DECISION_REPLAY_PENDING` | 重放决定的稳定语义字段与摘要一致，内容为 offer；reservation/epoch/fencing 有效 | `OFFER_CONFIRMED` | 后续 COMMIT 绑定同一 `decisionDigest` |
| `OFFER_CONFIRMED` | 开始 COMMIT 有界往返 | `COMMIT_PENDING` | 可能产生不可逆远端资源效果 |
| `COMMIT_PENDING` | 绑定回执在截止前通过验证 | `COMMIT_RECEIPT_PROVISIONAL` | 尚需同一 COMMIT 回执重放确认 |
| `COMMIT_RECEIPT_PROVISIONAL` | 以相同规范 COMMIT 内容发起第二个有界往返 | `COMMIT_REPLAY_PENDING` | 不得更换 token、epoch、digest |
| `COMMIT_REPLAY_PENDING` | 重放回执与首个回执一致且持久效果身份相同 | `RESOURCE_COMMITTED` | `commitEffects` 恰一次 |

所有阶段均使用自身的绝对重试计划和不可变 deadline，不能把上一次超时后再开始的相对计时累积为隐性预算。候选算术计划见 `negotiation-phase-plan.schema.json` 与 `negotiation_phase_plan.py`；资源拒绝分支只经过前两个阶段。成功分支经过四个阶段。每个阶段的请求和响应允许各自的连续丢包界，最低尝试数为 `(Bq+1)(Br+1)`，而不是笼统的 `B+1`。

## 失败与不确定效果

| 失败位置 | 允许的本地输出 | 明确禁止 |
| --- | --- | --- |
| 初始 INTENT 未确认 | `ASSUMPTION_BOUND_EXCEEDED` 或更具体的本地无资格错误；远端效果未知 | 把沉默当作 `RESOURCE_REJECTED` |
| 首决定已有但重放超界，且尚未发送 COMMIT | `ASSUMPTION_BOUND_EXCEEDED`，`remoteEffectKnown=false`，保留首决定与可能预约证据；依 lease 清理或查询 | 宣告已确认 OFFER/REJECT，或重新占用冲突资源 |
| 首决定与重放发生身份/内容冲突 | `RECOVERY_REQUIRED/IDEMPOTENCY_CONFLICT`，冻结该幂等键 | 选择其中一个互相矛盾的决定继续提交 |
| COMMIT 可能已发出而回执未确认 | `RECOVERY_REQUIRED/UNCONFIRMED_COMMIT_EFFECT` | 本地推断为拒绝、回滚或再次独立提交 |
| 首 COMMIT 回执已收到但重放不一致/超界 | `RECOVERY_REQUIRED`，保留首回执并查询持久决定 | 将不一致回执折叠为成功或拒绝 |
| Schema、签名、Profile、内容或幂等冲突 | 拒绝输入、记录可审计错误；有未知副作用时进入恢复 | 产生新资源效果或隐式降级 |

`ASSUMPTION_BOUND_EXCEEDED` 与 `RECOVERY_REQUIRED` 是**本地安全终止/恢复状态**，不是双方达成同一资源决定。网络分区或超过假设界时，协议不能凭本地截止时间推断对端已拒绝或资源已释放。服务端须以持久预约 lease、幂等回执和 fencing 单独证明不会遗留或重复占用资源。

`RECOVERY_REQUIRED` 后，服务器若能从持久账本证明**原预约已失效且提交从未生效**，可对精确绑定的原 COMMIT 返回经摘要绑定、可签名的 `COMMIT_NOT_APPLIED / RESERVATION_EXPIRED` 回执。客户端验签后可关闭未知效果，但不得把它改写成原截止时间内的 `RESOURCE_REJECTED`。示例计划租约 2100 ms、终态截止 2000 ms，故此回执仅属截止后的恢复证据。未知预约、错误绑定或被拒绝意图的虚构 COMMIT 不满足该证明前提。

## 响应方事务与资源 epoch

响应方处理第一次有效 INTENT 时，在单个可串行化持久事务中检查当前 epoch 与容量，写入权威拒绝或至多一次预约及幂等回执。epoch 变化对新准入生效，但在有效 lease 内受 fencing 保护的已有预约不能被新 epoch 静默撤销。COMMIT 仅在 token、epoch、`decisionDigest`、lease 与请求身份全部匹配时持久应用；重复 COMMIT 重放同一回执，不重复资源效果。过期预约按可审计释放截止时间归零。当前四阶段算术只给出共享单调时钟下的保守 lease 数字门禁，未证明跨主机时钟换算或真实存储线性化。

## 条件式保证及未决门禁

若每阶段两方向分别满足已固定的连续丢包界、每个到达请求产生一条在 `C_i` 内可核验的响应、本地调度/签名/持久化/裁决均满足其预算、资源变化满足已固定的 epoch/fencing/lease 规则，则这四阶段候选在相应 deadline 内可得到经确认的 `RESOURCE_REJECTED` 或 `RESOURCE_COMMITTED`。任一前提失效时只承诺安全的本地终止与资源恢复规则，不承诺无条件跨端一致。

上线前必须另外关闭：D1–D11 的未决语义和统计范围；生产端点的逐 attempt/终态线性化；资源 lease 与时钟域转换；真实 D/Rmax 或统计资格的明确区分；签名实现与最坏时延；双向故障/重启/资源变化的跨端证据。当前状态仍是 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
