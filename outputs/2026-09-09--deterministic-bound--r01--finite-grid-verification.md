---
type: results-report
date: 2026-09-09
experiment_line: deterministic-bound
round: 1
purpose: finite-grid-verification
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day23/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day23/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day23/analysis-output/figure-catalog.md
linked_experiments:
  - 第21天_OFFER接收窗口规范化与接口落地报告.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Deterministic Bound / Round 1 / Finite-Grid Verification / 2026-09-09

## 1. 执行摘要

本轮验证V0.4方向性最坏完成界：

```text
H_X = B_X × R_X + D_X + P_X + 2ε
```

对324个Profile执行15,174个确定性案例。13,230个界内组合全部在`H_X`前完成；六类边界案例各324个，全部产生预期结果。界内失败、截止时间违例、超出假设后的错误成功声明、理论界与穷尽实测最大值差异均为0。

结论：当前有限参数域支持把该公式和闭区间边界提升为V0.4一致性要求。但这不是任意整数域的数学证明，也不证明真实无线链路一定满足Profile声明。

## 2. 实验身份与决策背景

- 实验线：deterministic-bound；
- 轮次：r01；
- 决策问题：第21天写入规范的窗口公式能否通过系统边界扫描；
- 上游依赖：固定Profile、OFFER中的`remainingPathBound`、`commitBy`和`reservationUntil`；
- 下游决策：是否将边界案例加入V0.4正式一致性套件。

第20—22天主要研究随机突发信道下的经验覆盖和资源代价。本轮回到确定性主线，不估计概率，而是检查声明前提成立时是否存在边界反例。

## 3. 设置与评价协议

参数网格：

| 参数 | 取值 |
|---|---|
| 最大连续丢包`B` | 0、1、2、3 |
| 重传间隔`R` | 5、20、50 ms |
| 最大单向时延`D` | 5、25、100 ms |
| 最大处理时间`P` | 0、10、40 ms |
| 最大时钟偏差`ε` | 0、1、5 ms |

笛卡尔积共有`4×3×3×3×3=324`个Profile。每个Profile枚举界内的零点、中点和最大点，并执行六个预声明边界：

1. 完成时间恰好为`H_X`；
2. 可用预算为`H_X−1 ms`；
3. 连续丢包为`B+1`；
4. 单向时延为`D+1 ms`；
5. 处理时间为`P+1 ms`；
6. 总时钟不确定性为`2ε+1 ms`。

评价指标为绝对违例计数，不使用随机种子。运行时若guard到期，协议仅返回可观察的`ASSUMPTION_BOUND_EXCEEDED`；具体超界分量只作为故障注入真值记录。

## 4. 主要发现

| 案例 | 数量 | 符合预期 | 失败 | 成功声明 | 截止时间违例 |
|---|---:|---:|---:|---:|---:|
| 界内网格 | 13,230 | 13,230 | 0 | 13,230 | 0 |
| 恰好`H_X` | 324 | 324 | 0 | 324 | 0 |
| `H_X−1 ms` | 324 | 324 | 0 | 0 | 0 |
| `B+1`丢包 | 324 | 324 | 0 | 0 | 0 |
| `D+1 ms` | 324 | 324 | 0 | 0 | 0 |
| `P+1 ms` | 324 | 324 | 0 | 0 | 0 |
| `2ε+1 ms` | 324 | 324 | 0 | 0 | 0 |

所有324个Profile的穷尽实测最大完成时间都恰好等于计算值，即`boundMinusObservedMaxMs=0`。这说明比较运算必须是“完成时间`≤H_X`”，不能把等号边界误判为过期。

`H_X−1 ms`在所有Profile上均于发送前拒绝，没有创建一个注定无法满足确定性保证的在途操作。四类假设突破均在guard终止，错误成功数为0。

## 5. 统计与验证说明

本轮是声明有限域的穷尽执行，不是从总体抽取的随机样本。因此没有使用p值、置信区间或随机效应量；给这些完整计数套用推断统计反而会造成错误解释。

描述性范围：

