# V3-B0 Clock Qualification Wire Protocol

## 公共信封

所有 UDP JSON 消息至少包含 `protocol=6G-RDINP`、`version=clock-implementation-qualification-v3b0`、`type`、`studyRunId`、`trialId` 和 `probeId`。控制消息还包含 `controlAttempt`；探针消息包含 `challengeNonce`、`sequence`、`attempt`。

JSON 采用 UTF-8 和 canonical JSON（键排序、无多余空白）进行 SHA-256 绑定。SHA-256 仅证明证据内容绑定，不提供发送者认证。

## 消息枚举与状态

1. `B0_CERT_START` / `B0_CERT_START_ACK`
   - 绑定资格计划、目标 V3-B 计划、issuer/verifier build、attempt ordinal、客户端 boot；
   - 服务器返回 256-bit challenge、服务器 boot 和构建摘要；
   - 同一语义重试幂等，相同身份不同内容拒绝。
2. `B0_PROBE_REQUEST` / `B0_PROBE_RESPONSE`
   - 身份为 `(studyRunId, trialId, probeId, challengeNonce, sequence, attempt)`；
   - 双向记录 wall 与本地 monotonic；
   - 仅此类消息受冻结中继丢弃表影响。
3. `B0_FINALIZE_REQUEST` / `B0_FINALIZE_ACK`
   - 客户端提交 25 个样本和客户端签发锚；
   - 服务器核对完整多重集，采集服务器签发锚并返回候选证书；
   - nonce 只允许绑定一个 evidence digest。
4. `B0_CONSUME_REQUEST` / `B0_CONSUME_ACK`
   - 在 ISSUE/MID/PRE/POST 四个年龄做双端 wall/monotonic 检查；
   - 返回 `temporalValid` 与 `profileAdmissibleIfQualified`，不把候选升级为正式证书。
5. `B0_TRIAL_FINISH` / `B0_TRIAL_FINISH_ACK`
   - 核对该 trial 的精确样本与生命周期结果；重传幂等。
6. `B0_MATRIX_FINISH` / `B0_MATRIX_FINISH_ACK`
   - 仅在三个 trial 全部完成后接受；随后双方有界 linger 并退出。

## 错误语义

任何未知消息、外部 peer 变化、身份碰撞、nonce 重放、计划/build/boot 不一致、样本多重集不一致、时间字段畸形或门限越界均 fail-closed。错误进入 hash-chained ledger；运行不得继续产生资格报告。
