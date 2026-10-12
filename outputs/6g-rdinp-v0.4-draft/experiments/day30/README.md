# Day30：多进程复制日志故障注入

本日把Day29的串行三副本模型升级为真实独立进程：3个HTTP副本进程、协调者进程和恢复者进程。副本分别持有SQLite文件，协调者可在持久PROMISE/ACCEPT/LEARN之后通过`os._exit`真实退出。

12类场景各重复3次，共36次执行。功能安全是主要结论；墙钟时间仅用于诊断下一轮实验设计。

复现：

```powershell
pwsh -NoProfile -File .\Test-MultiprocessFaultStudy.ps1
```

注意：完整实验包含进程退出、重启和RPC超时，通常需要约1分钟。

主要产物：

- `rpc_replica_server.py`：单副本HTTP进程；
- `rpc_process_cluster.py`：进程生命周期和RPC客户端；
- `rpc_coordinator_worker.py`：可在指定阶段退出的协调者/恢复者；
- `run_multiprocess_fault_study.py`：12类场景执行与分析；
- `data/multiprocess-fault-results.csv`：36次执行级数据；
- `analysis-output/`：严格分析、证据附录和两幅图。
