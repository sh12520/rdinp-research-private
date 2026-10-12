---
type: results-report
date: 2026-09-09
experiment_line: adaptive-slack
round: 1
purpose: stop-decision
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day22/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day22/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day22/analysis-output/figure-catalog.md
linked_experiments:
  - 2026-09-09--burst-slack--r01--pareto-calibration.md
linked_results:
  - 第21天_OFFER接收窗口规范化与接口落地报告.md
---

# Adaptive Slack / Round 1 / Stop Decision / 2026-09-09

## 1. 执行摘要

本轮检验“根据OFFER签发前观测到的PROPOSE重传结果估计GOOD/BAD后验，再自适应选择30/50/65 ms”，是否优于第20天按Profile校准的固定策略。

结论是停止该支线。12,000次同种子配对运行中，自适应策略在三个Profile上的合法竞态COMMIT保全率均未超过按Profile选择的固定策略；中度Profile的保全率同为99.09%，但平均待决资源成本由262.312增加到267.532 resource-unit·ms。该机制增加了估计器和阈值，却没有产生新的安全性或资源效率收益。

## 2. 实验身份与决策背景

- 实验线：adaptive-slack；
- 轮次：r01；
- 决策：继续优化、降级为消融，或停止；
- 上游结果：第20天得到轻度30 ms、中度50 ms、重度65 ms的经验点覆盖选择；
- 协议边界：所有自适应结果必须标记为`EMPIRICAL_PROBABILISTIC`，不能进入确定性准入。

本实验不是寻找更好的确定性公式。确定性主线仍使用第21天固定Profile推导的`H_X=B_X×R_X+D_X+P_X+2ε`。

## 3. 设置与评价协议

使用第20天相同的三个Gilbert–Elliott合成Profile、相同随机信道模型和1000个种子。每个Profile和种子运行四种策略：固定30 ms、固定50 ms、固定65 ms、自适应后验，共12,000次策略运行。

自适应阈值在完整实验前固定：

```text
P(BAD)<0.10       → 30 ms
0.10≤P(BAD)<0.25 → 50 ms
P(BAD)≥0.25      → 65 ms
```

算法只使用PROPOSE阶段已观察到的成功/丢失序列。测试专门篡改未来COMMIT随机数，确认决策结果不变，从而排除未来信息泄漏。

主要指标是合法撤销—COMMIT竞态中的COMMIT保全率；代价指标是所有试验上的平均待决资源占用。种子是分析单位，同一Profile内四种策略严格配对。

## 4. 主要发现

| Profile | 自适应选择30/50/65 | 自适应保全率 | 固定校准策略保全率 | 自适应成本 | 固定校准成本 | 成本变化 |
|---|---:|---:|---:|---:|---:|---:|
| mild | 99.4% / 0.3% / 0.3% | 100.00% | 100.00%（30 ms） | 196.545 | 196.545 | 0.000 |
| moderate | 0% / 86.5% / 13.5% | 99.09% | 99.09%（50 ms） | 267.532 | 262.312 | +5.220 |
| severe | 0% / 0% / 100% | 100.00% | 100.00%（65 ms） | 305.563 | 305.563 | 0.000 |

自适应策略相对“所有Profile统一使用65 ms”确实在轻度和中度条件下分别减少4.165和16.394 resource-unit·ms，但按Profile固定策略已经以更简单的机制实现相同或更大的节省。因此，这不是自适应后验的独有收益。

## 5. 统计验证

保全率使用95% Wilson区间；配对二元差异使用精确McNemar检验；零膨胀的资源成本使用精确配对符号检验。效应量为配对均值差，并报告2000次配对bootstrap 95%区间。18项预声明比较统一使用Holm校正。

关键比较：

- 中度Profile，自适应与固定50 ms的保全率差为0，McNemar原始及Holm校正`p=1`；
- 中度Profile，自适应成本高5.220，bootstrap 95%区间`[1.590, 9.915]`；符号检验原始`p=0.03125`，Holm校正`p=0.375`；
- 中度Profile，自适应相对固定65 ms成本低16.394，95%区间`[-23.714, -9.623]`，Holm校正`p=3.338×10⁻⁶`，但保全率低0.91个百分点；
- 轻度与重度Profile，自适应与相应固定校准策略的保全率和平均成本完全相同。

