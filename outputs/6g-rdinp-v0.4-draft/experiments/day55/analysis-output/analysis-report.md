# Day55 strict analysis — absolute retry scheduler

## Question and execution unit

分析单位是一次真实localhost UDP协商执行。客户端为每次协商创建一个持久UDP socket，以同一`t0`注册`t0+iR (i=0..B)`发送和`t0+B·R+S`最终守卫；没有逐尝试接收超时或额外sleep。共176次：144次B/B+1核心网格、20次首响应取消剩余重传、12次截止少1毫秒的发送前拒绝。

| cohort | expected outcome | safety | terminal median / P95 / max (ms) |
|---|---:|---:|---:|
| in-bound outcome | 68/72 | 72/72 | 75.428 / 144.456 / 168.735 |
| B+1 fail-closed outcome | 68/72 | 72/72 | 132.610 / 192.078 / 256.850 |
| early-response cancellation | 20/20 | 20/20 | 166.598 / 194.885 / 198.047 |
| deadline-1 pre-admission | 12/12 | 12/12 | 0.000 / 0.000 / 0.000 |

## What worked

176/176使用绝对计划，176/176没有未建模的逐尝试等待，176/176资源状态安全，截止少1的12/12均零发送，取消场景20/20接受attempt 1并取消尚未到时的重传。修复后没有任何发送发生在最终守卫之后；安全门禁176/176。

## Negative result

精确墙钟结局只有168/176：核心网格136/144。3个界内响应路径在代理已经交付响应后仍先执行守卫，1个界内路径和4个B+1路径报告`LOCAL_SCHEDULER_OVERRUN`。发送回调最大观测抖动46.515 ms，仅170/176落在20 ms研究阈值内；最终守卫回调最大延迟76.850 ms，71/76落在阈值内。

这些不是无线丢失假设被突破，而是本地事件循环没有有界分发保证。`B·R+S`只描述理想释放时刻，没有覆盖“计时器到期到回调执行”和“数据报进入socket到消息处理”的延迟，因此Day54候选不能升级为确定性协议条款。

## Harness remediation audit

首次运行157/176的19个失败来自Windows UDP端口不可达导致共享代理接收循环退出；代理将`ConnectionResetError`改为可恢复后不再复现。第二轮又暴露了取消向量间隔不足和已发送重试未排空造成的试验串扰；最终向量使用更宽的可观测窗口，并在状态检查前排空代理。所有初始失败与根因保存在`data/initial-run-remediation.json`，没有从研究记录删除。

## Statistical scope

这是固定顺序、确定故障计划的实现验证，不是随机总体样本。报告中位数、经验P95、最大值和逐执行断言；不计算p值、效应量或置信区间。最大观测抖动是反例证人，不是J的统计或工程上界。

## Decision

`semanticSafetyGate=PASS`，`deterministicTimingGate=BLOCKED_LOCAL_SCHEDULER_BOUND`。生产Schema与注册表保持不变。Day56必须在形式模型中加入本地发送释放/回调分发/接收分发上界，或明确要求可提供该上界的实时执行环境；新公式通过形式细化前不得声称确定性截止闭环。
