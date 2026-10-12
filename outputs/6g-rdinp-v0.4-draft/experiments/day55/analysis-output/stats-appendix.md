# Statistical appendix

| cohort | expected outcome | safety | terminal median / P95 / max (ms) |
|---|---:|---:|---:|
| in-bound outcome | 68/72 | 72/72 | 75.428 / 144.456 / 168.735 |
| B+1 fail-closed outcome | 68/72 | 72/72 | 132.610 / 192.078 / 256.850 |
| early-response cancellation | 20/20 | 20/20 | 166.598 / 194.885 / 198.047 |
| deadline-1 pre-admission | 12/12 | 12/12 | 0.000 / 0.000 / 0.000 |

- 固定执行数：144个核心执行、20个取消执行、12个预准入执行；不是随机抽样。
- 描述量：终止时刻中位数、经验P95、最大值；P95采用线性插值经验分位数。
- 发送抖动：最大46.515 ms，20 ms内170/176。
- 守卫分发抖动：最大76.850 ms，20 ms内71/76。
- 不执行推断统计：执行顺序固定，条件异质，操作系统负载未随机化或控制。
- 边界：localhost用户态UDP，不代表netem、跨主机无线链路或硬实时WCET。
