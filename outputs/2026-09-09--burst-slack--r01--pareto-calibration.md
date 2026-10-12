---
type: results-report
date: 2026-09-09
experiment_line: burst-slack
round: 1
purpose: pareto-calibration
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day20/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day20/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day20/analysis-output/figure-catalog.md
linked_experiments:
  - 2026-09-09--profile-commit-race--r01--mechanism-comparison.md
linked_results: []
---

# Burst Slack / Round 1 / pareto-calibration / 2026-09-09

## 1. Executive Summary

第20天把第19天的独立Bernoulli丢包替换为Gilbert–Elliott突发信道，并对`reservationUntil - commitBy`进行保护裕量扫描。

核心结果：在当前可执行Profile中，65 ms是由“两次重传间隔×20 ms + 最大单向时延25 ms”推导出的剩余接收路径上界。它在轻度、中度和重度三档突发模型中均保全了100%的“已送达且截止有效”的撤销—COMMIT竞态。把Reservation一直持有到最终截止时间没有增加保全率，并在中度和重度突发条件下显著增加待决占用。

经验点估计达到至少99%覆盖所需的最小裕量分别为：轻度30 ms、中度50 ms、重度65 ms。但这些是同一批数据上选择出的概率型调优点，不具有确定性保障资格。

决策：确定性服务使用65 ms；短裕量只能放入概率型Profile，并携带覆盖率证据。

## 2. Experiment Identity and Decision Context

- 实验线：突发无线信道下的接收窗口校准；
- 轮次：Round 1；
- 目的：寻找COMMIT保全率与资源阻塞的Pareto前沿；
- 上游结果：第19天证明`REVOKE_PENDING`有必要，但尚未回答应保留多久；
- 决策压力：避免`reservationUntil=deadline`造成无依据的过度资源占用。

本仓库未绑定Obsidian项目知识库，因此报告保存在本地`outputs`，未执行知识库回写。

## 3. Setup and Evaluation Protocol

### 3.1 Gilbert–Elliott信道

每个方向使用GOOD/BAD两状态马尔可夫链。三档配置为：

| Profile | P(G→B) | P(B→G) | GOOD丢包率 | BAD丢包率 |
|---|---:|---:|---:|---:|
| mild | 0.02 | 0.50 | 0.02 | 0.45 |
| moderate | 0.05 | 0.25 | 0.03 | 0.70 |
| severe | 0.10 | 0.15 | 0.05 | 0.85 |

状态按发送尝试转移。GOOD状态时延为5–15 ms，BAD状态为15–25 ms。每个逻辑消息最多发送3次，重传间隔20 ms。

### 3.2 策略与样本

- 策略：立即释放，固定裕量0/10/20/30/40/50/65 ms，持有至截止；
- Profile撤销概率：0.60；
- 截止尾部：`commitBy + 200 ms`；
- 每个Profile/策略1000个共同随机种子；
- 总计27,000个策略运行；
- 同一Profile和种子下的9种策略共享完全相同的信信道、需求、签发裕量和撤销随机带。

### 3.3 指标

- COMMIT保全率：在撤销发生于已签发COMMIT的传输期间，且COMMIT最终在截止前送达的子集中，被安全提交的比例；
- 待决占用：撤销后保留的资源量乘以保留时间；
- 竞争请求阻塞率：撤销后新Profile请求因旧Reservation仍被隔离而拒绝的比例；
- 假设越界率：实际执行路径观察到连续3次丢失的比例。

## 4. Main Findings

### 4.1 覆盖率与成本

| 突发档 | 合法竞态n | 经验≥99%最小裕量 | 该点覆盖率 [95% CI] | 65 ms覆盖率 | 65 ms平均成本 | 持有至截止平均成本 |
|---|---:|---:|---:|---:|---:|---:|
| mild | 600 | 30 ms | 100% [99.36%, 100%] | 100% | 200.7 | 216.8 |
| moderate | 551 | 50 ms | 99.09% [97.89%, 99.61%] | 100% | 283.9 | 467.3 |
| severe | 350 | 65 ms | 100% [98.91%, 100%] | 100% | 305.6 | 711.2 |

“100%”是有限样本观察，不等于真实信道的绝对概率为1。65 ms的确定性含义来自配置中的时延和重传上界，而不是从比例置信区间中推导。

### 4.2 Pareto结构

- mild在30 ms已达到样本内覆盖饱和，40/50/65 ms和持有至截止均增加成本而不增加覆盖，因此被30 ms经验点支配；
- moderate的0–65 ms点形成覆盖—成本递增前沿，持有至截止被65 ms支配；
- severe同样需要到65 ms才达到样本内全覆盖，持有至截止只增加成本；
- 立即释放成本为零但竞态保全率为零，仍是数学意义上的Pareto端点，却不满足协议安全需求。

### 4.3 突发越界

65 ms策略下，执行路径的连续3次丢失观察率为：mild 0.8%、moderate 11.8%、severe 49.8%。这说明严重突发档中的主要问题已经从“COMMIT迟到”转为“COMMIT无法在3次尝试内送达”。延长Reservation不能解决这一类越界。

## 5. Statistical Validation

二元保全比较使用精确McNemar检验；零膨胀资源成本使用精确配对符号检验；效应量为配对均值差及4,000次bootstrap 95%区间；6项预声明对比进行Holm校正。

65 ms相对立即释放：

