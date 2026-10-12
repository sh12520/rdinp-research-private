# PROBE 同一 attempt 内容冲突：研究负责人待决卡

日期：2026-09-26
状态：`PENDING_OWNER_DECISION`；仅为本地候选，不是线上协议冻结或正式运行授权。

## 待决问题

服务器已见同一完整 PROBE 幂等键（含 `messageAttempt`）对应不同请求字节时，是否必须让客户端在操作截止时间前获知 `PROBE_ATTEMPT_CONTENT_COLLISION`？

“本机确定性失败”与“两端确认相同拒绝原因”是不同保证。任何路径都不得将此完整性冲突映射成资源拒绝，也不得让之后的重放恢复成功。

## 已有证据

- 当前 V3 状态机把冲突 latch 为本地 `RECOVERY_REQUIRED / IDEMPOTENCY_CONFLICT`，但未规定对端收到何种拒绝；PROBE Schema 与当前 FINISH_ACK reason enum 均没有该终态。
- 本地 ledger 在资源效果前拒绝同键异内容；参考模型可保留首个及冲突 payload 摘要，并把 trial 标为无效。该模型不是端点实现或网络证据。
- 独立候选 FINISH_ACK Schema 检查为 16/16；FINISH/PROBE 交错候选检查为 8/8。它们均为本地合成检查，`selectedOption` 为空，生产 Schema/枚举未修改。
- 候选包络算术：带完整身份与冲突摘要的 `B0_PROBE_REJECT` 最大约 860 字节；在 FINISH_ACK 中带冲突原因的候选最大约 320 字节。均是候选消息尺寸计算，不代表冻结的线缆合同。

## 选项与互操作影响

| 选项 | 对端可观察行为 | 规范/实现影响 | 可支持的主张 |
|---|---|---|---|
| **A. 新增 `B0_PROBE_REJECT`** | 冲突 latch 后立即收到带身份、`responseToAttempt`、冲突摘要与原因的拒绝 | 新消息类型；需定义重试与缓存、去重、最大尺寸、截止预算，以及它是诊断还是终态 | 可主张有界尝试向对端通知；仍不能仅凭发送证明对端已收到/确认 |
| **B. 在 `B0_TRIAL_FINISH_ACK` 报告冲突** | 客户端完成 FINISH 后收到稳定的拒绝原因 | 不增加消息类型，但要扩展终态 reason/schema；允许冲突 latch 后 FINISH 返回冲突原因，明确终态吸收、ACK 重放和 FINISH 超时语义 | 最小线缆扩展；只有匹配 ACK 在截止时间前到达，才能主张双方确认共同原因 |
| **C. 不发显式冲突响应** | 服务端记录冲突；客户端可能只看到自身 deadline/peer-outcome-unconfirmed | 线缆面最小；证据包必须区分服务端已拒绝与客户端未获确认 | 可主张本机 fail-closed；不得主张双方知道或同意同一拒绝原因 |

## 非绑定建议

建议选 **B** 作为论文可实现候选：保留现有消息类型，复用 FINISH 终态交换，并把未按时收到匹配 ACK 的客户端结果明确记为 `PEER_OUTCOME_UNCONFIRMED`。若研究需求强制要求立刻通知，则选 A；若只要求每端各自有界失败、不要求共同原因，则 C 足够。此建议不构成选定或授权修改生产枚举。

无论选择何者，候选不变量为：首个请求摘要与冲突摘要都进入证据；冲突 latch 后禁止后续 PROBE/重放产生成功；资源效果为零；任何已发终态 ACK 不被迟到报文改写。若超时导致两端不知道同一结果，必须如实标注，不推导全局一致。

## 负责人需要确认

1. 要求仅为各端在界内确定性 fail-closed，还是要求对端在截止时间前获知/确认共同拒绝原因？
2. 若要求对端获知，确认 A（即时通知）还是 B（FINISH 终态通知）；并批准相应理由字段、重试/缓存、终态吸收和截止时间合同。

在收到明确研究负责人决定前，本项保持待决；生产 Schema、枚举、端点和正式运行门禁均保持不变。

## 可追溯材料

- [V3 PROBE 实现审计](rdinp-v3b0-probe-attempt-implementation-audit.md)
- [V3 冻结阻塞清单](rdinp-v3b0-clock-qualification-v3-freeze-blockers.md)
- [本地研究范围与非绑定建议](rdinp-v3b0-thesis-decision-recommendation-v1-20260926.md)
- [候选 FINISH_ACK Schema 检查结果](rdinp-v3b0-clock-qualification-v3-collision-candidate-schema-check-v4-20260923.json)
- [候选 FINISH/PROBE 交错检查结果](rdinp-v3b0-clock-qualification-v3-probe-finish-interleaving-check-v5-20260923.json)
