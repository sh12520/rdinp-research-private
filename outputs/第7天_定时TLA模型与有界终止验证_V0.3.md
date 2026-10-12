# 第7天成果：定时 TLA+ 模型与有界终止验证 V0.3

**课题：** 面向 6G 智能体网络的意图协商协议与机制设计  
**日期：** 2026-09-08  
**承接问题：** 第6天发现 I 已持久化 COMMIT、R 却先超时释放的竞态

## 1. 本日结论

已把 `HIR/HRI`、`commitBy`、`reservation.validUntil`、截止时间 D、逻辑消息预算和物理发送预算写入新的定时 TLA+ 模型。

在对称 Profile 和上下行不对称 Profile 中，TLC 完整遍历后均满足：

- COMMIT 后不再形成失败决定；
- 资源预留、提交和终局证据一致；
- 逻辑消息与物理发送不超预算；
- 到 D 时 I 与 R 持有相同的成功证书或失败决定；
- 在弱公平进度假设下，最终到达 D 且已共同终局。

将预留保持窗口从 `HIR` 缩短为 `HIR-1`，并故意绕过 I 侧最坏送达守卫后，TLC 再次复现 COMMIT—超时竞态。因此，以下关系不是实现建议，而是当前保证模型的必要守卫：

```text
commitBy = D - HIR - HRI
reservation.validUntil = D - HRI
reservation.validUntil - commitBy = HIR
```

## 2. 定时抽象

### 2.1 单条逻辑消息

沿用第4天定义：

```text
HIR = BIR·rhoI + DeltaIR + PiR + 2epsilon
HRI = BRI·rhoR + DeltaRI + PiI + 2epsilon
```

模型没有逐次模拟第 1、2、… 次无线发送，而是让一次 I→R 逻辑消息的完成延迟非确定地取 `1..HIR`，物理尝试数取 `1..BIR+1`；R→I 同理。这等价于检查所有界内早到时刻和最坏到达时刻，同时保持状态空间可控。

### 2.2 时间推进

- 在途消息每次 Tick 将 `remainingDelay` 减 1；
- `remainingDelay=1` 时，下一步把时间加 1 并原子完成接收处理；
- 已准入的启动、R 评估后报价、I 收到报价后的选择属于 urgent 动作，不允许空耗时间；
- `WF_vars(Next)` 表示持续可执行的协议进度最终会发生，对应处理时间已经被 Pi 有界的假设。

这种写法避免出现“时间已经到 D，但 D 时刻到达的 ACK 尚未被处理”的人工中间状态。

## 3. 成功与失败路径

### 3.1 成功

```text
PROPOSE --HIR--> OFFER --HRI--> COMMIT --HIR--> COMMIT_ACK --HRI-->
```

本模型无 COUNTER、无恢复查询，因此：

```text
Tsuccess <= 2HIR + 2HRI
Mlogic = 4
NtxIR <= 2(BIR+1)
NtxRI <= 2(BRI+1)
```

### 3.2 I 拒绝 OFFER

```text
PROPOSE --HIR--> OFFER --HRI--> ABORT_REQUEST --HIR--> ABORT_DECISION --HRI-->
```

该路径与成功路径使用相同的时间和消息上界，所以同一准入预算可以覆盖共同成功与共同失败。

## 4. 关键时间守卫

| 时点 | 规范性条件 | 不满足时的行为 |
|---|---|---|
| R 创建 OFFER | `now+HRI<=commitBy` | 不得预留并发送一个已无法提交的 OFFER |
| I 持久化 COMMIT | `now<=commitBy` 且 `now+HIR<=validUntil` | 不持久化 COMMIT；转安全失败路径 |
| R 接受 COMMIT | `signedAt<=commitBy` 且 `processedAt<=validUntil` | 不提交资源 |
| R 到期释放 | 到达 `validUntil` 且没有及时 COMMIT | 原子释放并持久化唯一失败决定 |
| 同时刻冲突 | 合法 COMMIT 在 `validUntil` 完成处理 | COMMIT 优先于超时事务，只能形成一个终局 |
| 到 D | `now=D` | 双方必须持有同一终局证据 |

