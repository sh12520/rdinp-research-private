# Day51 — real HTTP process boundary and fault injection

本目录启动绑定`127.0.0.1`随机端口的Python HTTP服务，由Day50独立Node.js客户端通过冻结生产路径发起真实HTTP请求。

场景覆盖：

- 截止等号和少1毫秒；
- 相同请求重复；
- 并发请求反序完成；
- Bundle持久化后丢失HTTP响应并用同幂等键恢复；
- TCP请求体半包断连且零业务副作用。

输出：

- `data/http-study-results.jsonl`：160个场景级结果与墙钟诊断；
- `data/http-run-summary.json`：运行摘要；
- `data/scenario-latency-summary.csv`：每场景描述统计；
- `data/integration-remediation.json`：首次无输出退出的诚实负结果；
- `analysis-output/`：严格分析、统计附录和三张图；
- `study-manifest.json`：SHA-256完整性清单。

运行：

```powershell
pwsh -NoProfile -File .\Test-HttpFaultInterop.ps1
```

`/__test/*`和故障注入Header仅在回环研究服务器中存在，不属于生产协议接口。
