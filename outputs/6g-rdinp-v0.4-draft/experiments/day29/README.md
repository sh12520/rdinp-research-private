# Day29：三副本决定日志最小契约

本日把Day28假设的“线性一致持久决定日志”展开为三个独立SQLite副本上的可执行`PROMISE → ACCEPT → LEARN`模型。它验证法定人数、值继承、旧epoch隔离和恢复修复，不宣称是生产级Raft/Paxos实现。

有限矩阵包含40个有法定人数场景和3个无人数场景。执行单位与通过条件见`research-question.md`和`fault-model.md`。

复现：

```powershell
pwsh -NoProfile -File .\Test-ReplicatedDecisionLog.ps1
```

主要产物：

- `../../reference/replicated_decision_log.py`：三副本持久状态模型；
- `../../reference/test_replicated_decision_log.py`：10项故障恢复回归；
- `data/quorum-fault-matrix.csv`：40个有法定人数场景；
- `data/no-quorum-cases.csv`：3个拒绝场景；
- `analysis-output/`：严格分析、证据附录和两幅图。
