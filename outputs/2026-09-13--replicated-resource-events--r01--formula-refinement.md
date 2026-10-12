---
type: results-report
date: 2026-09-13
experiment_line: replicated-resource-events
round: 1
purpose: formula-refinement
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day47/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day47/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day47/research-question.md
linked_results:
  - 2026-09-12--replicated-resource-timing--r01--deadline-closure.md
---

# Replicated Resource Events / Round 1 / Formula Refinement / 2026-09-13

## 1. Executive Summary

第47天没有继续增加一层总公式，而是把第46天的上界拆成27–266个原子事件。执行器从零开始累加安全处理、重传超时、传播、处理、时钟裕量、每个证明分片的ACK、重组、验签、持久化和进程重启，最后才与解析上界比较。

144个时延Profile×4类模式转换×10类轨迹形成5760次执行，5760/5760符合细化预言机。5184条界内轨迹均在对应路径与认证截止内；576条B+1轨迹均明确报告假设失效且不写COMMITTED。未发现第46天公式漏项、重复项或截止等号偏一。

## 2. Experiment Identity and Decision Context

第46天用解析式完成了确定性准入闭包，但公式自己生成的数字不能反过来证明公式正确。本轮引入独立的事件级核算：路径终止时刻只由Profile原始分量和事件序列产生，解析模型仅在执行结束后充当对照预言机。

本轮的决策问题是是否需要修正`7H+Tproof`、`11H+restart+Tproof`或`8H+restart+2Tproof`。若任一最大边界轨迹不能与对应公式相等，则必须回退修改第33节。

## 3. Setup and Evaluation Protocol

沿用Day46的144个Profile和Day40四类真实模式转换。10类轨迹覆盖三条路径的零丢包与最大丢包、证明ACK丢失、数据/ACK混合丢失、B+1失效及闭区间资源恢复。

消息腿被展开为安全处理、B个重传窗口、传播、处理和时钟裕量；证明交付被展开为编码、逐片重传与成功ACK、重组、验签和持久化。每条轨迹检查序号、相邻时间连续性、持续时间求和、资源状态和截止关系。

## 4. Main Findings

- 5760/5760轨迹通过；
- 5184条界内完成，576条B+1保护终止；
- 4032条轨迹精确等于自身解析路径上界；
- 576条E10资源恢复轨迹精确等于认证截止；
- 单条轨迹为27–266个原子事件；
- 最大丢包正常路径精确重建`7H + Tproof`；
- 最大丢包协调器恢复精确重建`11H + restart + Tproof`；
- 最大丢包资源恢复精确重建`8H + restart + 2*Tproof`；
- 公式漏项0、重复项0、等号偏一0。

4032而非仅3456条到达路径上界，是因为B=0的Profile中“零丢包”和“最大允许丢包”是同一轨迹。该重合是参数域语义，不是重复结果错误。

## 5. Statistical Validation

本轮是固定有限域的模型细化，不存在随机种子或可推断总体。分析单位是一条`Profile×模式转换×场景`轨迹；因此不报告p值、置信区间或效应量。

场景平均预算利用率和平均事件数只描述所选参数网格。结论依赖逐例精确断言，而非均值差异。全量摘要保存在`event-accounting.csv`，十条代表轨迹保留完整事件数组。

## 6. Figure-by-Figure Interpretation

`figure-01-certified-utilization-by-scenario.svg`比较10类轨迹对认证截止的平均占用。资源恢复边界占用100%，说明它确实是当前Profile域的准入主导路径；零丢包路径的裕量不能用于降低已签署最坏上界。

`figure-02-event-count-by-scenario.svg`显示恢复与证明重放的事件复杂度。资源恢复拥有两次完整逐片证明交付，事件最多；这将第二次证明重放确定为下一轮必要性消融的重点。

`figure-03-resource-recovery-components.svg`拆解一条闭区间代表轨迹。初次证明和重放证明是两个独立成本段，支持规范明确禁止“只加restart而省略证明重传”。

## 7. Failure Cases / Negative Results / Limitations

没有发生公式—事件不一致。负向结果是576条B+1轨迹：它们在第一份证明交付中观察到超界连续失败，立即写入`ASSUMPTION_BOUND_EXCEEDED`事件，双资源保持PREPARED而不是伪造COMMITTED。

执行器采用保守顺序组合，没有模拟两个资源并行返回、CPU调度、队列竞争或链路层真实ACK实现。所有持续时间仍是Profile输入，不是测得的无线/OS WCET。模型只能证明内部细化一致，不能证明现实部署已经满足这些上界。

## 8. What Changed Our Belief

第46天公式经独立事件累加后没有暴露欠预算，因而可以暂时冻结其结构。特别是资源恢复中的第二次完整证明交付不能被“本地已持久化”替代：响应已经丢失时，恢复后的资源或协调器仍需形成可审计的确认路径。

同时，数据丢失与ACK丢失应该共享一个连续失败预算；若分别配置两个B，会把实际最坏重试次数扩大到规范未计入的2B，破坏现有认证上界。

## 9. Next Actions

第48天执行机制消融与反例构造：分别移除三路径max、资源恢复的第二次证明、一个终态ACK、时钟裕量和闭区间优先级，自动搜索最小反例并量化每种错误实现的欠预算量。

消融完成后，冻结第一阶段协议消息枚举和接口：形成消息类型总表、端点总表、错误码总表、状态机总图和完整JSON示例，随后开始论文Methods章节与核心定理/命题整理。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day47/Test-ReplicatedResourceEventStudy.ps1`
- 研究问题：`experiments/day47/research-question.md`
- 全量轨迹摘要：`experiments/day47/data/event-accounting.csv`
- 十类完整代表轨迹：`experiments/day47/data/representative-scenarios.json`
- 公式—事件映射：`experiments/day47/data/component-ledger.json`
- 严格分析：`experiments/day47/analysis-output/analysis-report.md`
- 统计说明与图表：`analysis-output/stats-appendix.md`、`analysis-output/figure-catalog.md`
- 参考执行器：`reference/replicated_resource_event_simulator.py`
- 轨迹Schema：`replicated-resource-event-trace.schema.json`
- HTTP绑定：`replicated-resource-timing.openapi.yaml`
- 协议条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第34节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
