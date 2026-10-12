# Figure catalog

## Figure 1 — contract outcomes

- 文件：`figures/figure-01-contract-outcomes.svg`
- 目的：按请求/响应阶段和界内/越界拆分语义结果。
- 数据：四组各60次；无误差条。
- 观察：四组均60/60通过，不是由简单请求路径掩盖响应持久化路径。
- 决策：四组都应进入回归门禁。

## Figure 2 — attempts versus B

- 文件：`figures/figure-02-attempts-vs-bound.svg`
- 目的：核对实际尝试次数是否严格受`B+1`限制。
- 数据：每个B与契约组合40次的均值；所有单次值相同，故不画误差条。
- 观察：B=0/1/2分别精确为1/2/3次；越界不会多试一次。
- 决策：客户端重试上限与Profile连续失败预算保持闭合。

## Figure 3 — fault activation

- 文件：`figures/figure-03-fault-activation.svg`
- 目的：独立核对代理实际丢弃次数，排除“故障未生效而全绿”。
- 数据：请求/响应×界内/越界四组的配置与事件日志总数。
- 观察：四组观测丢弃数逐项等于配置数。
- 决策：保留代理事件作为后续分组级注入器的最小可观测性要求。