因此，现有数据支持“没有观察到相对固定校准策略的收益”，但不支持“任何自适应算法都不可能有效”。

## 6. 逐图解释

### 图1：保全率比较

![保全率比较](6g-rdinp-v0.4-draft/experiments/day22/analysis-output/figures/figure-01-preservation-comparison.svg)

这张图用于判断自适应是否获得额外安全收益。应关注自适应与每个Profile的第20天固定选择高度重合。它改变了决策：没有理由为相同覆盖率引入额外在线状态估计。

### 图2：资源占用比较

![资源占用比较](6g-rdinp-v0.4-draft/experiments/day22/analysis-output/figures/figure-02-pending-cost-comparison.svg)

这张图用于判断自适应是否降低安全代价。应关注中度Profile中自适应高于固定50 ms；自适应虽低于统一65 ms，但不是最优的简单策略。图中误差条为均值的95%区间，正式配对推断以统计附录中的bootstrap效应区间和符号检验为准。

### 图3：自适应选择组成

![自适应选择](6g-rdinp-v0.4-draft/experiments/day22/analysis-output/figures/figure-03-adaptive-selection.svg)

这张图解释机制为什么没有产生额外价值：轻度几乎退化为固定30 ms，重度完全退化为固定65 ms，中度只是把13.5%的请求提高到65 ms，却没有挽救新的竞态。因此后验主要在重构已知Profile类别，而不是捕获有用的Profile内部变化。

## 7. 失败案例、否定结果与局限

本轮核心否定结果是：中度Profile中额外选择65 ms没有提高保全率，却提高了平均占用。继续在同一批种子上调阈值会造成事后调参和选择偏差，因此没有这样做。

局限包括：信道Profile是合成的；Profile参数视为已知；没有建模参数估计误差；每个种子是独立协商而非持续时间序列；重传次数需要通过协议序号或时间观测暴露给资源方；预声明阈值并不代表所有可能的自适应策略。

## 8. 对研究判断的改变

实验前判断是“局部GOOD/BAD后验可能在不损失覆盖率的情况下缩短Reservation”。实验后判断调整为：当Profile本身已经表达信道严重度并允许更新时，按Profile校准的固定窗口更简单且不差。自适应策略只有在真实链路表现出显著的Profile内部非平稳性、且Profile更新来不及响应时才值得重新研究。

稳定结论：第21天的确定性Profile推导保持不变；经验模式优先采用按Profile固定校准值。

暂定结论：真实6G测量轨迹可能改变自适应策略的价值，目前数据不能覆盖这一情形。

## 9. 下一步行动

1. 停止继续优化自适应阈值；
2. 将本轮作为“在线自适应无额外收益”的消融实验保留；
3. 第23天返回确定性主线，执行`B、R、D、P、ε`边界扫描；
4. 重点注入“恰好界内、超界1 ms、连续丢包B、连续丢包B+1”四类边界；
5. 只有获得真实无线轨迹后，才重新开启自适应研究。

## 10. 成果与复现索引

- 严格分析：`6g-rdinp-v0.4-draft/experiments/day22/analysis-output/analysis-report.md`；
- 统计附录：`6g-rdinp-v0.4-draft/experiments/day22/analysis-output/stats-appendix.md`；
- 图表说明：`6g-rdinp-v0.4-draft/experiments/day22/analysis-output/figure-catalog.md`；
- 原始种子数据：`6g-rdinp-v0.4-draft/experiments/day22/data/seed-level-results.csv`；
- 汇总数据：`6g-rdinp-v0.4-draft/experiments/day22/data/condition-summary.csv`；
- 配对比较：`6g-rdinp-v0.4-draft/experiments/day22/data/paired-contrasts.csv`；
- 研究清单：`6g-rdinp-v0.4-draft/experiments/day22/study-manifest.json`；
- 一键复现：`pwsh -NoProfile -File .\\outputs\\6g-rdinp-v0.4-draft\\experiments\\day22\\Test-AdaptiveSlackStudy.ps1`。

当前仓库未绑定Obsidian项目知识库，因此没有执行Obsidian回写。
