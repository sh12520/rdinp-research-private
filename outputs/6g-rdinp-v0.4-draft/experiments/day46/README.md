# Day46 — replicated-resource deterministic deadline closure

本目录把Day36证明分片传输上界、Day42协商消息腿上界和Day45复制决定—双资源终态组合成一个可准入的端到端截止时间。

核心公式：

```text
H = S + B*R + D + P + 2*epsilon
Tproof = encode + ceil(W/M)*(B*R + 2D + 2P + S + 2*epsilon)
         + reassembly + verify + persist
Tnormal = 7H + Tproof
Tcoordinator-recovery = 11H + restart + Tproof
Tresource-recovery = 8H + restart + 2*Tproof
Tcertified = max(Tnormal, Tcoordinator-recovery, Tresource-recovery)
```

运行：

```powershell
pwsh -NoProfile -File .\Test-ReplicatedResourceTimingStudy.ps1
```

`data/timing-grid.csv`包含5760个精确边界样例；`analysis-output/`为分析、统计说明和三张SVG图；公开接口向量为`representative-profile.json`与`representative-result.json`。

注意：`ASSUMPTION_BOUND_EXCEEDED`是确定性的保护性报告，不等于在原Guarantee Profile下完成资源终态；PREPARED可能等待网络假设恢复或更高层处置，协议不得谎报COMMIT。
