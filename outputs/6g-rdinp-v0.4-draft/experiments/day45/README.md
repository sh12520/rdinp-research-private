# Day45 — Replicated decision proof to two resources

本目录组合Day30的三个独立决定副本与Day44的两个独立资源代理。协调器在资源PREPARE前取得PROMISE法定人数，在决定阶段收集两个真实ES256 `ACCEPT_RECEIPT`，资源端独立验证固定成员、ballot、事务、证书摘要和签名后才进入终态。

矩阵为4种模式转换×10类故障×3个独立密钥/进程工作区，共120次五进程执行。

```powershell
pwsh -NoProfile -File .\Test-ReplicatedResourceStudy.ps1
```

主要产物包括执行明细、10类代表证据、公开终态证据、严格分析、三张SVG和故障注入校准记录。墙钟只用于工程诊断，不作为确定性时延证书。
