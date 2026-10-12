# Day43 — Two-agent persistent RPC recovery

本目录运行两个真实Python进程：INITIATOR与RESPONDER各自持有独立SQLite文件，通过localhost JSON/HTTP交互。实验注入消息重复/乱序、OFFER或COMMIT后进程退出、独立时钟偏差、对端不可达和Profile围栏竞态。

研究矩阵为4种模式转换×10类故障×3个独立工作区，共120次。

```powershell
pwsh -NoProfile -File .\Test-AgentRpcRecoveryStudy.ps1
```

`agent_rpc_server.py`是持久代理进程，`agent_process_harness.py`管理启动/终止/重启，`run_agent_fault_study.py`执行故障矩阵。墙钟数据仅用于诊断，不作为确定性时延证据。
