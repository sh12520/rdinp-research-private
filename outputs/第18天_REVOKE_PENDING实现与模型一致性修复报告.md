# 第18天：REVOKE_PENDING实现与模型一致性修复报告

## 1. 今日目标

修复第17天组合形式模型发现的跨层竞态：资源方已签发OFFER，但在收到COMMIT之前收到Profile破坏性撤销时，不能根据本地“尚未提交”立即释放Reservation，因为COMMIT可能已经在有界无线链路中。

目标是让SQLite参考实现、接口副作用矩阵、崩溃恢复测试和组合TLA+模型采用同一套撤销语义。

## 2. 实现变更

### 2.1 协商持久化字段

`negotiations`新增：

| 字段 | 作用 |
|---|---|
| `commit_by` | 发起方允许签发COMMIT的最晚时间 |
| `reservation_until` | 资源方允许接收合法COMMIT的最后时间 |
| `pending_revoke_scope` | 记录触发待决状态的撤销范围 |

初始化逻辑包含向旧SQLite表添加缺失列的迁移，并用原`deadline`为旧记录提供保守默认值。

### 2.2 REVOKE_PENDING状态

对于`ALL_NON_COMMITTED`和`EMERGENCY_ALL`：

```text
ACTIVE Profile → REVOKED
新准入 → 关闭
活跃 RESERVED → REVOKE_PENDING
tentative资源 → 保持隔离
```

若撤销到达时接收窗口已经关闭，才可以立即转为REJECTED并释放资源。

### 2.3 待决期间COMMIT

`commit()`现在同时接受`RESERVED`和`REVOKE_PENDING`，并验证：

```text
signedAt ≤ commitBy
arrivalTime ≤ reservationUntil
```

满足条件时：

- `ALL_NON_COMMITTED`待决协商进入CONFIRMED；
- `EMERGENCY_ALL`待决协商提交资源后进入RECOVERY_REQUIRED；
- tentative原子转为committed；
- `commit_persisted=true`。

### 2.4 到期释放

新增`expire_pending(now)`：只处理`now > reservationUntil`且尚未提交的待决协商，将其转为REJECTED并释放tentative。重复调用返回零条处理记录、零资源副作用。

## 3. 关键安全结果

### 3.1 防止资源重复分配

测试构造80单位待决资源，然后安装新Profile重新开放准入。新的21单位请求因可用容量只有20而被拒绝，20单位请求可以准入，最终tentative恰好为100，没有超卖。

这证明旧Profile的待决Reservation即使已经不是Profile Head，仍然必须参与全局容量计算。

### 3.2 COMMIT窗口边界

| 情况 | 结果 |
|---|---|
| COMMIT在`commitBy`前签发且在`reservationUntil`前到达 | 接受 |
| `signedAt > commitBy` | `COMMIT_WINDOW_CLOSED` |
| 到达时间晚于`reservationUntil` | `COMMIT_WINDOW_CLOSED` |
| 窗口关闭后执行到期扫描 | REJECTED并释放tentative |

### 3.3 紧急撤销不回滚提交

EMERGENCY_ALL待决期间收到合法COMMIT时，资源仍从tentative转为committed，但协商状态为RECOVERY_REQUIRED。该状态明确表示外部保障条件发生变化，同时保留已经形成的唯一提交决定。

## 4. 测试结果

| 验证集 | 结果 |
|---|---|
| Profile生命周期单元测试 | 17/17通过 |
| 生命周期端到端场景 | 4/4通过 |
| Schema正反测试 | 全部通过 |
| 接口/OpenAPI一致性 | 16/16通过；14个向量符合预期 |
| 进程崩溃恢复 | 14/14通过 |
| 组合TLA+模型 | 2个正向配置通过，4个负向缺陷被捕获 |

新增的三个到期崩溃点分别位于：状态写入后、账本/审计写入后且COMMIT前、数据库COMMIT后。结果表明提交前崩溃会完整恢复为REVOKE_PENDING，提交后崩溃只释放一次。

## 5. 状态机修订

```text
RESERVED
  ├─ 合法COMMIT → CONFIRMED
  ├─ NEW_ADMISSIONS_ONLY → RESERVED
  └─ ALL_NON_COMMITTED / EMERGENCY_ALL → REVOKE_PENDING

REVOKE_PENDING
  ├─ 窗口内合法COMMIT + ALL_NON_COMMITTED → CONFIRMED
  ├─ 窗口内合法COMMIT + EMERGENCY_ALL → RECOVERY_REQUIRED
  └─ now > reservationUntil → REJECTED + release(tentative)
```

## 6. 与组合模型的一致性

形式模型与实现现在共同满足：

- Profile更新不改变在途固定摘要；
- 撤销立即关闭新准入；
- 活跃接收窗口中的Reservation不被提前释放；
- 在途COMMIT不会被Profile撤销取消；
- 窗口到期后资源有界释放；
- 已提交资源在紧急撤销下不回滚；
- 待决资源持续参与容量隔离。

因此，第17天报告中记录的模型—实现差异已经关闭。

## 7. 限制

- 未建模真实签名验证和密钥撤销；
- `admit()`未显式传入窗口时使用deadline作为保守默认值，正式绑定必须从OFFER计算并持久化精确值；
- 到期处理目前由显式扫描触发，生产系统需要持久化调度器或数据库任务；
- 单SQLite节点不能代表复制数据库脑裂和领导者切换；
- 尚未用大规模随机/有界无线实验测量待决机制的资源占用代价。

## 8. 下一步

下一步进入无线实验框架：在现有V0.3模拟器中加入Profile更新、三种撤销和REVOKE_PENDING事件，建立A2A式请求—响应、超时重试、无待决保护RDINP和完整RDINP四组对照，输出截止成功率、确定性终止率、结果不一致率、资源超卖率与消息开销。
