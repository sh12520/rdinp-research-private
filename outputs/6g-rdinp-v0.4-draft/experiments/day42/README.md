# Day42 — End-to-end negotiation timeline composition

本目录把双向安全时延界、反馈感知模式重选择和多资源预留事务组合为完整协商时间线。

- 317个真实模式切换Profile；
- 12个有界无线时序合同；
- 8类成功、拒绝、竞态和越界场景；
- 共30,432条可审计时间线。

运行：

```powershell
pwsh -NoProfile -File .\Test-NegotiationTimelineStudy.ps1
```

核心文件为`run_timeline_grid.py`、`analyze_timeline_grid.py`、`test_timeline_grid.py`、`data/timeline-results.csv`和`analysis-output/`。
