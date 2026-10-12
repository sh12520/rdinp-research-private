# Day54 — loss-detection and retry-timer semantics

本目录比较三种从Profile到可执行重传定时器的映射，选择`ABSOLUTE_RETRY_SCHEDULE`作为Day55–56候选。

关键产物：

- `timer-semantics-decision.md`：候选语义、公式、同刻优先级和兼容性决定；
- `loss-detection-contract.schema.json`：研究候选Schema，不属于生产注册表；
- `data/option-comparison.csv`：六维透明评分；
- `data/boundary-vectors.json`：12个B=0/1/2边界向量；
- `data/minimal-counterexamples.json`：5个构造性反例；
- `data/integration-remediation.json`：首次未声明Python依赖失败与修复；
- `analysis-output/`：严格分析和真实矢量图；
- `study-manifest.json`：SHA-256清单。

运行：

```powershell
pwsh -NoProfile -File .\Test-TimerSemanticsDecision.ps1
```

本轮不修改生产Schema。Day55实现和Day56形式验证通过前，候选不得升级为冻结协议语义。