“同一逻辑时刻 COMMIT 优先”必须由实现中的单资源事务序列、事件优先级或等价 CAS 条件落实，不能依赖线程调度碰运气。

## 5. TLC 结果

| 配置 | 参数摘要 | 生成状态 | 不同状态 | 深度 | 结果 |
|---|---|---:|---:|---:|---|
| `RDINP_timed.cfg` | `HIR=2,HRI=2,D=8,commitBy=4,validUntil=6` | 752 | 508 | 12 | 10 项不变量和活性性质通过 |
| `RDINP_timed_asymmetric.cfg` | `HIR=4,HRI=3,D=14,commitBy=7,validUntil=11` | 6,244 | 3,799 | 18 | 10 项不变量和活性性质通过 |
| `RDINP_timed_short_lease.cfg` | `validUntil=5` 且启用不安全 COMMIT | 564 | 372 | 10 | 预期违反 `NoAbortAfterPersistedCommit` |

两组正向配置均为 `0 states left on queue`，且 TLC 完成 temporal properties 检查。

## 6. 负向反例

最坏轨迹为：

```text
t=0  I 发 PROPOSE，选择 I→R 最大延迟 2
t=2  R 收到 PROPOSE 并发 OFFER，选择 R→I 最大延迟 2
t=4  I 收到 OFFER，在不安全模式下发送 COMMIT，选择最大延迟 2
t=5  短租约已经到期，R 先释放资源并形成 ABORT_DECISION
t=6  原 COMMIT 本应完成，但已与 R 的失败决定冲突
```

此时 `commitPersisted=TRUE ∧ abortDecided=TRUE`，直接违反 COMMIT 不可失败性质。正向模型通过以下两层约束排除该轨迹：

1. I 发送前检查 `now+HIR<=reservation.validUntil`；
2. 正确 Profile 保证 `reservation.validUntil-commitBy=HIR`。

## 7. 对协议接口的直接修改

### OFFER 必须携带并由 R 签名

```json
{
  "commitBy": "absolute-time",
  "reservation": {
    "reservationId": "...",
    "validUntil": "absolute-time"
  },
  "timingProfileDigest": "sha-256 digest"
}
```

### COMMIT 必须携带

```json
{
  "offerDigest": "...",
  "reservationId": "...",
  "signedAt": "absolute-time"
}
```

R 必须检查 COMMIT 引用、签发时间、处理时间和预留事务版本。所有字段都应进入被签名的 canonical payload，防止攻击者延长租约或修改 commitBy。

## 8. 研究上可以声称什么

当前可以准确表述为：

> 在单轮双边协商的有限定时模型中，若两个方向满足声明的 H 上界，协议采用给定 commitBy/validUntil 关系、发送守卫、同刻裁决优先级和弱公平本地进度，则 TLC 对两个参数实例的全部可达状态检查表明，资源与终局安全性成立，且双方在 D 前共同终止；缩短租约并移除发送守卫会产生可复现反例。

当前不能写成“已经证明任意规模 6G 网络中的确定性协商”。模型尚未包含多轮 COUNTER、状态恢复、多协商资源竞争与时间模型的组合、节点崩溃和动态容量下降。

## 9. 第7天验收

- 第6天 COMMIT—超时反例已由可执行时间守卫排除；
- 已验证对称与上下行不对称 Profile；
- 已同时检查安全性、截止时间状态和活性；
- 已检查逻辑消息与物理发送预算；
- 已用短租约负向对照证明发送守卫的必要性；
- 已形成可直接进入 Schema/OpenAPI 的字段和守卫表；
- 下一步应做 **第8天：把 V0.3 时间字段和语义约束正式写入 JSON Schema/OpenAPI，并实现跨字段验证器与正反测试。**
