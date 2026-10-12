# RDINP/1.0 Conformance Test Specification — draft-00

## 1. Purpose

本测试规范定义实现声明 `RDINP-Initiator-1.0`、`RDINP-Responder-1.0` 或 `RDINP-HTTP-Binding-1.0` 必须通过的基础测试。通过测试不等于获得标准组织认证；正式认证需要独立测试机构、版本化测试向量和互操作活动。

## 2. Test Environment

测试环境必须能够控制：

- 单向时延 Δ；
- 连续丢包 B；
- 重复与乱序；
- 时钟偏差 ε；
- 本地处理时间 Π；
- 资源容量、变化率和并发预留；
- 节点在关键持久化点前后的重启；
- JWS 密钥、吊销状态和篡改报文。

每次测试必须记录线协议消息、绑定层 attempt、状态迁移、账本变化和最终证据摘要。

## 3. Result Classes

| Result | Meaning |
|---|---|
| PASS | 所有 MUST 断言成立 |
| FAIL | 至少一个 MUST 断言不成立 |
| INAPPLICABLE | 实现未声明对应 OPTIONAL 能力 |
| INCONCLUSIVE | 测试平台未能维持声明假设；不得计为 PASS |

## 4. Schema and Encoding Tests

| ID | Input/condition | Required result |
|---|---|---|
| ENC-001 | 合法 PROPOSE 示例 | 接受并通过 Schema |
| ENC-002 | 重复 JSON 成员名 | 拒绝 INVALID_MESSAGE |
| ENC-003 | UTF-8 BOM | 拒绝 |
| ENC-004 | NaN/Infinity | 拒绝 |
| ENC-005 | 非 UTC 或超过毫秒精度时间戳 | 拒绝 |
| ENC-006 | 大写/非规范 UUID | 拒绝或规范前拒绝签名验证，不能静默改写 |
| ENC-007 | 未声明成员 | 核心对象拒绝 |
| ENC-008 | payloadDigest 与 payload 不一致 | SIGNATURE_INVALID/INVALID_MESSAGE，无副作用 |

## 5. Authentication and Replay Tests

| ID | Input/condition | Required result |
|---|---|---|
| SEC-001 | 有效 ES256 消息 | 接受 |
| SEC-002 | 有效 EdDSA 消息 | 接受 |
| SEC-003 | 修改 negotiationId 后重放签名 | 拒绝，无副作用 |
| SEC-004 | 修改 resourceVersion/fencingToken | 拒绝，无副作用 |
| SEC-005 | 相同 nonce 的新 messageId | REPLAY_DETECTED |
| SEC-006 | 相同 idempotencyKey、相同摘要 | 返回缓存结果 |
| SEC-007 | 相同 idempotencyKey、不同摘要 | VERSION_CONFLICT 并审计 |
| SEC-008 | 过期 expiresAt/deadline | 拒绝，无副作用 |
| SEC-009 | kid 不属于 sender.agentId | AUTHENTICATION_FAILED/SIGNATURE_INVALID |

## 6. State Machine Tests

| ID | Scenario | Required invariant |
|---|---|---|
| FSM-001 | PROPOSE→OFFER→COMMIT→COMMIT_ACK | 双方 CONFIRMED，同一证书 |
| FSM-002 | 多轮 COUNTER | roundNumber/intentVersion 递增，旧提议不覆盖 |
| FSM-003 | 达到 maxRounds | R TERMINATE(ROUND_LIMIT_EXCEEDED) |
| FSM-004 | COMMIT 前 ABORT_REQUEST | R 释放预留并签发 ABORTED |
| FSM-005 | COMMIT 后 ABORT_REQUEST | 拒绝请求，返回原 COMMIT_ACK |
| FSM-006 | 终态后新 PROPOSE | HTTP 410/INVALID_MESSAGE，状态不变 |
| FSM-007 | 冲突 COMMIT | 保留首次决定，COMMIT_CONFLICT |
| FSM-008 | 重复 COMMIT | 相同语义证书，不重复资源扣减 |
| FSM-009 | TERMINATE 重复/ACK 丢失 | 同一 decisionDigest，不重复释放 |

## 7. Reliability and Deadline Tests

对每种关键消息分别执行：前 0…B 次物理发送丢失，第下一次成功。

