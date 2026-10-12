# RDINP DB-C2PC 分布式恢复形式模型

本目录把第15—17章的恢复契约收敛为一个有限状态 TLA+ 模型。模型覆盖两个参与者、三个固定决定日志副本、2-of-3 法定人数、旧协调者任意前缀、恢复协调者的五个逻辑阶段，以及参与者应用最终决定。

验证目标分为三类：

- 安全性：单一决定、提交有效性、法定人数证据、只学习已选择值、最高已接受值继承、禁止参与者本地超时单方面终止、旧 epoch 隔离；
- 有界恢复：在恢复阶段启动且法定人数可用时，五个逻辑阶段内到达终态；
- 条件活性：法定人数可用并满足模型中的弱公平假设时，所有参与者最终终止。

运行完整回归：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\formal-distributed\Test-DistributedFormal.ps1'
```

结果写入 `results/formal-summary.json`、`results/tlc/*.log` 和 `results/study-manifest.json`。三个正向配置应完整遍历状态空间；四个缺陷开关应分别触发指定安全不变量；单副本可用配置应只触发终止活性反例。

`RecoveryBound = 5` 是 Promise、Choose、Accept、Learn、Apply 五个协议逻辑阶段，不是毫秒数。模型不证明无线链路 WCET、任意分区下活性、拜占庭安全、动态成员关系或生产实现正确性。
