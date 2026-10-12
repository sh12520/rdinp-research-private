---
type: results-report
date: 2026-09-11
experiment_line: replicated-resource-proof
round: 1
purpose: quorum-to-terminal
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day45/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day45/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day45/research-question.md
linked_results:
  - 2026-09-11--multi-resource-commit--r01--negotiation-resource-atomicity.md
---

# Replicated Resource Proof / Round 1 / Quorum to Terminal / 2026-09-11

## 1. Executive Summary

第45天把三个独立决定副本、一个协调器和两个独立资源代理组成五进程原型。决定副本为同一证书签发两个真实ES256 `ACCEPT_RECEIPT`，资源端离线验证事务、ballot、成员集、证书摘要和签名后才进入终态。

4类模式转换×10类故障×3个独立密钥/进程工作区形成120次执行，120/120通过。96次为CHOSEN(COMMIT)/双COMMITTED，12次为CHOSEN(ABORT)/双ABORTED，12次在资源PREPARE前因决定法定人数不可用而拒绝/双NONE。

## 2. Experiment Identity and Decision Context

Day44使用协调器单副本决定日志，能保证固定故障矩阵下的双资源原子收敛，但协调器决定本身仍是单点。本轮检验Day29–33的三副本法定人数机制与Day44资源参与者组合后，资源是否真正受可验证CHOSEN证据约束，而不是相信协调器返回的一个字符串。

关键决策是把PROMISE法定人数检查放在资源PREPARE之前。这样无法定人数时牺牲本次协商可用性，却不会产生无法安全决定的资源悬挂。

## 3. Setup and Evaluation Protocol

每个正式重复创建三套独立副本密钥与SQLite、两个资源SQLite，并运行独立协调器进程。选择Day40四类模式转换各一个真实Profile，覆盖无故障、单副本离线、无法定人数、协调器在一个或两个ACCEPT后崩溃、签发者离线、资源提交后崩溃、重复收据和篡改收据。

每次检查复制日志最多一个CHOSEN摘要、两个资源终态、容量、bundle/参与者集合摘要、证书摘要及法定人数证明摘要。墙钟时间只用于诊断。

## 4. Main Findings

- 全部门禁：120/120；
- 复制决定—双资源原子终态：120/120；
- 容量、摘要和法定人数证明安全：120/120；
- 副本单一决定：120/120；
- 协调器崩溃：36次；
- 含副本离线的执行：48次；
- 资源代理崩溃：12次；
- 恢复协调：48次。

单ACCEPT的恢复结果符合交集逻辑：唯一接受者进入新PROMISE法定人数时继承COMMIT；唯一接受者离线且旧值未达到法定人数时，新法定人数选择ABORT。达到两个ACCEPT后，协调器崩溃不再改变决定。

两个签名者在资源提交前离线的12次仍全部完成COMMIT，证明资源端不依赖在线回查。重复收据与有效签名字节篡改各12/12被拒绝，并由合法证明完成最终收敛。

## 5. Statistical Validation

本轮为预先固定的完整功能矩阵。每个场景包含4类模式转换×3个独立密钥/工作区，即n=12；不把这些重复视为某个部署总体的随机样本，因此不报告p值、成功率置信区间或多重比较校正。

场景墙钟报告均值、样本标准差、中位数和min–max。故障路径拥有不同的进程重启与密码操作数量，不具备性能因果比较条件，也不能外推为无线WCET。

## 6. Figure-by-Figure Interpretation

`figure-01-terminal-gates.svg`用于验证10类场景的联合终态，全部为12/12。它支持将“复制决定证明约束资源”写入协议规范，但不能解释现场故障概率。

`figure-02-quorum-proof-evidence.svg`拆分四个关键机制门禁：无法定人数预拒绝、签发者离线验签、重复收据拒绝和篡改收据拒绝，均为12/12。它改变了接口设计：资源端必须获得并验证证明本体，不能只接收`status=CHOSEN`。

`figure-03-wall-clock-diagnostic.svg`展示各场景的中位数和min–max。更多重启与签名操作带来更宽的耗时范围，下一步应拆分密码、复制、进程恢复和无线传输上界；当前数值不进入Guarantee Profile。

## 7. Failure Cases / Negative Results / Limitations

首次完整矩阵为116/120。失败集中在JWS文本篡改：修改最后一个Base64URL字符有时只改变未使用编码位，解码签名字节没有变化，密码验证器因此正确接受。改为修改签名段中部有效比特后，该场景12/12拒绝，最终完整矩阵120/120。

这是故障注入方法的负结果，不是协议接受了不同密码对象。它揭示密码测试必须先确认字节级对象确实变化。完整记录见`fault-injection-note.md`。

系统仍假设固定三成员、诚实私钥和可靠本地存储，不覆盖拜占庭副本、私钥泄露、成员变更、磁盘损坏或任意网络分区下的活性。

## 8. What Changed Our Belief

复制日志的安全性只有传播到资源端验证才构成端到端安全。协调器展示一个复制记录并不足够；资源参与者必须验证两个不同固定成员对同一证书的签名收据，否则协调器仍可能成为伪造提交的单点。

同时，“少于法定人数时确定性终止”必须区分发生时机。在资源PREPARE之前检测到无法定人数，可以安全拒绝并保持双NONE；若先PREPARE后失去所有安全决定能力，经典2PC阻塞问题仍然存在。因此准入顺序本身是机制贡献。

## 9. Next Actions

Day46应研究跨主机网络分区与截止时间组合：把副本法定人数、两资源证明交付和Day36–42无线重传上界组成一个端到端恢复预算，并明确区分“PREPARE前无法定人数拒绝”和“CHOSEN后证明尚未送达”的恢复界。

同时增加成员配置版本和密钥轮换绑定，验证旧成员集收据不能在新`replicaSetDigest`下驱动资源提交。拜占庭容错可作为后续独立分支，不与第一阶段同时展开。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day45/Test-ReplicatedResourceStudy.ps1`
- 执行明细：`data/replicated-resource-results.csv`
- 代表故障证据：`data/representative-scenarios.json`
- 公开终态证据：`data/representative-terminal-evidence.json`
- 严格分析：`analysis-output/analysis-report.md`
- 统计与图表：`analysis-output/stats-appendix.md`、`analysis-output/figures/`
- 故障注入校准：`fault-injection-note.md`
- 资源实现：`quorum_resource_agent_server.py`、`receipt_bundle_verifier.js`
- 协调器：`replicated_resource_coordinator_worker.py`
- 接口：`replicated-resource-terminal-evidence.schema.json`、`replicated-resource.openapi.yaml`
- 协议规范：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第32节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
