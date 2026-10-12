# RDINP Initial Registries — draft-00

本文档定义 RDINP/1.0 候选标准的初始注册表。所有注册均为草案内临时分配；在标准组织建立正式注册机制前，不构成 IANA 注册。

## 1. Registration Policy

| Registry | Proposed policy |
|---|---|
| Message Type | Standards Action；实验值允许 Specification Required |
| Error Code | Specification Required + Expert Review |
| Resource Type | Specification Required + Expert Review |
| Security Profile | Standards Action 或 IETF Review |
| Extension URI | Specification Required；URI 所有者维护稳定规范 |

每个新条目必须提供：名称、语义、允许方向、前置条件、状态副作用、失败行为、安全影响、兼容性影响和公开稳定规范。

## 2. Message Type Registry

| Token | Sender | Receiver | Critical | Reference |
|---|---|---|---:|---|
| PROPOSE | INITIATOR | RESPONDER | Yes | draft-rdinp-00 §8, §10.1 |
| COUNTER | RESPONDER | INITIATOR | Yes | §8, §10.2 |
| OFFER | RESPONDER | INITIATOR | Yes | §8, §10.3 |
| COMMIT | INITIATOR | RESPONDER | Yes | §8, §10.4 |
| COMMIT_ACK | RESPONDER | INITIATOR | Yes | §8, §10.4–10.5 |
| ABORT_REQUEST | INITIATOR | RESPONDER | Yes | §8, §10.6 |
| TERMINATE | RESPONDER | INITIATOR | Yes | §8, §10.6 |
| TERMINATE_ACK | INITIATOR | RESPONDER | Yes | §8, §10.6 |
| STATUS_QUERY | Either | Peer | Yes | §8, §11.4 |
| STATUS_RESPONSE | Either | Peer | Yes | §8, §11.4 |

未知 Message Type 在 1.0 核心中必须产生 PROFILE_MISMATCH，不能被静默忽略。

## 3. Error Code Registry

| Token | Meaning | Retry class | Terminal default |
|---|---|---|---|
| INVALID_MESSAGE | 语法、Schema、方向或状态语义无效 | Never | REJECTED |
| AUTHENTICATION_FAILED | 通道或主体认证失败 | Policy | None/REJECTED |
| AUTHORIZATION_FAILED | 主体无权执行操作 | Never | REJECTED |
| SIGNATURE_INVALID | 对象签名或 payloadDigest 无效 | Never | REJECTED |
| REPLAY_DETECTED | nonce/序号/幂等重放 | Cached only | Preserve existing |
| SEQUENCE_GAP | 发现发送方序号或因果链缺口 | Recovery | None |
| VERSION_CONFLICT | 同一 ID/幂等键绑定不同摘要或版本 | New object only | REJECTED |
| PROFILE_MISMATCH | 协议、安全或保证 Profile 无交集 | Never | REJECTED |
| DEADLINE_UNSATISFIABLE | 无法在 deadline 内完成最坏路径 | Never | REJECTED |
| ROUND_LIMIT_EXCEEDED | 达到最大提议轮数 | Never | REJECTED |
| MESSAGE_BUDGET_EXCEEDED | 达到逻辑消息或物理发送预算 | Never | REJECTED/EXPIRED |
| RESOURCE_INFEASIBLE | 硬资源约束无可行解 | New proposal | REJECTED |
| RESOURCE_STATE_STALE | 资源快照超出有效期 | New snapshot | None |
| RESERVATION_CONFLICT | 原子预留与其他事务冲突 | New reservation | REJECTED |
| RESERVATION_EXPIRED | 暂态预留已过期 | New negotiation | EXPIRED |
| COMMIT_CONFLICT | 同一协商出现冲突提交 | Never | Preserve first |
| NETWORK_ASSUMPTION_VIOLATED | 实测网络/恢复超出声明边界 | No core retry | RECOVERY_REQUIRED |
| INTERNAL_ERROR | 未分类实现故障 | Remaining-budget dependent | REJECTED/RECOVERY_REQUIRED |

Retry class：`Never` 表示同一消息不应以新语义重试；`Cached only` 表示只能获得缓存结果；`Recovery` 表示可用 STATUS；`New object` 表示必须生成新 proposal/resourceVersion/reservation。

## 4. Resource Type Registry

| Token | Description | Minimum semantic requirements |
|---|---|---|
| RADIO_SPECTRUM | 频谱、时频资源、波束或无线承载 | 频段/资源 ID、带宽或块数、时间窗口、位置/小区可选 |
| NETWORK_SLICE | 确定性网络切片或传输服务 | 带宽、时延、抖动、丢包/可靠性和路径域 |
| COMPUTE | CPU/GPU/NPU/加速器算力 | 可比较计算单位、调度窗口、节点/池 ID |
| MEMORY | 运行内存 | 容量、节点/池 ID、租约窗口 |
| STORAGE | 持久或临时存储 | 容量、吞吐/IOPS 可选、区域和租约窗口 |
| ENERGY | 能量或功率预算 | 能量/功率单位、时间窗口、设备/池 ID |
| SENSING | 感知设备或观测能力 | 模态、精度/分辨率、采样率、位置和时间窗口 |

新资源类型必须定义：计量单位、容量下界计算、预留原子性、租约含义和不可行判定。

## 5. Security Profile Registry

| Token | Status | Algorithms | Canonicalization | Reference |
|---|---|---|---|---|
| JCS-JWS-AUTHENTICATED-V1 | Mandatory-to-implement | ES256, EdDSA | RFC 8785 JCS | draft-rdinp-00 §6.6, §17 |

算法弃用、密钥长度和曲线要求由部署安全策略与后续标准更新确定。`none` 算法禁止注册。

## 6. Extension URI Registry

| URI | Critical | Description |
|---|---:|---|
| urn:rdinp:extension:1.0 | Yes | RDINP 1.0 core capability declaration |

扩展 URI 必须稳定、全局唯一并解析或指向公开规范。未知 critical 扩展必须拒绝。

## 7. Proposed Media Type Registration

```text
Type name: application
Subtype name: rdinp+json
Required parameters: version
Optional parameters: none in version 1.0
Encoding considerations: binary (UTF-8 JSON)
Security considerations: draft-rdinp-00 Section 17
Interoperability considerations: strict JSON Schema and version rules apply
Published specification: draft-rdinp-00
Applications that use this media type: autonomous agent negotiation systems
Fragment identifier considerations: JSON Pointer when used with schemas
Additional information: none
Person and email address: to be supplied by submitting organization
Intended usage: COMMON
Restrictions on usage: none
Author: to be supplied
Change controller: designated standards organization
```

## 8. Proposed Well-Known URI Registration

```text
URI suffix: rdinp
Change controller: designated standards organization
Specification document: draft-rdinp-00 Section 12
Related information: returns a static RDINP protocol profile, not live resources
```
