---
type: results-report
date: 2026-09-09
experiment_line: profile-commit-race
round: 1
purpose: mechanism-comparison
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day19/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day19/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day19/analysis-output/figure-catalog.md
linked_experiments:
  - 第18天_REVOKE_PENDING实现与模型一致性修复报告.md
linked_results: []
---

# Profile–COMMIT Race / Round 1 / mechanism-comparison / 2026-09-09

## 1. Executive Summary

本轮回答了第18天遗留的定量问题：在Profile撤销与已经签发的COMMIT并发时，`REVOKE_PENDING`是否有必要，以及它付出多少资源代价。

在焦点条件（单次丢包概率0.15、撤销概率0.50、截止时间265 ms、每方法400个配对种子）下：

- 完整RDINP的安全截止成功率为97.75%，无待决消融为52.00%，配对风险差为+45.75个百分点，95% bootstrap CI [40.75, 50.50]，Holm校正后p<1e-12；
- 在183个合法在途竞态中，完整RDINP安全保全率为100%，无待决消融为0%，配对风险差为+100个百分点；
- 两种RDINP都没有资源超卖，说明`REVOKE_PENDING`的新增贡献不是一般账本安全，而是“不牺牲合法在途意图的账本安全”；
- 完整机制为此平均付出254.4 resource-unit·ms的待决占用，95% CI [220.3, 288.4]。

决策：保留`REVOKE_PENDING`，下一轮优化`reservationUntil`窗口长度，而不是删除待决状态。

## 2. Experiment Identity and Decision Context

- 实验线：Profile撤销—在途COMMIT竞态；
- 轮次：Round 1；
- 目的：四机制对照与`REVOKE_PENDING`消融；
- 上游依据：组合TLA+发现“撤销不能取消在途COMMIT”，第18天已实现待决状态；
- 当前决策压力：确认该机制是否只是形式模型需要，还是在无线丢包和资源竞争下确实改善可用结果。

本仓库没有绑定Obsidian项目知识库，因此报告写入本地`outputs`，未执行`Results/Reports`、Daily或项目记忆回写。

## 3. Setup and Evaluation Protocol

### 3.1 四种方法

| 方法 | 重传 | 原子Reservation | Profile确定性准入 | REVOKE_PENDING |
|---|---|---|---|---|
| A2A式一次发送 | 无 | 无 | 无 | 无 |
| 超时重传 | 最多3次 | 无 | 无 | 无 |
| 无待决RDINP | 最多3次 | 有 | 有 | 无，撤销立即释放 |
| 完整RDINP V0.4 | 最多3次 | 有 | 有 | 有 |

前两项是为隔离机制构造的请求—响应基线，不是A2A规范实现，也不能据此声称A2A协议具有相同的性能。

### 3.2 因素和样本

- 丢包概率：0.05、0.15、0.30；
- Profile撤销概率：0、0.25、0.50、0.75；
- 截止时间：220、265、360 ms；
- 每条件400个种子；
- 总计36个条件、57,600个方法级运行；
- 同一种子的四种方法共享相同的丢包、时延、资源需求和撤销随机带。

声明的最坏路径为265 ms。220 ms条件下，RDINP在发送前确定性拒绝；这属于设计行为，不能记作意图完成成功。

### 3.3 指标

- 安全确定性终止：双方在截止前共享CONFIRMED或REJECTED，且无超卖、无结果不一致；
- 安全截止成功：双方在截止前确认意图，且无超卖；
- 安全COMMIT保全：只在合法在途竞态子集中，COMMIT被接受且无超卖；
- 待决资源代价：撤销后额外保留量×保留时间；
- 物理发送次数与线字节数：协议开销。

## 4. Main Findings

### 4.1 焦点条件

| 方法 | 安全确定性终止 | 安全截止成功 | 结果不一致 | 超卖 | 平均物理发送 | 待决代价 |
|---|---:|---:|---:|---:|---:|---:|
| A2A式一次发送 | 46.75% | 34.50% | 9.75% | 19.00% | 3.35 | 0.0 |
| 超时重传 | 68.00% | 67.75% | 0.25% | 30.00% | 4.72 | 0.0 |
| 无待决RDINP | 98.00% | 52.00% | 0.25% | 0% | 5.63 | 0.0 |
| 完整RDINP | 98.00% | 97.75% | 0.25% | 0% | 5.63 | 254.4 |

关键负结果：完整RDINP与无待决消融的安全确定性终止率完全相同，都是98%。因此不能把待决机制的贡献表述成“更容易终止”。立即拒绝本来也会终止；待决机制的贡献是把本可合法完成的意图从REJECTED恢复为安全CONFIRMED。

### 4.2 随撤销概率变化

在丢包概率0.15、截止265 ms时：

| 撤销概率 | 无待决RDINP安全成功 | 完整RDINP安全成功 | 完整机制平均待决代价 |
|---:|---:|---:|---:|
| 0 | 97.75% | 97.75% | 0.0 |
| 0.25 | 74.00% | 97.75% | 129.3 |
| 0.50 | 52.00% | 97.75% | 254.4 |
| 0.75 | 27.50% | 97.75% | 420.8 |

撤销为零时，两种RDINP结果一致；撤销增加后才分离。这一交互模式支持差异来自待决规则，而不是二者共有的重传或Reservation机制。

