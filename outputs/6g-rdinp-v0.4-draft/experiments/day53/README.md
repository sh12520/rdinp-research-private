# Day53 — real UDP datagram bridge

本目录由四个独立边界组成：Node.js UDP客户端、Python UDP数据报代理、Python UDP→HTTP网关和Day51 Python HTTP/SQLite后端。代理逐个真实UDP数据报记录请求/响应事件，并按尝试序号丢弃。

当前主机没有WSL发行版、Docker/Podman或Linux `tc netem`。因此这是一项“UDP数据报桥接证据”，不是内核或无线损伤实验。环境判定保存在`data/environment-capability.json`。

输出：

- `data/udp-datagram-results.jsonl`：144条试验级结果；
- `data/udp-datagram-run-summary.json`：运行摘要；
- `data/udp-datagram-latency-summary.csv`：分层墙钟诊断；
- `data/environment-capability.json`：主机能力与声明边界；
- `data/integration-remediation.json`：一次无Node摘要的非零退出及复跑证据；
- `analysis-output/`：严格分析、统计附录和三张SVG图；
- `study-manifest.json`：SHA-256完整性清单。

运行：

```powershell
pwsh -NoProfile -File .\Test-UdpDatagramStudy.ps1
```

`/__udp_proxy/*`是绑定回环地址的研究控制面，不进入生产OpenAPI或协议注册表。
