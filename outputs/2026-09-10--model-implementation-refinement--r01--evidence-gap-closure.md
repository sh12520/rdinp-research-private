---
type: results-report
date: 2026-09-10
experiment_line: model-implementation-refinement
round: 1
purpose: evidence-gap-closure
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day32/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day32/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day32/analysis-output/study-summary.json
linked_experiments:
  - 2026-09-10--formal-dbc2pc--r01--safety-liveness.md
  - 2026-09-10--multiprocess-recovery--r01--crash-injection.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Model–Implementation Refinement / Round 1 / Evidence Gap Closure / 2026-09-10

## 1. Executive Summary

Day32完成TLA+动作到RPC、SQLite字段、错误码和自动化测试的精化映射。映射审计发现并修复一个实际缺口：原`/learn`只计算`acceptedBy`名字数量，不能证明两个固定副本真实接受了同一证书。

修复后，Day32精化义务8/8通过；Day29复制日志10/10、Day30 RPC 7/7和Day30多进程故障36/36均未退化。当前证据支持固定三成员原型中的关键安全映射，但不是机器检查的代码精化证明。

## 2. Experiment Identity and Decision Context

本轮承接Day31“模型安全”与Day30“实现故障实验”之间的空白。决策问题是：哪些形式性质有明确实现承载点，哪些仅停留在假设，以及实现是否存在模型无法自动发现的接口绕过路径。

研究问题、门槛与详细映射分别见`research-question.md`和`refinement-map.md`。

## 3. Setup and Evaluation Protocol

测试对象包含单机`DistributedDecisionLog`、三SQLite副本`ReplicatedDecisionLog`和三个独立HTTP副本进程。8项命名义务覆盖提交有效性、本地禁止终止、accepted值继承、epoch隔离、伪造/未匹配LEARN证据、证据重启持久性、篡改证书和无quorum失败关闭。

修复后的LEARN流程要求：`acceptedBy`属于固定成员集合；至少两个成员当前持久accepted记录匹配目标证书摘要；学习值与证据在学习者SQLite事务中共同持久化。

## 4. Main Findings

| 证据组 | 结果 |
|---|---:|
| Day32精化义务 | 8/8 |
| Day29复制日志回归 | 10/10 |
| Day30 RPC回归 | 7/7 |
| Day30完整故障执行 | 36/36 |

四条Day31关键反例全部在实现层被阻止。新增的R05还证明伪造成员名和未实际ACCEPT的成员不能触发LEARN；R06证明合法`acceptedBy`与证书在学习者重启后保持不变。

## 5. Statistical Validation

结果是确定性功能门禁的精确计数，而非随机样本。没有适用的均值差、置信区间、显著性检验或效应量。测试程序耗时只用于诊断，不能解释为协商或恢复时延。详细证据单位和不可外推边界见统计附录。

## 6. Figure-by-Figure Interpretation

![精化与回归门禁](6g-rdinp-v0.4-draft/experiments/day32/analysis-output/figures/figure-01-evidence-gates.svg)

图1回答修复是否造成已覆盖功能退化。四组全部通过，支持保留本轮修复；柱高是组内通过比例，不用于比较不同测试组的难度或可靠性。

![LEARN精化缺口与修复](6g-rdinp-v0.4-draft/experiments/day32/analysis-output/figures/figure-02-learn-refinement.svg)

图2显示从“列表长度”到“成员、状态、持久化”三层门禁的变化。它解释了为什么模型—实现映射能发现单纯故障矩阵没有暴露的接口安全问题，也明确指出在线核验仍应被签名收据替换。

## 7. Failure Cases / Negative Results / Limitations

负向测试成功拒绝四类输入：虚假副本身份、未真实ACCEPT的quorum声明、摘要后篡改的证书和单副本新epoch。没有遗留的测试失败。

但实现仍有重要局限：成员端点配置和内部RPC没有生产认证；在线查询accepted状态引入TOCTOU与可用性耦合；参与者APPLY尚未使用独立进程；TLA+原子动作与HTTP/SQLite交错之间没有机器检查的simulation relation。

## 8. What Changed Our Belief

Day31的形式模型不能单独证明Day30代码满足`QuorumEvidence`。精化审计找到了一个可利用路径并用测试固定修复，说明“形式模型通过”和“实现故障测试通过”之间必须有独立的精化层。当前信心提高在可执行一致性层面，但尚未达到代码形式证明或生产安全水平。

## 9. Next Actions

1. Day33定义`ACCEPT_RECEIPT` JSON Schema和签名scope。
2. 收据必须绑定`transactionId`、`ballot`、`certificateDigest`、`replicaId`和`replicaSetDigest`。
3. LEARN改为离线验签至少两个不同固定成员收据，移除在线回查依赖。
4. 增加跨事务、跨ballot、跨成员集、重复收据和撤销密钥负向测试。
5. 完成签名收据后，再开始分阶段WCET与有界丢包实验。

## 10. Artifact and Reproducibility Index

- 精化映射：`6g-rdinp-v0.4-draft/experiments/day32/refinement-map.md`
- 实现测试：`6g-rdinp-v0.4-draft/experiments/day32/test_refinement_contract.py`
- 一键门禁：`6g-rdinp-v0.4-draft/experiments/day32/Test-RefinementStudy.ps1`
- 机器结果：`6g-rdinp-v0.4-draft/experiments/day32/analysis-output/study-summary.json`
- 严格分析：`6g-rdinp-v0.4-draft/experiments/day32/analysis-output/`
- SHA-256清单：`6g-rdinp-v0.4-draft/experiments/day32/study-manifest.json`
- 修改实现：`6g-rdinp-v0.4-draft/reference/replicated_decision_log.py`、`experiments/day30/rpc_replica_server.py`、`rpc_process_cluster.py`
- 复现命令：`pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day32\Test-RefinementStudy.ps1'`

当前目录未绑定Obsidian项目知识库，因此未进行外部知识库回写。
