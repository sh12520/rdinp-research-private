# Figure catalog

## Figure 1 — certified utilization by scenario

- 文件：`figures/figure-01-certified-utilization-by-scenario.svg`
- 目的：比较不同轨迹对认证截止预算的消耗。
- 数据：每场景576条轨迹；柱为预设网格内的算术均值，无误差条、无概率解释。
- 观察：资源恢复边界消耗完整认证预算，零丢包路径保留裕量。
- 决策含义：准入必须保留最坏恢复路径，运行时可把剩余量用于诊断而不能降低已签署上界。

## Figure 2 — primitive event count

- 文件：`figures/figure-02-event-count-by-scenario.svg`
- 目的：显示恢复与证明重放增加的可审计事件复杂度。
- 数据：每场景576条轨迹的平均事件数。
- 观察：资源恢复包含两次逐分片证明交付，事件最多。
- 决策含义：下一轮消融重点应放在第二次证明交付及其安全必要性。

## Figure 3 — resource recovery components

- 文件：`figures/figure-03-resource-recovery-components.svg`
- 目的：解释一条闭区间代表轨迹的预算组成。
- 数据：D46-P144、首个模式转换、E10完整事件，按阶段求和；单位ms。
- 观察：初次与重放证明交付是两个独立成本项。
- 决策含义：不能把持久化后的资源崩溃恢复简化为只加restart。
