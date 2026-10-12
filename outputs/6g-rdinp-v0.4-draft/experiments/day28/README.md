# Day28：跨独立资源Agent的截止时间认证提交

本实验比较普通2PC、参与者本地超时ABORT和RDINP DB-C2PC。研究对象是协调者在PREPARE后或决定持久化前后崩溃时，能否在固定`terminalGuard`前保持单一资源Bundle决定。

有限域：256个Profile × 14个故障/边界类 × 3种机制，共10,752次执行。结果是有限模型中的精确计数，不使用p值或置信区间。

复现：

```powershell
pwsh -NoProfile -File .\Test-DistributedCommitStudy.ps1
```

主要产物：

- `distributed_commit_simulator.py`：三种机制的可执行语义；
- `data/finite-executions.csv`：10,752行执行级数据；
- `analysis-output/analysis-report.md`：严格分析；
- `analysis-output/stats-appendix.md`：推断边界说明；
- `analysis-output/figures/`：4幅结果图；
- `../../reference/distributed_bundle_commit.py`：SQLite持久决定日志参考实现。
