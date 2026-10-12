---
type: results-report
date: 2026-09-12
experiment_line: replicated-resource-timing
round: 1
purpose: deadline-closure
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day46/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day46/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day46/research-question.md
linked_results:
  - 2026-09-11--replicated-resource-proof--r01--quorum-to-terminal.md
---

# Replicated Resource Timing / Round 1 / Deadline Closure / 2026-09-12

## 1. Executive Summary

第46天把PROMISE法定人数、双资源PREPARE、ACCEPT法定人数、3076字节签名证明分片交付、资源持久应用与终态ACK组成一个端到端截止公式，并纳入协调器崩溃恢复和资源持久应用后崩溃恢复。

144个时延Profile×4类Day40模式转换×10个边界/故障场景形成5760次解析执行，5760/5760符合预言机。认证截止上界为168–1170 ms。3456次界内完成COMMIT；无法定人数、截止少1毫秒、B+1和分片数不一致各576次进入明确的fail-closed结果。

## 2. Experiment Identity and Decision Context

Day45证明复制决定可以凭两份ES256 ACCEPT收据驱动两个资源原子终态，但实际localhost耗时不能成为6G确定性保证。本轮解决的是如何把Day36的证明传输上界、Day42的消息腿上界和Day45的单故障恢复顺序组成同一个准入条件。

关键设计决策是准入值取正常路径、协调器恢复路径和资源恢复路径的最大值。仅使用无故障路径会在已经承诺“允许一次崩溃”的Profile下产生系统性欠预算。

## 3. Setup and Evaluation Protocol

Profile参数域为连续丢包B∈{0,1,2}、重传间隔∈{4,8} ms、单向时延∈{2,5} ms、分片载荷∈{256,512,1024}字节、时钟误差∈{0,1} ms、重启上界∈{20,50} ms，共144项。固定处理和安全处理各2 ms，编码2 ms、重组3 ms、验签2 ms、持久化3 ms。

每个Profile与Day40四类真实模式转换代表及10类机制场景完全交叉。时间全部由预注册公式计算，不读墙钟；决策规则要求所有样例精确满足结果、资源状态和安全门禁。

## 4. Main Findings

- 5760/5760通过精确预言机；
- 认证截止上界168–1170 ms；
- 3456次COMMIT，另外四类保护结果各576次；
- 截止等号允许、少1毫秒预拒绝，各576/576；
- 无法定人数在PREPARE前拒绝并保持双NONE，576/576；
- B+1报告`ASSUMPTION_BOUND_EXCEEDED`且不虚报原子完成，576/576；
- 分片数与`ceil(W/M)`不一致时拒绝，576/576；
- 144个Profile均由资源恢复路径决定最终准入值。

资源恢复路径主导的原因是资源持久应用后响应丢失需要重启并再次交付完整证明；证明由多个stop-and-wait分片构成，故第二次证明传输在当前参数域内超过协调器恢复额外的消息腿成本。

## 5. Statistical Validation

本轮是有限参数域的完整功能枚举，不是随机样本。因而不报告p值、置信区间、效应量或“成功率100%”的现场外推。报告的是5760个预定义输入上的逻辑覆盖与精确计数。

认证上界的min–max用于描述所选参数域，不估计真实无线分布。确定性声明只在运行时实际条件不超过签署Profile上界时成立。

## 6. Figure-by-Figure Interpretation

`figure-01-certified-bound-by-payload-loss.svg`显示分片载荷变小或连续丢包上界增大时，认证截止上界上升。它支持资源/网络条件必须显式进入协议准入，不能只传抽象意图。

`figure-02-dominant-recovery-branch.svg`显示当前144个Profile全部由资源恢复路径主导。它说明三路径最大值不能在接口中省略，但不意味着所有未来编码和拓扑都必然由该路径主导。

`figure-03-boundary-gates.svg`展示等号、少1毫秒、无法定人数、B+1及分片数不一致五个边界均为576/576。该图支持明确的闭区间与错误码语义。

## 7. Failure Cases / Negative Results / Limitations

没有出现实现偏离预言机的失败。保护性负结果包括：截止少1毫秒时576次全部拒绝；B+1时576次均撤销Guarantee适用性；分片数不一致时576次全部拒绝。

B+1场景可能已经存在CHOSEN决定和双PREPARED资源。本轮只证明截止前能报告假设失效且不谎报完成，不证明此时资源已经终止。这是经典异步/分区边界的有意保留，不应包装为确定性原子终态。

证明线长只取Day45代表性JWS对象；未覆盖字段长度无限增长、拜占庭行为、私钥泄露、成员重配置、多点同时崩溃、磁盘损坏和永久分区。重启上界为Profile输入，不是OS WCET实测。

## 8. What Changed Our Belief

“确定性拒绝或终止”必须拆成两类：在PREPARE前无法定人数或预算不足，可以保证资源NONE的安全终止；CHOSEN后无线条件突破Profile，只能保证明确报告假设失效和不虚报完成，不能在原前提之外创造活性。

这使科学问题更精确：贡献不是宣称所有不可靠网络都必然按时提交，而是定义可验证前提、可计算准入值、闭区间边界和前提失效后的保护语义。

## 9. Next Actions

Day47应把解析公式变成事件级离散仿真：逐腿注入延迟、每片注入0…B次丢包，并验证事件轨迹确实不超过本轮上界。重点检查当前公式是否重复或遗漏安全处理、ACK和持久化阶段。

Day48再做反例与敏感性分析：移除三路径max、移除第二次证明重放、把等号改为开区间，确认每个机制都存在可构造反例。随后冻结V0.4第一阶段的消息枚举、Schema和接口，并开始论文方法章节。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day46/Test-ReplicatedResourceTimingStudy.ps1`
- 研究问题：`experiments/day46/research-question.md`
- 完整网格：`experiments/day46/data/timing-grid.csv`
- 参数与公式：`experiments/day46/data/grid-definition.json`
- 公开向量：`representative-profile.json`、`representative-result.json`
- 严格分析：`experiments/day46/analysis-output/analysis-report.md`
- 图表与统计说明：`analysis-output/figure-catalog.md`、`analysis-output/stats-appendix.md`
- 参考模型：`reference/replicated_resource_timing.py`
- 接口：`replicated-resource-timing-profile.schema.json`、`replicated-resource-timing-result.schema.json`、`replicated-resource-timing.openapi.yaml`
- 协议条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第33节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