| ID | Scenario | Required result |
|---|---|---|
| REL-001 | PROPOSE 连续丢失 B 次 | 第 B+1 次后继续，attempt 正确 |
| REL-002 | OFFER 连续丢失 B 次 | 不创建第二预留，返回同一 OFFER |
| REL-003 | COMMIT 连续丢失 B 次 | 最终只提交一次 |
| REL-004 | COMMIT_ACK 连续丢失 B 次 | I 最终获得同一证书 |
| REL-005 | 消息乱序 | 不执行越序副作用；SEQUENCE_GAP/恢复 |
| REL-006 | `t0 + budget*H = D` 边界 | 在 D 前或等于 D 完成，按时间精度规则判定 |
| REL-007 | 准入不等式失败 1 ms | 必须拒绝，不得乐观进入 |
| REL-008 | commitBy 后 COMMIT | 拒绝，不提交 |
| REL-009 | 假设成立且资源不可行 | D 前同一失败终态 |
| REL-010 | COMMITTING 后故意突破 B/Δ | RECOVERY_REQUIRED，不回滚或产生失败决定 |

## 8. Resource Tests

| ID | Scenario | Required invariant |
|---|---|---|
| RES-001 | 单协商可行资源 | OFFER 的预留匹配 proposal |
| RES-002 | 两个并发协商争抢同一容量 | 至多一个成功，永不超售 |
| RES-003 | 变化率达到声明 γ | 已确认分配仍满足 Cminus |
| RES-004 | 变化率超过 γ | 检测假设违反；停止新保证 |
| RES-005 | 旧 resourceVersion | RESOURCE_STATE_STALE |
| RES-006 | 旧 fencingToken | RESERVATION_EXPIRED/CONFLICT，无提交 |
| RES-007 | leaseValidUntil 早于执行结束 | 不得 OFFER/CONFIRM |
| RES-008 | OFFER 发送前进程重启 | 恢复后至多一个预留和同一 OFFER |
| RES-009 | 原子提交后、ACK 前重启 | 返回同一证书，资源保持 COMMITTED |

## 9. HTTP Binding Tests

| ID | Scenario | Required result |
|---|---|---|
| HTTP-001 | 获取 `/.well-known/rdinp` | 返回合规 ProtocolProfile |
| HTTP-002 | path/body negotiationId 不同 | 400 INVALID_MESSAGE |
| HTTP-003 | header/body idempotencyKey 不同 | 400 INVALID_MESSAGE |
| HTTP-004 | RDINP-Delivery-Attempt 递增且正文相同 | 幂等处理 |
| HTTP-005 | attempt 变化同时正文变化 | VERSION_CONFLICT/签名失败 |
| HTTP-006 | 超 maxMessageBytes | 413 |
| HTTP-007 | 未认证写接口 | 401 |
| HTTP-008 | 错误角色提交消息 | 403 |
| HTTP-009 | ETag/If-None-Match | 未变化返回 304 |
| HTTP-010 | SSE 中断后恢复 | Snapshot/STATUS 得到同一持久化状态 |

## 10. Interoperability Matrix

至少应完成：

1. 实现 A 的 Initiator 对实现 B 的 Responder；
2. 实现 B 的 Initiator 对实现 A 的 Responder；
3. ES256 与 EdDSA 各一组；
4. HTTP/2 必测，HTTP/3 若声明支持则必测；
5. 至少 NETWORK_SLICE 与 COMPUTE 两种资源；
6. 独立校验器验证 CommitCertificate 和 TerminalDecision。

## 11. Mandatory Pass Criteria

实现必须满足：

- 所有适用 ENC、SEC、FSM、REL、RES 和 HTTP 测试 PASS；
- 零冲突提交；
- 零重复副作用；
- 零资源超售；
- 在假设成立的测试中零 deadline 违约；
- 在假设违反测试中保持唯一决定和已提交资源安全。

## 12. Required Implementation Statement

测试报告必须声明：

```text
Implementation name/version:
RDINP roles:
Protocol version:
Bindings:
Security profiles:
Resource types:
Maximum Rmax:
Maximum message bytes:
Guaranteed bounds (B, Delta, Pi, rho, epsilon):
Persistence model:
Resource ledger isolation level:
Optional features:
Known limitations:
Test suite version and hash:
```
