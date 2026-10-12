# Day 19 Profile撤销—在途COMMIT无线实验

本实验在配对虚拟时间信道上比较四种机制：

1. `A2A-style-one-shot`：构造的一次请求—响应基线；
2. `timeout-retry`：增加最多三次超时重传，但无资源Reservation；
3. `RDINP-without-REVOKE_PENDING`：有资源Reservation，但撤销时立即释放；
4. `RDINP-V0.4-full`：有界重传、确定性准入、Reservation和`REVOKE_PENDING`。

前两项不是A2A规范实现或性能结论，只用于隔离机制。每个随机种子先生成一份不可变信道/资源随机带，四种方法共用，构成严格配对比较。

复现：

```powershell
pwsh -NoProfile -File .\outputs\6g-rdinp-v0.4-draft\experiments\day19\Test-ProfileRaceStudy.ps1
```

输出包括种子级CSV、条件汇总、配对检验、三张SVG科学图，以及`analysis-output`中的严格分析包。
