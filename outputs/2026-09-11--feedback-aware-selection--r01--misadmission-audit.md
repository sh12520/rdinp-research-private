---
type: results-report
date: 2026-09-11
experiment_line: feedback-aware-selection
round: 1
purpose: misadmission-audit
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day40/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day40/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day40/research-question.md
linked_results:
  - 2026-09-11--multi-mechanism-runtime--r01--feedback-bound-closure.md
---

# Feedback-Aware Selection / Round 1 / Misadmission Audit / 2026-09-11

## 1. Executive Summary

第40天将第39天发现的反馈恢复项接回机制选择器。对7,776个合同进行新旧配对后，旧选择器有419个模式在修正截止时间下不安全，占有限网格5.39%。其中317个可切换到更快机制修复，102个在修正后四种机制均无解，必须拒绝。

修正选择器最终接受7,626个合同、拒绝150个。所有317次模式切换都增加固定发送线长，中位数增加512 bytes，说明确定性时延修复不是免费的。

## 2. Experiment Identity and Decision Context

第39天已经证明`T_mechanism`遗漏`C_ack×R_ack`。本轮回答该缺口对选择决策造成多大影响，以及旧准入能否靠更换机制补救。

“不安全旧准入”严格定义为：旧选择器返回某模式，但该模式加入反馈恢复项后的最坏时间超过合同截止时间。它不等于现实失败，而是旧合同无法提供所声称的确定性保证。

## 3. Setup and Evaluation Protocol

参数域在第38天1,296个合同基础上增加`C_ack∈{0,1,2}`和`R_ack∈{4,8}`，形成7,776个配对合同。每个合同同时执行旧选择和反馈感知选择，并评价四个修正候选，共31,104个候选单元。

两选择器使用相同Pareto目标和确定性破同值规则。唯一差异是截止时间可行性分别使用基础时延和修正时延，保证因果归因只指向反馈项。

## 4. Main Findings

- `SAME_SAFE`：7,309个；
- `MODE_SWITCH`：317个；
- `HARD_MISADMISSION`：102个；
- `OLD_REJECTED`：48个；
- 不安全旧准入合计419个。

模式切换包括：整消息ARQ→块FEC 145次、整消息ARQ→混合FEC+ARQ 143次、混合FEC+ARQ→块FEC 23次、顺序分片ARQ→混合FEC+ARQ 6次。

截止时间分层显示：50 ms合同中有370个不安全旧准入，其中268个切换、102个硬拒绝；100 ms合同有49个，均可切换；200 ms合同没有差异。

## 5. Statistical Validation

本轮为完整有限域配对，不进行抽样推断。419/7,776和5.39%是精确网格计数与比例，不提供置信区间或p值，也不能作为现实误准入概率。

零反馈丢失的2,592个合同全部与旧选择一致；旧选择器已拒绝的48个合同全部保持拒绝，验证了加性修正单调性。修正选择的7,626个候选全部同时满足修正截止时间和Pareto条件。

## 6. Figure-by-Figure Interpretation

`figure-01-audit-classification.svg`给出四类配对结果。主要观察不是仍安全的多数，而是419个旧模式已经失去确定性保证；这要求协议升级时重新审计历史Profile，而不能只对新Profile启用修正。

`figure-02-unsafe-by-feedback-contract.svg`显示不安全比例随反馈预算增加：C=0为0；C=1、R=4为2.47%；C=2、R=8达到15.05%。这支持把两个反馈字段显式签名，而不是使用固定经验裕量。

`figure-03-switch-wire-cost.svg`显示317次切换的固定线长增量为256–1,658 bytes，中位数512 bytes。该观察改变资源流程：新模式必须重新经过OFFER容量预留，不能只在传输层内部切换。

## 7. Failure Cases / Negative Results / Limitations

102个硬误准入表明模式切换并非总能挽救旧合同；继续执行只会违反截止时间承诺。所有切换都增加固定线长，未发现零成本修复。紧截止时间是风险集中区域，但参数域等权，不能将计数外推到具体6G业务负载。

反馈重放和FEC处理上界仍是声明参数，尚未在真实协议栈与硬件上认证。本轮也没有处理Profile在协商过程中变化导致的并发切换。

## 8. What Changed Our Belief

第39天只说明“运行时应增加反馈预算”；第40天进一步证明，修正必须前移到机制选择和资源预留。否则系统可能选中无法满足修正截止时间的低冗余模式。

同时，时间可行性和资源可行性必须原子化：317个可修复合同都需要更多固定字节，时间上可行不代表无线资源上可行。

## 9. Next Actions

第41天将模式选择与OFFER资源预留绑定，构造Profile在途更新场景。验证旧预留撤销、新预留申请、版本固定和COMMIT后禁止静默切换，形成“反馈感知选择—资源预留—确定性提交”的原子状态机。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day40/Test-FeedbackAwareSelection.ps1`
- 配对审计：`data/legacy-corrected-audit.csv`
- 31,104个候选：`data/corrected-candidate-grid.csv`
- 机器汇总：`analysis-output/study-summary.json`
- 严格分析与统计：`analysis-output/analysis-report.md`、`stats-appendix.md`
- 图表与解释：`analysis-output/figures/`、`figure-catalog.md`
- 参考实现：`reference/feedback_aware_selector.py`
- Schema与OpenAPI：`feedback-aware-transport-selection*.schema.json`、`feedback-aware-transport-selection.openapi.yaml`

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
