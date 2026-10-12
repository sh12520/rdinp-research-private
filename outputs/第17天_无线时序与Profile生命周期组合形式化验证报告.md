# 第17天：无线时序与Profile生命周期组合形式化验证报告

## 1. 今日目标

将原本分开的两个模型合并：

- V0.3：有界连续丢包、双向时延、有限重传、COMMIT窗口和deadline；
- V0.4：Profile固定、在线更新、三种撤销、有效期和紧急恢复。

组合模型要回答：Profile控制消息与PROPOSE/OFFER/COMMIT/COMMIT_ACK任意交错时，是否仍能在消息预算和deadline内形成一致终态，同时不重绑定Profile、不超卖资源、不回滚COMMIT。

## 2. 模型组成

`RDINP_TimedProfile.tla`显式建模：

1. PROPOSE、OFFER、COMMIT、COMMIT_ACK、ABORT_REQUEST和TERMINATE；
2. 上下行最坏传递时间`HIR`与`HRI`；
3. `CommitBy`、`ReservationUntil`和最终`Deadline`；
4. Profile v1→v2在线更新；
5. `NEW_ADMISSIONS_ONLY`、`ALL_NON_COMMITTED`和`EMERGENCY_ALL`；
6. 协商准入时固定的`pinnedVersion/pinnedDigest`；
7. Profile有效期必须覆盖deadline；
8. 漂移告警不改变生命周期状态；
9. 撤销与在途COMMIT竞态的`revokePending`状态。

## 3. 组合验证的关键发现

### 3.1 “未收到COMMIT”不等于“COMMIT未发送”

假设发起方已经持久化COMMIT并通过无线链路发送，但资源方尚未收到。此时Profile Manager下发`ALL_NON_COMMITTED`：

```text
I：已经越过COMMIT不可逆点
R：数据库中仍显示Reservation=TENTATIVE
```

如果R根据本地`commit_persisted=false`立即释放资源，延迟COMMIT随后到达时只能被拒绝；I却不允许转为失败。更严重的是，释放的资源可能已经分配给其他协商。

所以，资源方不能仅凭本地未观察到COMMIT判断“安全释放”。

### 3.2 安全规则：REVOKE_PENDING

只要已签发OFFER且COMMIT接收窗口尚未关闭，破坏性撤销必须执行：

```text
关闭新准入
→ 标记REVOKE_PENDING
→ 保持TENTATIVE资源和fencingToken
→ 接收窗口内的合法COMMIT仍可完成
→ 窗口关闭仍无COMMIT才释放
```

`EMERGENCY_ALL`期间收到合法COMMIT时，提交决定继续有效，但运行状态进入`RECOVERY_REQUIRED`。

这是组合模型产生的新协议要求：单独检查时序模型或Profile生命周期模型都难以发现该竞态。

## 4. 正向验证结果

### 4.1 对称配置

参数为`Deadline=8`、`HIR=2`、`HRI=2`、`CommitBy=4`、`ReservationUntil=6`，两个Profile均覆盖deadline。

| 指标 | 结果 |
|---|---:|
| 生成状态 | 46,663 |
| 不同可达状态 | 15,904 |
| 状态图深度 | 15 |
| 队列剩余 | 0 |
| 结论 | 安全不变量和活性性质均通过 |

### 4.2 上下行不对称配置

参数为`Deadline=14`、`HIR=4`、`HRI=3`、`CommitBy=7`、`ReservationUntil=11`。

| 指标 | 结果 |
|---|---:|
| 生成状态 | 263,823 |
| 不同可达状态 | 81,400 |
| 状态图深度 | 21 |
| 队列剩余 | 0 |
| 结论 | 安全不变量和活性性质均通过 |

两个正向配置均验证了截止时间最终一致性质：所有公平执行最终在deadline形成双方一致的成功或失败结果。

## 5. 验证性质

组合模型检查15项安全不变量和1项活性性质，包括：

- 时间常量和COMMIT窗口关系正确；
- 在途消息最坏送达时间不跨越deadline；
- Profile Head与准入状态一致；
- 固定Profile引用合法且更新后不变；
- Profile有效期覆盖协商deadline；
- Reservation、资源账本和响应方状态一致；
- 成功与失败决定互斥；
- COMMIT后不得产生失败决定；
- 撤销不能取消已经在途的COMMIT；
- 紧急撤销不能回滚已提交资源；
- 逻辑消息和双向发送次数不超预算；
- deadline时双方结果一致；
- 公平执行最终达到deadline一致状态。

## 6. 负向对照

| 故意缺陷 | 目标不变量 | 最短反例 | 不同状态/深度 | 结果 |
|---|---|---|---:|---|
| UPDATE重绑定在途Profile | `PinnedProfileImmutable` | 准入→更新 | 12 / 3 | 捕获 |
| 撤销取消已发送的在途COMMIT | `InFlightCommitSurvivesRevoke` | 准入→报价→COMMIT→撤销 | 964 / 7 | 捕获 |
| 紧急撤销回滚已提交资源 | `CommittedResourceNeverRolledBack` | 准入→报价→提交→撤销 | 1,656 / 8 | 捕获 |
| 短有效期Profile仍允许准入 | `PinnedValidityCoversDeadline` | 准入 | 2 / 2 | 捕获 |

四个负向配置均以TLC退出码12结束，并出现指定不变量违反，说明正向检查不是空洞断言。

## 7. 模型—实现差异及修复状态

第17天检查时，V0.4 SQLite实现对`ALL_NON_COMMITTED`和`EMERGENCY_ALL`采用：

```text
所有RESERVED立即REJECTED并释放tentative
```

该行为没有表示“可能已有COMMIT在途”的不确定窗口，因此不满足组合模型新增的`REVOKE_PENDING`规则。

第18天已经完成修复：

- 协商记录新增`commit_by`、`reservation_until`和`pending_revoke_scope`；
- 破坏性撤销将活跃Reservation标记为`REVOKE_PENDING`并保持tentative；
- 窗口内合法COMMIT仍可完成；紧急撤销下进入`RECOVERY_REQUIRED`；
- 到期扫描原子释放资源且可重复执行；
- 生命周期17/17、接口16/16、崩溃恢复14/14通过。

## 8. 可复现方法

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\formal-combined\Test-CombinedFormal.ps1'
```

预期结果为两个正向配置完成全状态搜索，四个负向配置分别由目标不变量捕获，回归脚本最终退出0。

## 9. 局限

当前模型仍是有限状态实例：

- 单个协商、两个Profile版本、最多一次更新和一次撤销；
- 使用合成最坏送达时间，没有逐包信道状态；
- Profile控制操作被抽象为本地原子动作；
- 没有建模多个Profile Manager及控制消息共识；
- 没有证明任意参数规模，只证明选定实例的完整状态空间。

## 10. 下一步

模型—实现差异已经修复。下一步开始大规模无线实验：

1. 把Profile更新、撤销和到期事件接入网络模拟器；
2. 扫描有界连续丢包、时延不对称、资源负载和撤销时刻；
3. 对比普通请求—响应、仅超时重试和完整RDINP；
4. 统计截止成功率、确定性终止率、结果不一致率、超卖率及消息开销。
