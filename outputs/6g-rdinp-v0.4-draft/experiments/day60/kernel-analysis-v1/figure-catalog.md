# Day60 图目录

## Figure 1 — `figures/figure-01-elapsed-vs-deadline.svg`

- **Purpose:** 检查每个丢包上界与 contract case 的终止时延是否远离注册截止线。
- **Data:** 72 个 trial；每组 n=12；点为 trial，方块为均值，竖线为 ±1 SD，虚线为对应 deadline。
- **Observation:** 所有点均低于截止线，且每组保留明显余量。
- **Interpretation:** 候选定时预算覆盖了本机内核路径中的重传、回放、提交与清理阶段。
- **Implication:** 当前候选可冻结进入跨主机鲁棒性测试，不需要因本机时延重新放宽 deadline。
- **Caveat:** 单一服务器和固定顺序，不能代表空口时延尾部。

## Figure 2 — `figures/figure-02-cell-deadline-slack.svg`

- **Purpose:** 展示 24 个预注册因子格是否存在隐藏的低余量角落。
- **Data:** 每格 n=3，颜色及数字为平均 deadline slack（ms）。
- **Observation:** 所有格均为正余量；颜色差异体现协议路径与 B 带来的结构性时延差异。
- **Interpretation:** 通过不是由少数组的大余量掩盖某个失败格。
- **Implication:** 下一轮应针对余量最小的格做更高时延/抖动压力测试。
- **Caveat:** 每格 n=3，不应据颜色细微差别排序机制优劣。

## Figure 3 — `figures/figure-03-send-jitter.svg`

- **Purpose:** 排除本地调度过载作为假设越界终态的混杂原因。
- **Data:** 72 个 trial；单位 µs；点为 trial，黑线为组均值。
- **Observation:** 最大值 179.710 µs，远低于 20 ms 门限。
- **Interpretation:** `B+1` 终态来自指定的丢包越界，而非客户端错过本地发送计划。
- **Implication:** 可将假设越界结果用于协议语义证据，但仍需在有背景负载时复验。
- **Caveat:** 未施加 CPU/IO 干扰负载。

## Figure 4 — `figures/figure-04-resource-terminal-states.svg`

- **Purpose:** 检查 epoch 变化位置与 contract case 如何映射到持久资源终态。
- **Data:** 四个场景柱，每柱 n=18；堆叠值为精确 trial 数。
- **Observation:** Before/in 全部 REJECTED；After/in 全部 CONFIRMED；B+1 只产生 AVAILABLE、REJECTED 或 EXPIRED，绝不产生 CONFIRMED。
- **Interpretation:** 资源语义与消息确认边界保持一致，尤其没有在未确认情况下错误提交。
- **Implication:** 该状态机可作为协议规范 v0.4 的规范性资源效果表。
- **Caveat:** 只覆盖单资源账本和一次 epoch 变化。
