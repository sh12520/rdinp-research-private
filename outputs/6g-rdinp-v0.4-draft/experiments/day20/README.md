# Day 20：突发信道与保护裕量扫描

本实验使用两状态Gilbert–Elliott信道替换第19天的独立Bernoulli丢包，扫描：

```text
reservationUntil = commitBy + slack
```

策略包含立即释放、`0/10/20/30/40/50/65 ms`固定裕量和持有至deadline。三档突发强度的每个策略共享1000个共同随机种子。

65 ms来自可执行信道的分析上界：两次丢包重试`2×20 ms`加最大单向时延`25 ms`。它是预声明保障点；经验Pareto点另行报告，不用于事后显著性选择。

复现：

```powershell
pwsh -NoProfile -File .\outputs\6g-rdinp-v0.4-draft\experiments\day20\Test-BurstSlackStudy.ps1
```
