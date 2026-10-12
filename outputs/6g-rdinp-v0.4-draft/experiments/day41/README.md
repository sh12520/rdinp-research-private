# Day41 — Selection-reservation atomic binding

本目录把Day40的317个反馈感知模式切换绑定到两维资源预留事务，验证Profile更新、资源不足、重复请求、陈旧版本、COMMIT冻结和fencing错误。

核心产物：

- `run_reservation_scenarios.py`：生成1,902个状态机场景和公开接口向量；
- `analyze_reservation_scenarios.py`：生成严格分析、汇总表和3张SVG图；
- `test_reservation_scenarios.py`：10项研究结论回归；
- `data/reservation-scenarios.csv`：逐场景可审计状态；
- `analysis-output/study-summary.json`：机器可读结论；
- `Test-SelectionReservationStudy.ps1`：完整复现、Schema/OpenAPI、回归与清单校验。

运行：

```powershell
pwsh -NoProfile -File .\Test-SelectionReservationStudy.ps1
```
