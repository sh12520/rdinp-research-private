---
type: results-report
date: 2026-09-10
experiment_line: formal-dbc2pc
round: 1
purpose: safety-liveness
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/formal-distributed/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/formal-distributed/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/formal-distributed/results/formal-summary.json
linked_experiments:
  - 2026-09-10--multiprocess-recovery--r01--crash-injection.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Formal DB-C2PC / Round 1 / Safety and Liveness / 2026-09-10

## 1. Executive Summary

第31天完成 DB-C2PC 恢复协议的有限状态 TLA+ 模型与 TLC 回归。三个安全配置全部通过：全员 PREPARED、存在参与者 NO、一个决定日志副本不可用。在相应有限域内，11个安全不变量和条件终止性质均未发现错误。

四个故意启用的错误机制分别产生 `CarryForward`、`CommitValidity`、`NoUnilateralAbort` 和 `EpochFencing` 反例；只有一个副本可用时产生 `EventuallyTerminal` 反例。这一结果支持“多数派持续可用时条件性终止；无多数派时保持安全但不保证终止”的规范边界。

## 2. Experiment Identity and Decision Context

本轮回答第30天多进程实验遗留的问题：36次实现执行中没有观察到冲突，是否能被更强的、可审计的协议状态空间证据补充？决策目标不是宣称任意实现已被证明正确，而是决定第15—17章哪些规则应升级为规范不变量，以及确定性终止必须附带哪些前提。

主问题和可证伪子问题见 `6g-rdinp-v0.4-draft/formal-distributed/research-question.md`。

## 3. Setup and Evaluation Protocol

工具为 TLC 2.17（`tla2tools-1.7.2.jar`），广度优先模型检查。有限域固定为两个参与者、三个决定日志副本、2-of-3 quorum 和五个逻辑恢复阶段。模型枚举旧协调者的 promise、choose、accept、learn 任意前缀，然后执行 cutoff 后的新 epoch 恢复。

安全配置检查 `TypeOK`、`SingleDecision`、`CommitValidity`、`ParticipantAgreement`、`QuorumEvidence`、`LearnOnlyChosen`、`CarryForward`、`NoUnilateralAbort`、`EpochFencing`、`PhaseTickConsistent`、`BoundedRecoveryCompletion`，并检查时序性质 `EventuallyTerminal`。活性依赖 `Cutoff` 与五个恢复动作的弱公平性。

## 4. Main Findings

| 配置 | 生成状态 | 不同状态 | 结论 |
|---|---:|---:|---|
| 全员 PREPARED | 2,245 | 924 | 完整空间无错误 |
| 存在参与者 NO | 2,321 | 952 | 完整空间无错误 |
| 一个副本不可用 | 107 | 77 | 完整空间无错误 |
| 忽略 accepted 值 | 251 | 180 | `CarryForward` 反例 |
| NO 票仍 COMMIT | 82 | 70 | `CommitValidity` 反例 |
| 本地超时 ABORT | 16 | 13 | `NoUnilateralAbort` 反例 |
| 新 epoch 后旧 ballot ACCEPT | 137 | 103 | `EpochFencing` 反例 |
| 只有一个副本可用 | 4 | 4 | `EventuallyTerminal` 反例 |

最重要的协议结论是：已接受值继承、提交有效性、本地禁止单方面退出和 epoch fencing 都是安全性所需条件；终止保证还必须显式要求 quorum 可用。

## 5. Statistical Validation

本轮没有随机抽样或重复种子，不能也无需计算置信区间、p值或效应量。正向结论来自声明有限域内的穷尽遍历；负向安全状态数是 TLC 找到首个反例前的搜索前缀，不是完整空间，不能用于发生率或性能比较。精确数值、方法适用性和限制见数值附录。

## 6. Figure-by-Figure Interpretation

![验证结果矩阵](6g-rdinp-v0.4-draft/formal-distributed/analysis-output/figures/figure-01-verification-matrix.svg)

图1用于同时展示正向覆盖和负向可证伪性。应注意：绿色表示完整模型无错误，红色表示预期安全缺陷被目标性质捕获，橙色表示无多数派时的活性边界。它改变的决策是，四条安全规则不能删减，且活性声明不能写成无条件保证。

![五阶段恢复边界](6g-rdinp-v0.4-draft/formal-distributed/analysis-output/figures/figure-02-recovery-boundary.svg)

图2说明 `RecoveryBound=5` 只约束 Promise、Choose、Accept、Learn、Apply 五个逻辑动作。它不提供毫秒上界；要把逻辑确定性转成实时确定性，还需要每阶段的可组合 WCET 和故障检测界。

## 7. Failure Cases / Negative Results / Limitations

无多数派配置无法达到参与者终态，这是预期且必要的负向结果。协议此时必须拒绝生成新决定，而不是牺牲安全换取表面终止。

模型没有覆盖任意规模、动态成员、真实无线连续丢包、拜占庭节点、磁盘损坏、密钥撤销和并发事务资源隔离；也没有证明 Python/HTTP 参考实现是 TLA+ 模型的逐步精化。弱公平是假设，不是网络自动提供的事实。

## 8. What Changed Our Belief

此前只能说多进程故障矩阵“没有观察到”决定冲突。现在可以更精确地说：在已声明的有限状态模型内，安全配置被穷尽检查；四类错误机制存在可复现反例；无多数派只破坏条件活性而非授权产生冲突决定。研究主张因此从经验正确性收紧为“有限域安全 + 有前提的逻辑终止”。

## 9. Next Actions

1. 建立 TLA+ 动作到 RPC、SQLite 字段、日志事件和错误码的精化映射表。
2. 将四条 TLC 反例轨迹翻译为实现级故障回归，验证代码会拒绝对应路径。
3. 将五个逻辑阶段拆成故障检测、promise、accept、证书、learn/apply 的时间组成项。
4. 在有界时延和有界连续丢包仿真中检查每项 WCET 证书，之后才声明 `C_recovery`。
5. 动态发现继续延后，避免改变固定成员 quorum 假设。

## 10. Artifact and Reproducibility Index

- 模型：`6g-rdinp-v0.4-draft/formal-distributed/RDINP_DBC2PC.tla`
- 八个配置：`6g-rdinp-v0.4-draft/formal-distributed/RDINP_DBC2PC*.cfg`
- 一键回归：`6g-rdinp-v0.4-draft/formal-distributed/Test-DistributedFormal.ps1`
- 机器结果：`6g-rdinp-v0.4-draft/formal-distributed/results/formal-summary.json`
- SHA-256清单：`6g-rdinp-v0.4-draft/formal-distributed/results/study-manifest.json`
- 原始日志：`6g-rdinp-v0.4-draft/formal-distributed/results/tlc/`
- 严格分析：`6g-rdinp-v0.4-draft/formal-distributed/analysis-output/`
- 复现命令：`pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\formal-distributed\Test-DistributedFormal.ps1'`

本仓库未绑定 Obsidian 项目知识库，因此未尝试外部知识库回写。