- mild：保全率差+1.000 [1.000, 1.000]，n=600，Holm p<1e-12；
- moderate：+1.000 [1.000, 1.000]，n=551，Holm p<1e-12；
- severe：+1.000 [1.000, 1.000]，n=350，Holm p<1e-12。

65 ms相对持有至截止的待决成本：

- mild：−26.6 resource-unit·ms [−68.5, 0]，n=605，Holm p=0.5；差异方向存在，但当前数据不支持确定性成本改善结论；
- moderate：−303.0 [−428.9, −189.7]，Holm p=2.38×10⁻⁷；
- severe：−670.5 [−847.7, −504.7]，Holm p<1e-12。

因此“65 ms比持有至截止更省资源”的证据在中度和重度档成立，在轻度档只能保留为描述性趋势。

## 6. Figure-by-Figure Interpretation

### Figure 1：覆盖率—资源成本Pareto前沿

![覆盖成本Pareto前沿](6g-rdinp-v0.4-draft/experiments/day20/analysis-output/figures/figure-01-coverage-cost-pareto.svg)

该图回答“每增加一段资源占用，换回多少竞态保全”。应关注各Profile的饱和位置，而不是只寻找全局最高点。决策含义是：达到配置内传输上界后继续延长Reservation没有安全收益。

### Figure 2：保护裕量与COMMIT保全

![保护裕量与保全率](6g-rdinp-v0.4-draft/experiments/day20/analysis-output/figures/figure-02-preservation-vs-slack.svg)

突发越严重，曲线达到饱和所需裕量越长。轻度30 ms已经样本内饱和，中度需要更接近50 ms，重度到65 ms才饱和。这支持按保障等级区分“经验短窗口”和“有界确定性窗口”。

### Figure 3：保护裕量与竞争阻塞

![保护裕量与竞争阻塞](6g-rdinp-v0.4-draft/experiments/day20/analysis-output/figures/figure-03-blocking-vs-slack.svg)

阻塞率随裕量增长后趋于饱和。超过覆盖饱和点继续延长窗口，只会增加失败COMMIT的持有时间，并不能继续改善保全率。因此生产策略需要显式上限和到期扫描。

## 7. Failure Cases / Negative Results / Limitations

- mild条件下，65 ms相对持有至截止的成本差没有通过统计检验；不能宣称所有突发档都显著节省资源；
- severe条件下有效竞态样本只有350，因为前置消息或COMMIT更容易因突发丢失而失败；
- GE参数为合成设置，尚未拟合真实6G、Wi-Fi、蜂窝或卫星链路轨迹；
- 信道状态按发送尝试转移，而非连续物理时间；
- 竞争请求不重试，阻塞率是机制隔离指标，不是系统吞吐量；
- 未计入Profile撤销控制消息本身的丢失、乱序与传播时延；
- 经验99%点在同一数据上选择和评估，只能用于探索性建议。

## 8. What Changed Our Belief

第19天之后，可能的简单做法是把`reservationUntil`直接设为协商deadline。第20天显示这会混淆两个不同时间尺度：

```text
commitBy：允许发起方签发COMMIT的最后时刻
reservationUntil：覆盖已签发COMMIT剩余网络路径的时刻
deadline：双方必须形成终局的最后时刻
```

三者不应相等。真正需要保护的是`commitBy`之后最多65 ms的接收路径，而不是完整的200 ms截止尾部。

同时，严重突发下近半执行路径越过连续丢包界，说明下一步不能只继续调时间窗口，还必须更新或撤销不再可信的Guarantee Profile。

## 9. Next Actions

1. 在V0.4规范中加入规范性公式：`reservationUntil ≥ commitBy + H_IR_remaining`；
2. 将65 ms及其参数来源写入OFFER字段和接口示例，而不是硬编码在实现中；
3. 建立基于在线GOOD/BAD状态后验的自适应裕量策略，与固定65 ms做严格配对；
4. 给Profile撤销消息自身加入丢包、重复和乱序；
5. 后续接入真实/ns-3轨迹时重新估计GE参数，并验证丢包界覆盖率。

## 10. Artifact and Reproducibility Index

- 严格分析：`6g-rdinp-v0.4-draft/experiments/day20/analysis-output/analysis-report.md`；
- 统计附录：`6g-rdinp-v0.4-draft/experiments/day20/analysis-output/stats-appendix.md`；
- 图目录：`6g-rdinp-v0.4-draft/experiments/day20/analysis-output/figure-catalog.md`；
- 种子级数据：`6g-rdinp-v0.4-draft/experiments/day20/data/seed-level-results.csv`；
- 条件汇总：`6g-rdinp-v0.4-draft/experiments/day20/data/condition-summary.csv`；
- Pareto判定：`6g-rdinp-v0.4-draft/experiments/day20/data/pareto-frontier.csv`；
- 推荐裕量：`6g-rdinp-v0.4-draft/experiments/day20/data/recommended-slacks.json`；
- 可执行模型：`6g-rdinp-v0.4-draft/experiments/day20/burst_slack_simulator.py`；
- 一键复现：`6g-rdinp-v0.4-draft/experiments/day20/Test-BurstSlackStudy.ps1`。

复现命令：

```powershell
pwsh -NoProfile -File .\outputs\6g-rdinp-v0.4-draft\experiments\day20\Test-BurstSlackStudy.ps1
```