## 5. Statistical Validation

二元指标使用精确双侧McNemar检验，效应量为配对风险差，区间使用4,000次配对bootstrap，15个预声明焦点对比使用Holm校正。

- 完整RDINP vs 无待决RDINP，安全截止成功：+0.458 [0.407, 0.505]，183/0个不一致配对，Holm p<1e-12；
- 完整RDINP vs 无待决RDINP，安全COMMIT保全：+1.000 [1.000, 1.000]，n=183个合法竞态，Holm p<1e-12；
- 完整RDINP vs 超时重传，安全确定性终止：+0.300 [0.255, 0.345]，Holm p<1e-12；
- 完整RDINP vs 超时重传，无超卖概率：+0.300 [0.255, 0.345]，Holm p<1e-12；
- 完整RDINP vs 无待决RDINP，安全确定性终止和无超卖概率：差值均为0，p=1。

最后一项不是“实验没效果”，而是精确限定了机制贡献的边界。

## 6. Figure-by-Figure Interpretation

### Figure 1：四机制主比较

![四机制主比较](6g-rdinp-v0.4-draft/experiments/day19/analysis-output/figures/figure-01-four-method-main-comparison.svg)

该图把终止、成功、一致和资源安全并列，防止只看成功率或只看拒绝率。完整RDINP是唯一在焦点条件下同时维持接近98%安全成功和100%无超卖的机制。下一决策不是增加无界重传，而是保留有界重传与待决资源隔离的组合。

### Figure 2：撤销鲁棒性

![撤销鲁棒性](6g-rdinp-v0.4-draft/experiments/day19/analysis-output/figures/figure-02-revocation-robustness.svg)

无撤销时，完整RDINP和消融没有差别；撤销概率升高后，消融的安全成功率单调下降，完整机制保持97.75%。该图是本轮最直接的机制归因证据。

### Figure 3：待决资源成本

![待决资源成本](6g-rdinp-v0.4-draft/experiments/day19/analysis-output/figures/figure-03-pending-resource-cost.svg)

安全不是免费获得的：完整机制的临时占用随撤销概率升高。这个结果把下一轮研究问题从“是否需要待决”推进到“最短需要保留多久”。

## 7. Failure Cases / Negative Results / Limitations

- 0.15丢包条件下仍有约2%的完整RDINP运行未形成安全确定性终止，来源是三次尝试全部失败，即实际连续丢包超过声明上界；这符合条件式保障边界；
- 仿真使用独立Bernoulli尝试丢包，不能代表真实突发相关；
- 竞争者资源事务被设置为本地无噪声事件，以隔离资源语义；
- A2A式基线缺少跨智能体原子Reservation是实验构造，不是A2A规范缺陷的实测证明；
- 未计入签名验证、序列化、队列和操作系统调度时间；
- `resource-unit·ms`只表示仿真占用量，不等于能耗或货币成本。

## 8. What Changed Our Belief

实验前只能从形式模型判断“不能立即释放”；实验后可以更精确地说：

1. 原子Reservation已经足以防超卖；
2. `REVOKE_PENDING`不提高终止能力；
3. 它在不削弱账本安全的情况下，恢复了撤销竞态中本应有效的COMMIT；
4. 它的代价是可量化的暂时资源阻塞，而不是额外物理重传——焦点条件下完整与消融的平均物理发送次数相同。

因此，论文贡献应写成“控制面撤销与数据面在途提交之间的安全协调”，而不是笼统写成“提高可靠性”。

## 9. Next Actions

1. 用Gilbert–Elliott突发丢包替换Bernoulli信道，同时保留当前种子级配对设计；
2. 扫描`reservationUntil - commitBy`保护裕量，测量COMMIT覆盖率—资源阻塞Pareto前沿；
3. 加入Profile撤销消息自身的丢包、乱序与重复；
4. 将仿真事件与SQLite参考实现做轨迹一致性测试，防止抽象仿真偏离代码；
5. 获得真实或ns-3链路轨迹后再讨论对6G无线环境的外部有效性。

## 10. Artifact and Reproducibility Index

- 严格分析：`6g-rdinp-v0.4-draft/experiments/day19/analysis-output/analysis-report.md`；
- 统计附录：`6g-rdinp-v0.4-draft/experiments/day19/analysis-output/stats-appendix.md`；
- 图目录：`6g-rdinp-v0.4-draft/experiments/day19/analysis-output/figure-catalog.md`；
- 种子级数据：`6g-rdinp-v0.4-draft/experiments/day19/data/seed-level-results.csv`；
- 汇总数据：`6g-rdinp-v0.4-draft/experiments/day19/data/condition-summary.csv`；
- 配对统计：`6g-rdinp-v0.4-draft/experiments/day19/data/paired-contrasts.csv`；
- 可执行仿真器：`6g-rdinp-v0.4-draft/experiments/day19/profile_race_simulator.py`；
- 一键回归：`6g-rdinp-v0.4-draft/experiments/day19/Test-ProfileRaceStudy.ps1`。

复现命令：

```powershell
pwsh -NoProfile -File .\outputs\6g-rdinp-v0.4-draft\experiments\day19\Test-ProfileRaceStudy.ps1
```
