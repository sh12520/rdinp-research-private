# Figure catalog

## Figure 1 — outcome compliance

- 文件：`figures/figure-01-outcome-compliance.svg`
- 目的：把精确墙钟结局与安全通过分开。
- 观察：取消和预准入各全通过；两个核心组各68/72。
- 含义：实现结构正确不等于普通用户态运行时提供确定性截止。

## Figure 2 — dispatch jitter

- 文件：`figures/figure-02-dispatch-jitter.svg`
- 目的：展示缺失的本地分发项反例。
- 观察：发送与守卫最大观测值均超过20 ms诊断线。
- 含义：观测最大值只是否证`J=0`，不能作为J的认证上界。

## Figure 3 — terminal outcomes

- 文件：`figures/figure-03-terminal-outcomes.svg`
- 目的：审计176次执行的互斥终态。
- 观察：包含显式`LOCAL_SCHEDULER_OVERRUN`，没有把本地超期伪装成网络假设越界。
- 含义：Day56应把本地调度违反与无线连续丢失违反分开建模。
