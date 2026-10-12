---
type: results-report
date: 2026-09-14
experiment_line: timing-ablation
round: 1
purpose: mechanism-necessity
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day48/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day48/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day48/research-question.md
linked_results:
  - 2026-09-13--replicated-resource-events--r01--formula-refinement.md
---

# Timing Ablation / Round 1 / Mechanism Necessity / 2026-09-14

## 1. Executive Summary

第48天从“正确公式能工作”推进到“关键组件不能直接删除”。对144个Profile、4类模式转换和6个单变量消融完成3456个配对检查，得到2976个反例行；六个消融均找到按公开顺序选择的最小证人。

只用正常路径准入、删除第二次证明重放、删除终态ACK和把截止改成开区间，均在576/576组合中失败。删除时钟裕量只在`epsilon>0`时失败288次；数据与ACK分别获得B次失败预算只在`B>0`时失败384次。零值控制组没有被误报为反例。

## 2. Experiment Identity and Decision Context

Day47确认第46天公式与逐事件语义相符，但这只能说明内部一致，不能说明每项都是必要的。本轮为论文中的机制设计论证补上反事实证据：固定其他条件，只删除一个组件，寻找最小可执行失败。

六项分别对应故障覆盖、恢复证据、端到端可知性、分布式时钟、截止谓词和无线失败预算组合。消融证据仅用于研究验证，不加入生产消息枚举或OpenAPI。

## 3. Setup and Evaluation Protocol

正确与错误模型共享同一个Profile及最坏事件路径。对每个消融搜索所有144×4个组合，记录正确截止、错误截止、实际所需时间、失败差值、结果分歧和不变量。最小证人按`failureMarginMs→correctActualMs→profileId→sourceProfileId`排序。

数值分布按144个唯一Profile计算，避免把四个模式转换中重复的时延参数当作独立统计重复。四个模式仍参与语义检查，以确认反例不依赖某一种传输选择。

## 4. Main Findings

| 消融 | 受影响Profile | 最小差值 | 最大差值 |
|---|---:|---:|---:|
| 只用正常路径准入 | 144/144 | 76 ms | 529 ms |
| 删除第二次证明重放 | 144/144 | 50 ms | 452 ms |
| 删除终态ACK | 144/144 | 6 ms | 27 ms |
| 删除时钟裕量 | 72/144 | 32 ms | 68 ms |
| 截止改成开区间 | 144/144 | 0 ms | 0 ms |
| 数据/ACK分别使用B | 96/144 | 64 ms | 544 ms |

开区间的0 ms不是“没有影响”：正确轨迹恰在截止时完成，错误谓词将COMMIT改为拒绝。条件消融的触发集合精确等于`epsilon>0`与`B>0`的Profile集合。

## 5. Statistical Validation

这是完整有限域的构造性反例研究，不做随机总体推断。每个消融的数值单位是144个唯一Profile；报告受影响计数、min、均值、总体标准差和max，不报告p值、样本置信区间或多重比较显著性。

四类模式转换只证明机制结果与来源模式无关，不提供四个独立重复。最小反例用于存在性证明，最大差值描述当前参数域内的风险上限，二者都不外推为现场分布。

## 6. Figure-by-Figure Interpretation

`figure-01-counterexample-coverage.svg`区分无条件错误和条件激活错误。四项覆盖100%，时钟消融为50%，双B预算为66.7%；这验证零误差和零丢包控制组没有制造虚假失败。

`figure-02-maximum-underbudget.svg`显示当前域内的最大欠预算。双B预算达到544 ms，只用正常路径达到529 ms，说明错误的假设组合和故障路径遗漏都会实质破坏准入。

`figure-03-minimal-counterexample.svg`展示每项机制被反驳所需的最小失败幅度。删除ACK只需6 ms差值即可失败，而开区间不需要正差值；因此一致性套件必须保留小差值和等号向量。

## 7. Failure Cases / Negative Results / Limitations

共有480个配对没有形成反例：删除时钟裕量在`epsilon=0`的288行，以及拆分丢包预算在`B=0`的192行。这是正确的负结果，因为被删除项在这些Profile中数值为零。

反例只证明现有故障模型和恢复语义中的必要性。如果未来使用可靠硬件组播、共享持久日志、同步时钟或改变确认语义，消息数可能减少；但必须以新的Profile、公式和事件证明替代，不能沿用当前保证名称。

## 8. What Changed Our Belief

第一阶段的确定性贡献不能只写成一个总上界公式，还需要说明公式项与协议语义的不可分关系。第二次证明重放对应恢复后的可验证证据，ACK对应请求方对终态的知识，`max`对应承诺的故障类别，B的共享计数对应无线假设本身。

最值得强调的反例是开区间：它没有时长欠预算，却改变协议结果。这说明确定性协议的正确性同时依赖数值预算与精确状态/比较语义。

## 9. Next Actions

第49天进入第一阶段接口冻结：从当前规范自动抽取消息类型、状态、错误码、Schema和端点，生成唯一注册表和交叉引用检查，清除重复命名或未绑定对象。

随后整理论文Methods材料：系统模型、故障假设、三条上界公式、准入算法、事件细化命题和六类反例。动态智能体发现继续保持在本阶段范围之外。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day48/Test-TimingAblationStudy.ps1`
- 研究问题：`experiments/day48/research-question.md`
- 全量配对：`experiments/day48/data/ablation-results.csv`
- 六个最小反例：`experiments/day48/data/minimal-counterexamples.json`
- 严格分析：`experiments/day48/analysis-output/analysis-report.md`
- 数值表：`experiments/day48/analysis-output/ablation-summary.csv`
- 三张图与解释：`experiments/day48/analysis-output/figure-catalog.md`
- 消融模型：`reference/replicated_resource_ablation.py`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第35节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C239–C250

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
