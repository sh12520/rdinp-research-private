# 第20天：突发信道与Reservation保护裕量实验

已完成三档Gilbert–Elliott突发信道、9种保护策略、27,000次策略级配对运行。

正式报告：`2026-09-09--burst-slack--r01--pareto-calibration.md`

核心结论：在当前Profile参数下，确定性保护裕量应为65 ms，即：

```text
reservationUntil ≥ commitBy + 2 × retryInterval + maxOneWayDelay
                 = commitBy + 65 ms
```

轻度、中度和重度突发下的经验99%点分别为30、50和65 ms，但前两者只能用于概率型保障。严重突发下约49.8%的执行路径观察到三连丢失，表明下一步还必须研究Profile在线重校准，而不能只延长Reservation。
