# 第8天成果：JSON Schema、OpenAPI与语义验证 V0.3

**日期：** 2026-09-08  
**承接成果：** 第7天定时TLA+模型  
**目标：** 将已经验证的时间守卫转化为协议字段、接口约束和自动测试

## 1. 完成结果

已建立独立的 `6g-rdinp-v0.3` 接口包，并将第7天的定时性质映射到三层制品：

```text
TLA+性质
  ↓
JSON Schema字段和局部结构约束
  ↓
跨消息语义验证器
  ↓
OpenAPI HTTP绑定与错误语义
```

自动测试共25项：

- 1条完整合法PROPOSE→OFFER→COMMIT轨迹；
- 6条Schema结构负例；
- 18条跨字段语义负例；
- 25项实际结果均与预期一致。

## 2. V0.3关键数据变化

### 2.1 方向网络Profile

V0.2接口包只有一组对称参数，无法表达6G上下行差异。V0.3改为：

```json
{
  "timingProfileId": "profile-urllc-01",
  "initiatorToResponder": {
    "maxOneWayDelayMs": 20,
    "maxConsecutiveLosses": 2,
    "retryIntervalMs": 25,
    "maxReceiverProcessingTimeMs": 10
  },
  "responderToInitiator": {
    "maxOneWayDelayMs": 25,
    "maxConsecutiveLosses": 1,
    "retryIntervalMs": 30,
    "maxReceiverProcessingTimeMs": 12
  },
  "maxClockSkewMs": 1
}
```

验证器据此计算：

```text
HIR = BIR·rhoI + DeltaIR + PiR + 2epsilon
HRI = BRI·rhoR + DeltaRI + PiI + 2epsilon
```

### 2.2 OFFER

OFFER必须同时携带：

- `commitBy`；
- `reservation.validUntil`；
- `reservation.leaseValidUntil`；
- `timingProfileDigest`；
- reservationId、proposalId、resourceVersion和fencingToken。

其中 `validUntil` 是暂态预留接受COMMIT的截止时刻，`leaseValidUntil` 是成功提交后业务使用资源的租约结束时刻，二者不能混用。

### 2.3 COMMIT

COMMIT新增：

- `signedAt`；
- `timingProfileDigest`。

并继续绑定：

- offerMessageId和offerDigest；
- proposalId和intentDigest；
- reservationId和fencingToken。

## 3. 结构约束和语义约束的边界

JSON Schema可以检查：

- V0.3版本常量；
- 字段必填、格式和枚举；
- UUID、摘要和时间字符串格式；
- 签名scope；
- payload未知字段拒绝。

JSON Schema不能可靠表达跨消息和时间算术，所以验证器负责：

```text
deadline-createdAt >= (Rmax+Qmax+1)(HIR+HRI)
maxLogicalMessages >= 2(Rmax+Qmax+1)
maxTransmissionsIR >= (Rmax+Qmax+1)(BIR+1)
maxTransmissionsRI >= (Rmax+Qmax+1)(BRI+1)

commitBy <= D-HIR-HRI
reservation.validUntil-commitBy >= HIR
reservation.validUntil <= D-HRI
signedAt <= commitBy
signedAt+HIR <= reservation.validUntil
```

同时检查三个消息的角色、negotiationId、intentId、deadline、Profile摘要、消息摘要、预留ID和fencingToken一致。

## 4. 测试覆盖

| 类别 | 数量 | 代表性错误 |
|---|---:|---|
| 合法轨迹 | 1 | 全部结构和语义通过 |
| 结构负例 | 6 | 缺Profile摘要、错误版本、缺signedAt、缺签名scope、未知字段 |
| 预算负例 | 5 | 截止时间、逻辑消息、IR/RI/总发送预算不足 |
| 时间窗口负例 | 4 | commitBy过晚、预留窗口过短、释放过晚、OFFER有效期不一致 |
| Profile/因果绑定负例 | 6 | Profile摘要、reservationId、offerDigest、previousDigest不一致 |
| 身份和协商绑定负例 | 3 | 角色方向、createdAt/signedAt、deadline不一致 |

测试过程中发现PowerShell 7的 `ConvertFrom-Json` 会自动把RFC 3339字符串转换为本地DateTime，可能丢失原始毫秒/时区表达。验证器已固定使用 `-DateKind String`，然后显式转换为UTC `DateTimeOffset`，避免时间守卫被错误计算。

## 5. OpenAPI变化

- API版本升级为0.3.0；
- server、media type和Schema引用全部升级到V0.3；
- 在API根扩展中公布HIR/HRI、commitBy和预留释放公式；
- 明确同一逻辑时刻合法COMMIT优先于超时释放；
- 422响应明确表示跨字段时间、预算、因果或资源语义失败；
- HTTP 200/202仍然只是传输接收结果，不能替代COMMIT_ACK或失败决定。

## 6. 验收证据

运行：

```powershell
& '.\outputs\6g-rdinp-v0.3\Validate-RdinpV03.ps1'
```

结果：

```text
Cases: 25
Passed: 25
Failed: 0
```

此外：

- Schema、合法轨迹和Profile均通过JSON解析；
- PROPOSE、OFFER和COMMIT分别通过V0.3 Schema；
- Profile通过 `ProtocolProfile` 子Schema；
- OpenAPI中的30处外部Schema引用全部指向V0.3文件。

## 7. 尚未完成

- 示例摘要和签名是格式占位符，尚未做真实JCS和签名验证；
- 当前语义验证器输入是关联轨迹，不是在线持久化状态；
- COMMIT_ACK、失败终局和STATUS恢复的跨消息测试还需扩展；
- OpenAPI已完成版本和外部引用一致性检查，但尚未使用专用OpenAPI语义linter，也未连接真实服务实现；
- 动态发现继续推迟。

## 8. 下一步

进入第9天：实现I/R最小参考程序、资源账本、幂等记录和三个原子事务。代码必须复用本日Schema与语义规则，使TLA+、接口定义和运行行为形成闭环。
