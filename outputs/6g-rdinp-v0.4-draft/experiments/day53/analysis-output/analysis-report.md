# Day53 strict analysis — real UDP datagram boundary

## Comparison question and unit

分析单位为一次Node客户端到UDP代理、UDP→HTTP网关和SQLite后端的端到端试验。48个完全交叉条件各重复3次，共144次；每个`phase × contract × B`层含12次，由2个D、2个R和3次顺序重复组成。

## Semantic result

144/144满足预言机。界内72/72精确在第B+1次取得`ADMITTED`或`BUNDLE_RESERVED`；越界72/72在B+1次数据报丢失后输出`ASSUMPTION_BOUND_EXCEEDED`，零虚假完成。状态安全、代理事件正确和尝试上限精确均为144/144。

请求丢失的全部轨迹保持零Bundle。响应丢失轨迹虽然网关和HTTP后端可能已处理多次，但相同幂等键使后端始终只有一个TENTATIVE Bundle，两维资源没有重复占用。最大观测UDP负载927字节，144/144低于1400字节研究上限。

| phase | contract | B | pass | attempts | elapsed ms mean ± SD | descriptive 95% CI | P95 / max |
|---|---|---:|---:|---:|---:|---:|---:|
| REQUEST | B_PLUS_ONE | 0 | 12/12 | 1 | 89.889 ± 2.837 | [88.086, 91.692] | 93.487 / 93.888 |
| REQUEST | B_PLUS_ONE | 1 | 12/12 | 2 | 196.644 ± 4.078 | [194.053, 199.236] | 201.809 / 202.061 |
| REQUEST | B_PLUS_ONE | 2 | 12/12 | 3 | 307.011 ± 4.999 | [303.834, 310.187] | 313.288 / 313.824 |
| REQUEST | IN_BOUND | 0 | 12/12 | 1 | 23.442 ± 11.014 | [16.444, 30.440] | 35.608 / 38.652 |
| REQUEST | IN_BOUND | 1 | 12/12 | 2 | 126.795 ± 8.516 | [121.383, 132.206] | 140.031 / 142.824 |
| REQUEST | IN_BOUND | 2 | 12/12 | 3 | 241.681 ± 17.391 | [230.631, 252.730] | 269.944 / 284.579 |
| RESPONSE | B_PLUS_ONE | 0 | 12/12 | 1 | 87.247 ± 3.951 | [84.736, 89.757] | 93.329 / 94.428 |
| RESPONSE | B_PLUS_ONE | 1 | 12/12 | 2 | 196.421 ± 4.649 | [193.467, 199.374] | 203.929 / 204.052 |
| RESPONSE | B_PLUS_ONE | 2 | 12/12 | 3 | 304.791 ± 4.650 | [301.836, 307.745] | 311.824 / 314.161 |
| RESPONSE | IN_BOUND | 0 | 12/12 | 1 | 30.966 ± 12.823 | [22.818, 39.113] | 47.930 / 49.289 |
| RESPONSE | IN_BOUND | 1 | 12/12 | 2 | 138.075 ± 14.865 | [128.630, 147.520] | 157.486 / 158.517 |
| RESPONSE | IN_BOUND | 2 | 12/12 | 3 | 243.355 ± 13.097 | [235.033, 251.676] | 262.678 / 263.116 |

## Timing interpretation

每次被丢弃的数据报由客户端等待80 ms接收超时，因此墙钟主要反映故障检测策略，而不是D本身。B增加会离散增加超时和R；首个请求还可能包含进程热身。墙钟只能诊断实现，不能替代Profile解析截止、内核网络上界或无线WCET。

## Environment blocker

主机存在`wsl.exe`但没有已安装发行版，Docker与Podman不可用，因此无法执行Linux网络命名空间和`tc netem`。本轮转而使用真实UDP套接字和独立用户态代理。它比完整HTTP尝试级代理增加了数据报边界与数据报大小证据，但仍没有内核队列、IP层抓包、TCP重传或无线帧证据。

## Deterministic timing gap

无响应数据报必须通过定时器宣告失败。当前客户端对每次丢失先等待固定80 ms接收超时，再等待Profile中的R；但现有公式只显式计入`B·R`。48条正B界内轨迹的调度器等待因此比公式中的丢失恢复项多80–160 ms。总墙钟是否碰巧仍落在更大的端到端截止内，不能消除这个组成项缺口。

这不是证明公式一定错误，而是证明`retryIntervalMs`到可执行定时器的映射尚未规范：需要明确R是从发送时刻起算的RTO、超时后的附加间隔，还是由下层提供失败通知的上界。该问题解决前，`timingIntegrationGate=BLOCKED_UNSPECIFIED_LOSS_DETECTION_TIMEOUT`。

## Integration negative result

一次一键复跑在Node输出摘要前以非零状态结束，PowerShell仅报告研究失败；检查未发现遗留子进程。随后从同一目录用`node --trace-uncaught`复跑得到144/144语义通过且子进程stderr为空。缺少原始堆栈或退出码细分，根因保持未决；后续一键入口保留`--trace-uncaught`以增加可观测性，但这不构成修复原因证明。

## Statistical scope and decision

每层n=12，报告均值、样本SD、描述性95% t区间和经验P95/max。D/R混合、执行顺序固定且故障计划确定，因此不满足随机总体推断；不执行p值、效应量或多重比较。当前证据支持把UDP数据报B/B+1语义加入回归，但不能解除netem/跨主机验证门禁。
