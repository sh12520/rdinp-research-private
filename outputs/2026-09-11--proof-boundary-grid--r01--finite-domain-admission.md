---
type: results-report
date: 2026-09-11
experiment_line: proof-boundary-grid
round: 1
purpose: finite-domain-admission
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day35/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day35/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day35/analysis-output/study-summary.json
linked_experiments:
  - 2026-09-11--receipt-encoding--r01--compact-proof-budget.md
linked_results:
  - 6g-rdinp-v0.4-draft/replica-proof-budget.schema.json
  - 6g-rdinp-v0.4-draft/reference/proof_budget.py
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Proof Boundary Grid / Round 1 / Finite-Domain Admission / 2026-09-11

## 1. Executive Summary

Day35把Day34的单一短向量扩展为2,916个Profile的完整有限网格，覆盖标识符长度、法定人数、分片载荷、连续丢片界和三种编码。2,916/2,916个等号边界全部接受，20,412/20,412个加1单位边界全部失败关闭；810份真实ES256收据验签失败为0。

结果推翻了“909-byte紧凑向量可以直接作为上限”的假设：紧凑证明在有限域中为829–3,511 bytes。固定1,024/2,048-byte、最多4片的候选合同只接受498/972个紧凑Profile，两个JSON绑定均为0/972。

## 2. Experiment Identity and Decision Context

本轮回答两个问题：证明资源合同是否在所有已声明边界上执行一致；Day34根据单向量提出的候选上限能否覆盖字段和法定人数变化。研究对象是准入机制，不是无线性能概率。

预注册有限域、oracle和外推边界见`experiments/day35/research-question.md`。字符串长度统一采用UTF-8字节，避免中文等多字节标识符绕过资源合同。

## 3. Setup and Evaluation Protocol

有限域为3种事务ID长度、3种`kid`长度、3种副本ID长度、3种法定人数、4种分片载荷、3种连续丢片界和3种编码的笛卡尔积，共2,916个Profile。

对每个Profile，参考门禁执行1个等号准入和7个负向边界：单收据线长、证明线长、事务ID字节、`kid`字节、副本ID字节各超1，增加1份收据，以及增加1个分片。任何失败必须发生在协议状态修改前。

## 4. Main Findings

| 门禁 | 结果 |
|---|---:|
| 唯一Profile | 2,916/2,916 |
| 真实ES256验签 | 810/810 |
| 等号边界接受 | 2,916/2,916 |
| 加1单位拒绝 | 20,412/20,412 |
| Day35研究测试 | 9/9 |
| Day34回归 | 7/7 |
| 接口一致性 | 54/54 |

候选固定合同下，JSON-JWS和JSON-COSE均拒绝972/972；紧凑CBOR接受498、拒绝474。q=5的紧凑证明全部超过2,048-byte合同；q=2与q=3也会因字段长度或256-byte分片预算出现拒绝。

## 5. Statistical Validation

这是声明有限域的完整枚举，不是从样本推断总体。字节数、分片数和门禁输出均为确定值，所以不报告p值、置信区间或抽样效应量。域内接受率只描述人为等权网格，不能解释为现实部署成功概率。

81种唯一字段/法定人数配置中，JSON-JWS证明范围为2,529–9,061 bytes，JSON-COSE为2,193–8,236 bytes，紧凑CBOR为829–3,511 bytes。这个范围是本轮决定改变的主要效应量。

## 6. Figure-by-Figure Interpretation

![候选合同准入](6g-rdinp-v0.4-draft/experiments/day35/analysis-output/figures/figure-01-candidate-admission.svg)

图1说明紧凑编码是必要但不充分条件：它将准入率从0提高到51.23%，但仍有近一半网格被正确拒绝。因此不能把编码选择等同于资源保证。

![法定人数与最大证明长度](6g-rdinp-v0.4-draft/experiments/day35/analysis-output/figures/figure-02-max-proof-by-quorum.svg)

图2显示证明随法定人数单调增长。紧凑绑定在q=2、3、5时的域内最大值分别为1,405、2,107、3,511 bytes，要求Profile显式声明`maxQuorumReceipts`。

![紧凑绑定准入矩阵](6g-rdinp-v0.4-draft/experiments/day35/analysis-output/figures/figure-03-compact-admission-matrix.svg)

图3分离法定人数和分片载荷影响。增加载荷预算能减少分片拒绝，却不能解决q=5的证明线长超限，说明字节门禁和分片门禁不能互相替代。

## 7. Failure Cases / Negative Results / Limitations

固定候选合同无法覆盖全部紧凑Profile，这是重要负结果。首次自动测试还因CSV法定人数为字符串而单调性检查使用整数键失败；修正测试夹具类型后，完整门禁通过，原始编码数据和准入结果未改变。

字符串主网格使用ASCII，只用独立负向测试验证多字节UTF-8计数。没有覆盖Unicode正规化、任意长度、任意q、真实无线协议头、FEC、重组缓存、能耗或WCET，因此不能外推为端到端确定性保证。

## 8. What Changed Our Belief

Day34支持“紧凑编码大幅降低证明开销”，Day35把结论收紧为“紧凑编码扩大可行域，但只有字段上限、法定人数上限、最终线长和分片门禁共同成立时才能准入”。这使资源感知从编码偏好变成可执行Profile合同。

## 9. Next Actions

1. Day36定义每片发送、重传等待、验签和重组的确定性时间分量。
2. 将`F_proof × (B_frag+1)`合入恢复剩余时间和总截止时间。
3. 建立截止时间等号接受与少1 ms拒绝的有限网格。
4. 区分逐片重传、整消息重传和FEC三种机制，不能共用同一公式。
5. 时间公式稳定后，再接入网络仿真或受控丢包实验。

## 10. Artifact and Reproducibility Index

- 原始网格：`6g-rdinp-v0.4-draft/experiments/day35/data/boundary-grid.csv`
- 网格定义：`6g-rdinp-v0.4-draft/experiments/day35/data/grid-definition.json`
- 参考门禁：`6g-rdinp-v0.4-draft/reference/proof_budget.py`
- 资源Schema：`6g-rdinp-v0.4-draft/replica-proof-budget.schema.json`
- 机器结果：`6g-rdinp-v0.4-draft/experiments/day35/analysis-output/study-summary.json`
- 严格分析：`6g-rdinp-v0.4-draft/experiments/day35/analysis-output/`
- 一致性矩阵：`6g-rdinp-v0.4-draft/conformance/接口一致性矩阵_V0.4.csv` C96–C104
- SHA-256清单：`6g-rdinp-v0.4-draft/experiments/day35/study-manifest.json`
- 复现命令：`pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day35\Test-ProofBoundaryGrid.ps1'`

当前目录未绑定Obsidian项目知识库，因此未进行外部知识库回写。
