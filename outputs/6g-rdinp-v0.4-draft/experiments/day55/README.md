# Day55 — absolute retry scheduler implementation

本目录把Day54候选落实为真实Node.js UDP客户端：每次协商只创建一个持久socket，从同一`t0`注册`B+1`个绝对发送时刻和一个最终守卫；响应可来自任意尝试，终态后取消未触发计时器。

保留数据集包含176次执行：144次B/B+1核心网格、20次早响应取消、12次截止少1的预准入拒绝。最终记录显示安全断言176/176，但精确墙钟结局168/176；因此结论是“安全通过、确定性时间门禁阻塞”，而不是把部分通过包装成成功。

关键文件：

- `absolute_retry_client.mjs`：持久socket绝对调度器；迟到发送回调显式失败关闭。
- `run_absolute_scheduler_study.mjs`：真实UDP→HTTP→SQLite研究驱动。
- `data/absolute-scheduler-results.jsonl`：176条逐执行记录。
- `data/initial-run-remediation.json`：两轮失败、根因和修复审计。
- `analyze_absolute_scheduler.py`：严格描述分析、图和清单。
- `test_absolute_scheduler.py`：结构、安全、负结果与清单回归。

验证保留数据：

```powershell
pwsh -NoProfile -File .\Test-AbsoluteScheduler.ps1
```

重新运行约需一分钟，结果会随普通操作系统调度负载变化：

```powershell
pwsh -NoProfile -File .\Test-AbsoluteScheduler.ps1 -Rerun
```

可声明边界：真实localhost UDP数据报与独立进程副作用；不可声明硬实时WCET、内核网络仿真或6G无线性能。
