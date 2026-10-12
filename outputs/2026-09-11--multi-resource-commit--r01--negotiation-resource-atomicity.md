---
type: results-report
date: 2026-09-11
experiment_line: multi-resource-commit
round: 1
purpose: negotiation-resource-atomicity
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day44/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day44/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day44/research-question.md
linked_results:
  - 2026-09-11--agent-rpc-recovery--r01--persistent-fault-matrix.md
---

# Multi-resource Commit / Round 1 / Negotiation–Resource Atomicity / 2026-09-11

## 1. Executive Summary

第44天把Day43的双代理协商扩展为三个真实进程：一个协商协调器、`radio.tx`资源代理和`agent.buffer`资源代理，各自使用独立SQLite，并通过localhost JSON/HTTP运行持久两阶段提交。

四类模式转换、10类故障和3个独立工作区形成120次执行。120/120满足协调决定与两个资源终态原子对应、资源容量安全和摘要绑定。84次最终为COMMIT且两个资源均COMMITTED；36次为ABORT且两个资源均ABORTED；没有部分提交或终态遗留PREPARED。

## 2. Experiment Identity and Decision Context

Day43已经证明两个协商代理可以从持久状态恢复，但资源提交仍由单个响应方拥有。第44天回答更严格的问题：一个协商决定同时依赖两个独立资源所有者时，PREPARE、决定持久化和广播之间的崩溃窗口是否会使协议决定与实际资源状态分裂。

本轮的通过标准不是“所有场景都成功提交”，而是成功时全体提交，不可行或无唯一决定时全体终止，并且任何恢复路径都不能构造第二个决定。

## 3. Setup and Evaluation Protocol

从Day40四类反馈诱发模式转换各选一个真实Profile。每个执行启动两个独立HTTP资源进程和一个可崩溃协调器进程，三者各有独立数据库。10类故障分别在3个全新进程工作区重复，每类12次，总计120次。

故障包括资源容量拒绝、协调器在第一个PREPARE后/全部PREPARED后/决定日志后/中途广播后崩溃，资源代理在PREPARE或COMMIT持久化后崩溃，COMMIT早于PREPARE，以及传输中的决定证书被篡改。

## 4. Main Findings

- 全部门禁：120/120；
- 协调决定—双资源终态原子对应：120/120；
- 容量安全：120/120；
- bundle与参与者集合摘要绑定：120/120；
- COMMIT/双COMMITTED：84；
- ABORT/双ABORTED：36。

实验实际观察48次协调器进程崩溃和24次资源代理进程崩溃，84条路径使用恢复协调器。决定日志前的崩溃按保护截止形成ABORT；决定日志后的崩溃和中途广播只重放原COMMIT。提前证书12/12被拒绝，篡改证书12/12被拒绝后由持久原证书完成恢复。

## 5. Statistical Validation

本轮是完整固定功能矩阵，不是随机部署抽样。每类场景的12次执行来自4种预先选定转换×3个独立工作区，故报告精确计数，不报告p值、成功率置信区间或多重比较校正。

分析附录按场景报告墙钟均值、样本标准差、中位数及min–max。由于场景包含不同数量的进程启动、崩溃和重启，这些值仅用于发现工程瓶颈，不能用于机制性能的因果比较或无线WCET外推。

## 6. Figure-by-Figure Interpretation

`figure-01-atomic-gates.svg`显示10类场景全部12/12通过原子终态门禁。它证明指定崩溃窗口均可收敛，但固定矩阵通过率不是现场可靠性概率。

`figure-02-terminal-decisions.svg`区分资源不可行/决定日志前崩溃的ABORT，与决定已持久化或可在截止前安全恢复的COMMIT。关键不是所有故障采用同一回滚策略，而是决定日志位置决定恢复动作。

`figure-03-wall-clock-diagnostic.svg`显示含进程重启的路径具有不同墙钟范围。它提示下一轮需要为“查询决定—重启参与者—重放证书—收集终态”建立独立认证上界；该图本身不是时延保证。

## 7. Failure Cases / Negative Results / Limitations

资源容量不足的12次全部ABORT，提前COMMIT证书和篡改证书各12次全部失败关闭。这些是预期的安全负结果：协议宁可拒绝，也不允许以部分资源或未授权证书形成协商成功。

当前决定日志是协调器单副本SQLite，因此协调器在决定前崩溃会依赖保护截止并采用presumed-ABORT；这保安全但可能牺牲可用性。localhost未覆盖跨主机网络分区、无线突发丢包、拜占庭资源代理、存储永久丢失或真实恢复时延上界。

## 8. What Changed Our Belief

多资源原子性不要求决定广播“同时到达”。一个资源已COMMITTED、另一个仍PREPARED可以是合法恢复中间态，前提是协调器已经持久化唯一决定，参与者只接受同一证书，终态门禁不把该中间态误报为完成。

相反，两个参与者都PREPARED也不等于历史上已经COMMIT。若决定日志不存在，恢复者不能仅凭参与者状态猜测决定；这一区分防止崩溃后生成与原执行不一致的提交事实。

## 9. Next Actions

Day45应把Day29–33的三副本决定日志接入Day44两个资源代理，注入协调器与决定副本同时故障及网络分区。重点验证：只有具有可离线验证法定人数证据的CHOSEN决定才能驱动资源COMMIT；无决定法定人数时在截止前确定性ABORT或返回明确的不可完成终态。

随后把恢复路径分解为可组合上界：决定查询、资源代理重启、证书重放和终态确认，并与Day36–42的无线消息预算组合。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day44/Test-MultiResourceCommitStudy.ps1`
- 执行明细：`data/resource-commit-results.csv`
- 故障证据：`data/representative-scenarios.json`
- 公开终态向量：`data/representative-terminal-evidence.json`
- 严格分析：`analysis-output/analysis-report.md`
- 统计与图表：`analysis-output/stats-appendix.md`、`analysis-output/figures/`
- 进程实现：`bundle_coordinator_worker.py`、`resource_agent_server.py`、`resource_process_harness.py`
- 接口：`multi-resource-terminal-evidence.schema.json`、`multi-resource-terminal.openapi.yaml`
- 协议规范：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第31节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
