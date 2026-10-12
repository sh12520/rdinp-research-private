# Figure catalog

## Figure 1 — scenario semantic outcomes

- 文件：`figures/figure-01-scenario-pass.svg`
- 目的：逐场景显示语义通过数，防止总计掩盖局部故障。
- 数据：8类×20次；无误差条。
- 观察：每类均20/20，而非只由简单基线贡献总通过率。
- 决策含义：HTTP进程边界没有破坏当前故障语义，可以推进网络层注入。

## Figure 2 — localhost latency diagnostics

- 文件：`figures/figure-02-localhost-latency.svg`
- 目的：为后续网络实验记录不含无线注入的场景墙钟基线。
- 数据：点为20次均值，须为描述性95% t区间；场景请求数不同。
- 观察：并发乱序含40 ms人工延迟，多请求故障流程也高于单请求流程。
- 决策含义：后续必须按事件/请求分解实现开销，不能把场景墙钟直接塞入H公式。

## Figure 3 — activated fault checkpoints

- 文件：`figures/figure-03-fault-checkpoints.svg`
- 目的：证明测试实际越过乱序、响应丢失、重复和半包故障点。
- 数据：四类故障各20次；无误差条。
- 观察：80/80故障检查被激活并达到预期结果。
- 决策含义：全绿不是因为故障注入未发生；这些检查应保留为HTTP回归门禁。
