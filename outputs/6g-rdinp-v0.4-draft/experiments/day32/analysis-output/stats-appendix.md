# Day32证据与统计附录

## 精确门禁结果

| 证据组 | 分析单位 | 通过 | 失败 | 结论用途 |
|---|---|---:|---:|---|
| Day32精化义务 | 命名测试 | 8/8 | 0 | 模型性质到实现行为映射 |
| Day29复制日志 | 单元测试 | 10/10 | 0 | 持久promise/accept/learn不退化 |
| Day30 RPC | 进程级测试 | 7/7 | 0 | 真实RPC与新增证据门禁 |
| Day30故障矩阵 | 场景执行 | 36/36 | 0 | 已有崩溃/恢复功能不退化 |

Day30故障矩阵还包含18/18真实协调者崩溃、3/3旧epoch隔离、3/3无quorum拒绝。以上均为本次实际执行的精确计数。

## 为什么不做推断统计

这些测试由人为设计的不同义务组成，不是同分布随机样本，也没有候选机制与基线之间的重复配对测量。通过率仅表示声明用例的功能结果；不计算置信区间、p值和效应量，也不把8/8外推成任意实现或生产部署的可靠性概率。

`study-summary.json`中的`elapsedMs`是整个测试程序的诊断耗时，包含Python启动、三个副本进程、SQLite和localhost HTTP。它不是恢复时间测量，不参与协议确定性结论。

## 可追溯义务

| ID | 目标性质 | 错误注入/边界 | 期望结果 |
|---|---|---|---|
| R01 | CommitValidity | 一个参与者投NO | 生成ABORT而非COMMIT |
| R02 | NoUnilateralAbort | PREPARED到terminal guard | `RECOVERY_REQUIRED` |
| R03 | CarryForward | 单副本已接受COMMIT，恢复请求ABORT | 继承COMMIT |
| R04 | EpochFencing | 新promise后旧ballot ACCEPT | `COORDINATOR_EPOCH_FENCED` |
| R05 | QuorumEvidence | 伪造成员或未匹配ACCEPT | `DECISION_CERTIFICATE_INVALID` |
| R06 | QuorumEvidence持久性 | 合法两份ACCEPT后学习者重启 | 证书和acceptedBy不变 |
| R07 | 证书完整性 | 摘要后篡改decision | 拒绝且不写accepted |
| R08 | 条件活性边界 | 只有一个配置副本 | `DECISION_LOG_QUORUM_UNAVAILABLE` |
