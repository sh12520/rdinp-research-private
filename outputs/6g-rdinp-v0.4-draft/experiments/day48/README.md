# Day48 — timing ablation and minimal counterexamples

本目录把正确公式与六个错误变体放在同一Profile、同一最坏路径上配对比较，并为每个错误变体保存一个按明确顺序选择的最小反例。

六个消融：只用正常路径准入、删除第二次证明重放、删除终态ACK、删除时钟裕量、把截止改为开区间、把数据与ACK丢失预算拆成两个B。

运行：

```powershell
pwsh -NoProfile -File .\Test-TimingAblationStudy.ps1
```

全量结果在`data/ablation-results.csv`，六个最小反例在`data/minimal-counterexamples.json`。这些是研究验证证据，不新增生产协议消息或运行时端点。
