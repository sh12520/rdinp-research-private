# Day52 — logical-loss reverse proxy study

本目录在Day51真实HTTP服务前增加一个独立Python反向代理，并由独立Node.js客户端执行固定240格试验。代理对每个传输ID施加单向时延，按尝试序号丢弃完整请求或完整响应。

覆盖：

- `B=0/1/2`的界内连续失败与`B+1`假设越界；
- `D=2/5 ms`、`R=4/8 ms`；
- 请求丢失与服务端持久化后的响应丢失；
- 相同幂等键重试、唯一Reservation和零重复资源占用；
- 代理事件日志对故障激活的独立核验。

输出：

- `data/logical-loss-results.jsonl`：240条试验级语义、事件和诊断墙钟；
- `data/logical-loss-run-summary.json`：运行摘要；
- `data/logical-loss-latency-summary.csv`：按阶段、契约和B分层的描述统计；
- `data/integration-remediation.json`：首次无输出退出的诚实负结果；
- `analysis-output/`：严格分析、统计附录和三张图；
- `study-manifest.json`：SHA-256完整性清单。

运行：

```powershell
pwsh -NoProfile -File .\Test-LogicalLossStudy.ps1
```

这不是分组级/netem试验。`/__proxy/*`及两个`X-RDINP-*`控制Header仅用于绑定`127.0.0.1`的研究代理，不属于生产协议接口。
