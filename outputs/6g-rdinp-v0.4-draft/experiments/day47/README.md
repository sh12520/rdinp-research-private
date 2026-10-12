# Day47 — event-level refinement of the certified deadline

本目录把Day46的端到端公式展开为可审计事件轨迹。执行器逐项累加时延，最后才与解析路径上界比较，从而检查漏项、重复项和闭区间错误。

十类轨迹覆盖正常/协调器恢复/资源恢复的零丢包与最大丢包、证明ACK与混合丢包、B+1失效及认证截止等号。完整结果为`data/event-accounting.csv`，十条全事件代表轨迹为`data/representative-scenarios.json`，公式—事件映射为`data/component-ledger.json`。

运行：

```powershell
pwsh -NoProfile -File .\Test-ReplicatedResourceEventStudy.ps1
```