- `H_X`最小5 ms，最大300 ms；
- 均值101.500 ms；
- 样本标准差63.233 ms；
- 中位数95 ms。

这些描述量只用于刻画测试域，不用于外推真实6G链路。真正的验证标准是四个绝对计数均为0。

## 6. 逐图解释

### 图1：理论界与穷尽实测最大值

![理论界与实测最大值](6g-rdinp-v0.4-draft/experiments/day23/analysis-output/figures/figure-01-theory-vs-enumerated-maximum.svg)

用途是寻找公式低估或无解释冗余。324个点全部位于`y=x`，表明枚举确实到达解析最坏点，且未发现低估。由此支持把等号纳入有效闭区间。

### 图2：六类边界判定

![边界判定](6g-rdinp-v0.4-draft/experiments/day23/analysis-output/figures/figure-02-boundary-verdicts.svg)

用途是确认每一种临界条件都被实际执行，而不是只有正常路径。每类324个Profile全部通过，失败为0。由此决定把C31—C36加入接口一致性矩阵。

### 图3：B与R的耦合

![B与R敏感性](6g-rdinp-v0.4-draft/experiments/day23/analysis-output/figures/figure-03-B-R-sensitivity.svg)

用途是解释Profile配置代价。在固定`D=25、P=10、ε=1`时，`H_X`随B线性增长，斜率由R决定。这意味着连续丢包容忍度和重传间隔不能独立配置；较大的`B×R`会直接消耗截止时间预算。

## 7. 失败案例、否定结果与局限

没有发现协议不变量违例，但存在四个必须保留的研究边界：

- 界内分量只枚举零点、中点和最大点，并非逐毫秒遍历；
- 模型假设各项耗时可加，没有加入队列耦合、调度抖动和处理时延相关性；
- 超出Profile后只保证安全终止，不保证成功送达；
- 超时本身不能诊断具体由哪个物理分量超界。

尤其不能把“324个Profile无失败”写成“证明所有6G网络都满足确定性”。协议保证依赖有效的下层确定性契约。

## 8. 对研究判断的改变

实验前，`H_X`主要是规范和代码中的推导式。实验后，它已经形成“公式—有限域扫描—接口一致性测试—错误语义”闭环。

稳定结论：

- `H_X`是闭区间上界；
- 少1 ms必须拒绝；
- `B+1`等假设突破不得产生成功声明；
- 超时错误必须保持因果诊断克制。

仍待加强：用符号证明或参数化模型把有限域结果推广到任意非负整数参数。

## 9. 下一步行动

1. 已把四项时间边界测试加入V0.4一致性回归；
2. 已把C31—C36加入接口一致性矩阵；
3. 第24天进入并发资源争用与动态资源变化实验；
4. 对比普通消息协作、固定超时、无`REVOKE_PENDING`和完整RDINP；
5. 主要检查超卖、不可行提交、资源利用率、P95完成时间和暂态占用。

## 10. 成果与复现索引

- 严格分析：`6g-rdinp-v0.4-draft/experiments/day23/analysis-output/analysis-report.md`；
- 验证附录：`6g-rdinp-v0.4-draft/experiments/day23/analysis-output/stats-appendix.md`；
- 图表目录：`6g-rdinp-v0.4-draft/experiments/day23/analysis-output/figure-catalog.md`；
- 全部案例：`6g-rdinp-v0.4-draft/experiments/day23/data/case-results.csv`；
- Profile汇总：`6g-rdinp-v0.4-draft/experiments/day23/data/profile-summary.csv`；
- 默认Profile轨迹：`6g-rdinp-v0.4-draft/experiments/day23/data/default-profile-boundary-traces.json`；
- 一致性测试：`6g-rdinp-v0.4-draft/conformance/test_timing_boundary_conformance.py`；
- 一键复现：`pwsh -NoProfile -File .\\outputs\\6g-rdinp-v0.4-draft\\experiments\\day23\\Test-DeterministicBoundStudy.ps1`。

当前仓库未绑定Obsidian项目知识库，因此没有执行Obsidian回写。
