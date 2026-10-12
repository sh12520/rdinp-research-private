# Day56 strict analysis — formal timer/network refinement

## Question and unit

分析单位首先是一个完整TLC有限配置，其次是一个公式边界向量。主问题是加入`JSend/JRecv/JGuard`后，绝对重传调度能否保持一致性、无虚假完成、B+1尝试上限、闭区间优先级与有界终止；三个机制被删除时是否产生指定反例。

## Refined formula

```text
responseGuard = B·R + JSend + S + JRecv
terminalDeadline = responseGuard + JGuard
```

S从实际发送计到响应可供socket读取，JRecv覆盖本地响应分发；守卫在responseGuard释放并于JGuard内发布终态。三项分开签名和审计，避免把故障位置隐藏在总J中。

| case | class | generated / distinct states | depth / trace | oracle |
|---|---|---:|---:|---:|
| bounded-last-success | POSITIVE_MODEL | 78 / 66 | 13 / 0 | PASS |
| B-plus-one-breach | POSITIVE_MODEL | 49 / 37 | 13 / 0 | PASS |
| closed-guard-boundary | POSITIVE_MODEL | 11 / 11 | 7 / 0 | PASS |
| overlapping-release-windows | POSITIVE_MODEL | 1054 / 536 | 15 / 0 | PASS |
| omit-local-dispatch-bound | NEGATIVE_CONTROL | 39 / 33 | 6 / 6 | PASS |
| duplicate-late-response | NEGATIVE_CONTROL | 7 / 7 | 7 / 7 | PASS |
| open-final-guard | NEGATIVE_CONTROL | 12 / 12 | 7 / 7 | PASS |

## Positive models

4/4正向配置通过全部配置的不变量与`EventuallyStops`。TLC完整探索1,192个生成状态、650个不同状态；其中重叠释放窗口配置单独探索536个不同状态，允许`JSend>R`导致多个已释放发送回调并存。结果支持有限抽象中的迟到旧响应、B+1越界和闭区间语义。

## Negative controls

3/3错误变体命中预定不变量：删除本地分发项在6状态轨迹中导致守卫早于B+1次尝试；删除响应去重在7状态轨迹中产生二次接受；使用开区间守卫在7状态轨迹中拒绝恰好到界的合法响应。负配置在首个反例停止，58/52个生成/不同状态不是完整状态空间规模。

## Formula boundary enumeration

216个`B/R/S/JSend/JRecv/JGuard`组合各执行截止等号和少1，共432/432边界向量通过。省略JSend、JRecv、JGuard分别使144、144、108个组合低估截止；同时省略全部本地项使204/216组合低估。剩余12个组合恰好三个J均为0，不能据此主张一般平台J=0。

## Evidence boundary

TLC结果是对给定有限常量与模型抽象的穷举，不是统计样本，因此不做p值、效应量或置信区间。形式模型证明的是“若三项上界成立，则性质在模型中成立”；Day55已经说明普通Windows/Node环境没有提供这些上界。

## Decision

`formalGate=PASS_FINITE_MODEL`。新增本地上界必须作为破坏性版本合同处理，当前研究Schema标为`0.5-research`且不进入生产OpenAPI/注册表。`operationalDeterminismGate`仍因缺少平台WCET证书和内核网络证据而阻塞。
