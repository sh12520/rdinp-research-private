# Statistical appendix

本研究为确定性有限域配对检查。唯一数值单位是Profile（n=144/消融），四类模式转换不作为独立重复；不报告p值、置信区间、样本效应量或多重比较校正。

| Ablation | affected profiles | margin ms: min / mean ± population SD / max | minimal witness |
|---|---:|---:|---|
| `A01_NORMAL_ONLY_ADMISSION` | 144/144 | 76 / 219.50 ± 98.03 / 529 | `D46-P009`, 76 ms |
| `A02_DROP_SECOND_PROOF_REPLAY` | 144/144 | 50 / 170.00 ± 93.66 / 452 | `D46-P009`, 50 ms |
| `A03_DROP_TERMINAL_ACK` | 144/144 | 6 / 14.50 ± 5.82 / 27 | `D46-P009`, 6 ms |
| `A04_DROP_CLOCK_MARGIN` | 72/144 | 32 / 48.00 ± 14.97 / 68 | `D46-P011`, 32 ms |
| `A05_OPEN_DEADLINE_BOUNDARY` | 144/144 | 0 / 0.00 ± 0.00 / 0 | `D46-P009`, 0 ms |
| `A06_SPLIT_DATA_ACK_LOSS_BUDGET` | 96/144 | 64 / 216.00 ± 128.62 / 544 | `D46-P057`, 64 ms |

- 总配对：3456；反例行：2976。
- 无条件反例：4个消融×576行。
- 条件反例：时钟288/576，恰对应`epsilon>0`；分离丢包384/576，恰对应`B>0`。
- 开区间反例差值为0 ms，属于布尔谓词差异，不能从欠预算均值中删除。
- `population SD`描述完整预设Profile域，不代表抽样不确定性。
