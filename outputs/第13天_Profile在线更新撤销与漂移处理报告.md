# 第13天成果：Profile在线更新、撤销与漂移处理

**日期：** 2026-09-09  
**输入：** RDINP V0.3协商协议、第12天Profile校准证据  
**输出版本：** 6G-RDINP V0.4 Draft控制面

## 1. 完成结果

已完成Profile生命周期控制协议草案、JSON Schema、OpenAPI接口、SQLite参考实现、状态—副作用矩阵和自动回归。

新增消息：

```text
PROFILE_UPDATE
PROFILE_REVOKE
PROFILE_ACK
```

验证结果：

- 生命周期单元测试：12/12通过；
- 端到端生命周期场景：4/4通过；
- PROFILE_UPDATE、PROFILE_REVOKE、PROFILE_ACK三个消息样例全部通过Schema；
- 错误角色和“经验保障冒充确定性保障”两个负例均被Schema拒绝；
- 资源账本在所有撤销范围下保持不超卖；
- 紧急撤销不会回滚已持久化COMMIT。

## 2. 本日解决的问题

第12天证明Profile中的连续丢包界`B`可能因为模型失配、时间漂移或有限样本而失效。第13天进一步回答：

> 当Profile在线更新、过期或撤销时，怎样保证新协商使用新版本、在途协商不被静默改写、旧版本不能回放、未提交资源能够安全释放，而且已提交结果不会被错误回滚？

核心方案是“Profile Head + 协商固定版本 + 有范围撤销 + 单调控制序列 + 摘要因果链”。

## 3. Profile版本模型

Profile Consumer持久化：

```text
profileHead = (
    profileId,
    currentVersion,
    currentDigest,
    lastControlSequence,
    admissionOpen
)
```

每次协商准入时持久化：

```text
negotiationProfile = (
    profileId,
    pinnedVersion,
    pinnedDigest,
    deadline
)
```

更新必须同时满足：

```text
newVersion = currentVersion + 1
controlSequence > lastControlSequence
previousProfileDigest = currentProfileDigest
```

更新成功后：

- 当前Head指向新版本；
- 旧版本标记为`SUPERSEDED`；
- 新协商固定新版本；
- 已准入协商继续使用原来的`pinnedVersion/pinnedDigest`。

## 4. 撤销语义

| 撤销范围 | 新准入 | RESERVED协商 | 已提交协商 | 账本处理 |
|---|---|---|---|---|
| NEW_ADMISSIONS_ONLY | 阻止 | 继续 | 不变 | 无 |
| ALL_NON_COMMITTED | 阻止 | REJECTED | 不变 | 释放tentative |
| EMERGENCY_ALL | 阻止 | REJECTED | RECOVERY_REQUIRED | 释放tentative，保留committed |

### 4.1 为什么不能回滚COMMIT

COMMIT持久化以后，响应方可能已经开始实际资源配置，发起方也可能已经收到或即将收到COMMIT_ACK。此时把状态改回REJECTED会产生两个不同的权威终局。

所以紧急撤销只能执行：

```text
CONFIRMED → RECOVERY_REQUIRED
committed资源保持不变
```

后续使用补偿、迁移、重新协商或人工恢复，而不是假装提交从未发生。

## 5. 漂移检测与授权分离

实现了滑动窗口`BurstDriftDetector`。当观察到：

```text
observedConsecutiveLosses > selectedLossBound
```

检测器产生带摘要的`PROFILE_DRIFT_ALERT`。

但告警满足：

```text
advisoryOnly = true
```

它只写入审计日志，不能直接关闭Profile。只有通过身份认证并具有Profile Manager权限的`PROFILE_REVOKE`才能产生生命周期副作用。

这样可以防止普通遥测节点、被攻陷的检测器或偶发异常直接大规模终止协商。

## 6. 安全顺序

控制面处理顺序固定为：

```text
认证与授权
→ 协议版本、摘要和时效验证
→ 幂等缓存查询
→ 版本/序列/因果链验证
→ 生命周期与资源事务
→ 持久化PROFILE_ACK和审计日志
```

安全复核中发现：如果先读取幂等缓存、再认证，未认证攻击者可能使用已知`messageId`获得缓存ACK并探测Profile状态。参考实现已经改为“认证先于缓存”，并加入专门回归测试。

## 7. 保障等级接入

准入接口区分：

```text
LOWER_LAYER_DETERMINISTIC
EMPIRICAL_PROBABILISTIC
```

当请求确定性服务时：

- Profile必须标记`eligibleForDeterministicAdmission=true`；
- 校准证据必须属于`LOWER_LAYER_DETERMINISTIC`；
- 必须存在非空的`lowerLayerContractId`；
- Profile有效期必须覆盖协商deadline。

经验Profile可以服务概率型请求，但不能被静默用于确定性请求。

## 8. 自动测试覆盖

12项测试包括：

1. 更新只影响新协商；
2. 重复更新幂等重放原ACK；
3. 版本降级和摘要链错误被拒绝；
4. 经验Profile不能处理确定性请求；
5. Profile有效期必须覆盖协商截止时间；
6. `NEW_ADMISSIONS_ONLY`保留已准入协商；
7. `ALL_NON_COMMITTED`只释放未提交资源；
8. `EMERGENCY_ALL`不回滚COMMIT；
9. 漂移告警没有直接控制权限；
10. 未认证撤销不改变状态；
11. 未认证重复消息不能读取缓存ACK；
12. 进程重启后Head和控制序列继续有效。

四条端到端轨迹：

- update_pins_inflight；
- revoke_new_admissions_only；
- emergency_no_commit_rollback；
- drift_authority_separation。

## 9. 接口与产物

| 文件 | 用途 |
|---|---|
| `PROFILE生命周期与漂移处理规范_V0.4草案.md` | 消息、状态、撤销范围与安全规范 |
| `profile-control.schema.json` | 三类完整控制消息Schema |
| `openapi.yaml` | Profile控制HTTP接口 |
| `Profile控制消息_状态_副作用矩阵_V0.4.csv` | 操作、状态和账本副作用矩阵 |
| `reference/profile_lifecycle.py` | SQLite生命周期参考实现 |
| `reference/test_profile_lifecycle.py` | 12项行为测试 |
| `reference/scenario-output/*.json` | 合法消息和状态轨迹 |

## 10. 复现

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\reference\Test-ProfileLifecycle.ps1'
```

预期末尾：

```text
Ran 12 tests
OK
summary: 4/4 scenarios passed
[Schema passed] profile_update.json
[Schema passed] profile_revoke.json
[Schema passed] profile_ack.json
[Schema negative tests passed] role and assurance conflicts rejected.
RDINP V0.4 draft profile lifecycle regression passed.
```

## 11. 当前限制

- 实际签名仍是开发占位符；
- 漂移检测仅实现连续丢包越界告警，没有变点检测和误报统计；
- 没有实现Profile Manager集群的一致性；
- 没有将V0.4控制面并入V0.3正式协商Schema；
- 还没有形式化验证“Profile状态×协商状态×撤销范围”的所有交错；
- OpenAPI当前只定义HTTP+JSON绑定。

## 12. 下一步

第14天进入V0.4形式化验证：建立Profile Head、版本、固定摘要、协商状态、提交不可逆点和三种撤销范围的TLA+模型。重点验证：

- 版本单调；
- 在途Profile不可变；
- 无旧版本重新准入；
- 撤销后无新准入；
- COMMIT不回滚；
- 资源不超卖；
- 重复/乱序控制消息不产生第二次副作用。
