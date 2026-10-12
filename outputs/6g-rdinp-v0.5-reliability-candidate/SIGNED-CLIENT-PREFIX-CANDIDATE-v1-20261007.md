# 签名客户端阶段前缀参考模型 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。本模型落实已有四阶段
首次/重放语义，**不定义新的线上消息、错误枚举或超时终态政策**。
它是纯输入序列折叠，不是有网络、持久状态、时钟或资源效果的客户端。
原 [总规范](RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md)、Schema、旧源码及实验均不变。

## 六参数接口与输入范围

Python `signed_client_prefix_v1.audit_signed_client_prefix_bytes` 与独立 Node
`signed_client_prefix_node_v1.auditSignedClientPrefix` 接收：

```text
plan bytes, ordered selected phase pairs, caller key-roster bytes,
expected negotiation id, expected initiator id, expected responder id
```

`pairs` 是零到四项有序列表，每项为 `(request bytes, response bytes)`；只有
最后一项的 response 可以为 Python `None` / Node `null`，表示调用方没有
提供响应，不表示真实收发、超时、丢包或 COMMIT 未执行。Python 也接受
tuple 序列，Node 只接受 Array；原始字节分别须为 bytes / Buffer。
每份消息/计划上限 2 MiB，key roster 上限 128 KiB，是工具限制而非 MTU/
协议计算界。四项上限指选中的阶段前缀，不能据此计算实际数据报数量。

key roster 使用既有闭合 `local-message-key-bindings-v1.schema.json`，必须
为 integer-profile JCS 原始字节，status 为 `UNTRUSTED_CALLER_INPUT`。五字段
agentId/role/kid/alg/format 唯一，各项均为合法 public SPKI P-256，不接受
私钥。允许合法但本前缀尚未使用的未来 key 项，故空前缀仍可验证计划和
roster；这不是归档入口“恰好使用全部 key”规则的回溯放宽。
密钥轮换/归属/撤销/授权仍未取得资格，不从 roster 自动批准它们。

Python 验证同次 pin 读取的 plan/key Schema、计划算术和 key；Node 对精确
pinned Schema 的固定闭合模板与 BigInt 计划算术做独立检查，**非通用
Schema 引擎**。Python 十一/Node 十个直接依赖 pin 不是进程/构建证明。
每个提供的消息对重新经过 [签名消息对入口](SIGNED-HTTP-PAIR-CANDIDATE-v1-20261007.md)，
末尾无响应请求重新经过 [请求入口](SIGNED-HTTP-REQUEST-INTEROP-CANDIDATE-v3-20261007.md)。
不接受调用方提供的 `valid=true` 审计对象代替原始消息字节。

模型按阶段顺序构造预期 family/phase 并与消息匹配；这是模型期望，不是
独立捕获的实际 HTTP 路径，`actualHttpRouteVerified=false`。

## 转换与拒绝推进规则

| 已接受选中输入 | 本地状态/候选结果 | 不得推出 |
| --- | --- | --- |
| 空前缀或 INITIAL 请求无响应 | 等待 INTENT 初次决定 | 不能猜测拒绝/到达/超时 |
| 第一 OFFER 或 REJECT | 等待 INTENT_REPLAY | 首决定不发布已知终态 |
| 两次相同 REJECT body | `LOCAL_CANDIDATE_REJECTED`，候选 RESOURCE_REJECTED | 无真实资源/时序资格 |
| 两次相同 OFFER body | 等待 COMMIT_INITIAL | 未证明预约仍活跃或容量可行 |
| 第一匹配提交成功回执 | 等待 COMMIT_REPLAY | 首回执不发布已知终态 |
| 两次相同提交成功 body | `LOCAL_CANDIDATE_COMMITTED`，候选 RESOURCE_COMMITTED | 无实际 effects/capture/deadline 证明 |
| INTENT/COMMIT 回复语义冲突或 COMMIT_NOT_APPLIED | `LOCAL_RECOVERY_REQUIRED`，候选 RECOVERY_REQUIRED | 不变成 RESOURCE_REJECTED、不证明回滚/到期/恢复窗口 |

LOCAL/等待状态名称是本模型诊断，不进入生产 Schema。每个末尾无响应请求
留在其当前阶段，即使前缀已有首次回执，也没有终态或超时推断。没有
clock/timer/deadline event 输入；超时、退休端点与 D11 截止选择继续待决。

每个 phase 的请求与响应先完成签名、Schema、身份、attempt 与摘要关联。
跨阶段的 neg/intent/Profile/plan/participants 不变；INTENT 与 COMMIT 各自
的 INITIAL/REPLAY 请求保持完整稳定业务字段、operation/request ID 不变。
COMMIT 必须使用不同于 INTENT 的 operation/request ID，并精确匹配两次
相同 OFFER 的 reservationId/resourceEpoch/fencingToken/decisionDigest。
这一步在没有 COMMIT 响应时也执行。选中消息的 messageId/nonce 跨阶段
不得复用；这只验证所给有限前缀，不是持久 nonce 或完整 attempt 历史。

签名有效但重放回复 body 不同，可在此模型导出恢复候选；非法签名、
请求业务漂移、错阶段、错 OFFER 绑定、跨阶段 ID/nonce 重用则 `valid=false`
且不接受失败项的状态转换。已有诊断快照/已接受阶段数可保留，但不是
授权状态。候选停止后附加输入、或非末尾响应缺失，也失败关闭；不会
继续 COMMIT 或以之后的输入修复冲突。本函数没有选择对端收到哪种线上错误。

## 本地真值与真实资格

成功返回 accepted selected-message wire 摘要、转换日志、pairedPhases /
pendingRequests、expectedNextPhase 和 candidateTerminal。两次相符决定/回执
可令 `localIntentReplayConfirmed/localCommitReplayConfirmed` 为 true，完整
拒绝/提交语义可令 `localCandidateTerminalDerived=true`。空前缀不声称已验签。

`remoteResourceOutcome` 始终 `UNKNOWN`；`knownTerminalVerified`、
`publicationEligible`、`safeToApplyResourceEffect`、真实时间/资源/网络/信任/
来源资格均始终 false。localCandidateTerminalDerived 与真实 known terminal
是不同层级，不能拿状态字符串或签名有效升级后者。模型不发送 COMMIT，
不查询资源，不持久化结果，不验证实际收发或有界丢包；签名者的 createdAt/
epoch/资源陈述不成为独立事实。当前双边候选不是同一意图的多方共同终态。

## 验证与下一层边界

[本地测试报告](signed-client-prefix-test-report-v1-20261007.json) 保留所有命令、
源码 pin、两侧前缀结果以及完整回归范围；[索引 v6](PROTOCOL-CONFORMANCE-INDEX-v6-20261007.md)
更新本地入口导航，不覆盖 v1–v5。临时签名器/SQLite 夹具只是构造输入，
无远程、端点、正式矩阵或实验重跑，无私钥落盘。

完整目标仍包括真实合法发送流、重试与响应计数、截止裁决/发布、资源效果/
lease、D7 身份链和负责人/真实资格。本地下一层可连接所给完整 attempt
历史与选中阶段前缀，避免合法单对/前缀掩盖非选中请求问题；捕获完整性与
来源仍不得假定。需 D1–D11 或真实运行域证据的分支继续停止。
