# 图表目录与解释

## Figure 1 — Attempt and terminal distribution

- 文件：`figures/figure-1-attempt-and-terminal-distribution.svg`
- Purpose：检查所有场景是否精确落在预注册的成功 attempt 或 fail-closed 类别。
- Observation：3 个 trial 在第 1 次成功，6 个在第 2 次成功，6 个在第 3 次成功，3 个在第 9 次成功，6 个无成功 attempt 并 fail-closed。
- Interpretation：实现既没有过早放弃第 9 次合法尝试，也没有在九次耗尽后继续无限等待。
- Implication：冻结 Attempt 1；有界重试语义的应用中继级实现符合性成立。
- Caption：预注册 V3-A2 矩阵中 24 个 trial 的目标成功 attempt 与确定性 fail-closed 分布。柱高为 trial 数；这是一组确定性符合性用例计数，不是部署总体成功率，故无误差条。

## Figure 2 — Elapsed time by scenario

- 文件：`figures/figure-2-elapsed-time-by-scenario.svg`
- Purpose：检查每个场景的全部重复是否在 5000 ms deadline 前终止，并呈现尝试次数增加带来的耗时阶梯。
- Observation：每个场景的三个 trial 都低于 deadline；最坏合法组合场景约 2302 ms，两类耗尽场景约 2437–2442 ms；全局最大值 2448.5954 ms。
- Interpretation：耗时随目标 attempt 增长符合机制预期，且最坏观测仍保留 2551.4046 ms deadline 裕量。
- Implication：当前 deadline 门禁有明显裕量；下一阶段应把时钟证书和内核调度抖动纳入该预算，而不是简单缩短 deadline。
- Caption：8 个预注册场景中每个 trial 的客户端耗时（蓝点，n=3/场景）与场景均值（橙线）。红色虚线是 5000 ms 预注册 trial deadline。点为完整观测，无平滑；均值不代表总体推断。

## Figure 3 — Relay accounting

- 文件：`figures/figure-3-relay-accounting.svg`
- Purpose：验证确定性注入器的请求/响应计数是否闭合。
- Observation：请求 `618=54+564`，响应 `564=42+522`，且请求转发 564 与响应入口 564 相等。
- Interpretation：应用中继账本没有出现未解释的数据报增减，故障激活与转发路径在该证据层级内一致。
- Implication：`exactFaultActivation` 与应用中继流量守恒成立；但没有 PCAP，不能提升为内核或物理链路资格。
- Caption：V3-A2 Attempt 1 用户态应用中继账本的请求与响应数据报守恒。橙色为预注册受控丢弃，蓝色为转发。数值为完整矩阵总数；比例由测试构造决定，不代表自然网络丢包率。

