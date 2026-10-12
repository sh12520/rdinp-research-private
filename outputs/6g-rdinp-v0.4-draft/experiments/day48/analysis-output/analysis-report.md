# Day48 strict analysis — mechanism ablation and minimal counterexamples

## Comparison question and unit

对同一Profile与同一最坏路径，正确模型和删除一个机制后的错误模型是否产生不同截止结论？数值分析单位为一个唯一时延Profile（n=144）；四类模式转换用于验证语义不依赖传输模式，因而总配对检查为3456，但不把四份相同时延参数当成独立统计重复。

## Integrity and result

3456个主键唯一配对全部完成，2976行形成反例。六个消融均找到最小证人。无条件错误各影响144/144个Profile；删除时钟裕量影响72/144（恰为`epsilon>0`），拆分数据/ACK预算影响96/144（恰为`B>0`）。

| Ablation | affected profiles | margin ms: min / mean ± population SD / max | minimal witness |
|---|---:|---:|---|
| `A01_NORMAL_ONLY_ADMISSION` | 144/144 | 76 / 219.50 ± 98.03 / 529 | `D46-P009`, 76 ms |
| `A02_DROP_SECOND_PROOF_REPLAY` | 144/144 | 50 / 170.00 ± 93.66 / 452 | `D46-P009`, 50 ms |
| `A03_DROP_TERMINAL_ACK` | 144/144 | 6 / 14.50 ± 5.82 / 27 | `D46-P009`, 6 ms |
| `A04_DROP_CLOCK_MARGIN` | 72/144 | 32 / 48.00 ± 14.97 / 68 | `D46-P011`, 32 ms |
| `A05_OPEN_DEADLINE_BOUNDARY` | 144/144 | 0 / 0.00 ± 0.00 / 0 | `D46-P009`, 0 ms |
| `A06_SPLIT_DATA_ACK_LOSS_BUDGET` | 96/144 | 64 / 216.00 ± 128.62 / 544 | `D46-P057`, 64 ms |

## Interpretation

`normal-only`把允许单故障的协议当成无故障协议准入；第二次证明与终态ACK消融直接少算正时间。时钟消融只有正误差Profile才可观察，说明零值控制组正确地没有制造虚假反例。开区间的差值为0 ms，但结果由合法COMMIT变成拒绝，是谓词错误而非时长误差。拆分丢包预算允许每个传输单元消耗2B次失败，超出Profile的共享B假设。

## Statistical scope

这是有限域穷举与构造性反例，不做随机总体推断，因此不使用p值、置信区间或因果效应量。均值和总体标准差仅描述144个预设Profile的欠预算分布；最小反例提供存在性证据。

## Decision and limits

六项机制均保留进入规范。反例证明的是在当前恢复语义和Profile定义下不能直接删除，不证明所有替代协议都必须保留相同消息数。若引入可靠硬件广播、共享持久存储或不同确认语义，必须重新给出公式和细化证据。
