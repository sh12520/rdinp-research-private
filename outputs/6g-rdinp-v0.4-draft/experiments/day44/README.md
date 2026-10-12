# Day44 — Negotiation coordinator and two resource agents

本目录运行三个真实Python进程：协商协调器、`radio.tx`资源代理和`agent.buffer`资源代理。三个进程分别持有独立SQLite文件，通过localhost JSON/HTTP完成有截止保护的持久两阶段提交。

研究矩阵为4种真实模式转换×10类故障×3个独立工作区，共120次。故障覆盖资源拒绝、协调器在PREPARE/决定日志/广播阶段崩溃、资源代理在PREPARE/COMMIT持久化后崩溃、决定早到和证书篡改。

```powershell
pwsh -NoProfile -File .\Test-MultiResourceCommitStudy.ps1
```

主要产物：

- `data/resource-commit-results.csv`：120次执行明细；
- `data/representative-scenarios.json`：10类故障的完整进程证据；
- `data/representative-terminal-evidence.json`：符合公开Schema的终态证据；
- `analysis-output/`：精确计数、场景统计和三张SVG图；
- `bundle_coordinator_worker.py`：可崩溃、可恢复的持久协调器；
- `resource_agent_server.py`：独立资源参与者。

墙钟耗时只用于诊断进程启动和恢复成本，不作为确定性时延或无线WCET证据。
