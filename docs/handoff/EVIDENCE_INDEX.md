# RDINP — 主张与证据交接索引

2026-10-12。本页引用已有证据，不重跑测试/审计器；本轮hash/链接审计仅验证文件身份。

## 1. 证据口径

`PROVEN_ABSTRACT`只用于明确模型的数学归纳；`CONDITIONAL`依赖诚实性/时间/存储等前提；`PASS_TESTED_ONLY`为有限本地运行；`UNRESOLVED/NOT_QUALIFIED`不得写成PASS。hash一致不证明执行真实性。测试中故意违反前提但被检测，不能当成前提获验证。
源：[冻结Proof分类](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONDITIONAL-PROOF.md)、[最新审查](../../outputs/rdinp-paper-final-audit-20261009/THEOREM-INDEPENDENT-REVIEW.md)。

## 2. 当前同版证据闭包入口

以 `outputs/rdinp-a1-candidate-2-20261008/` 为C2根：

| 对象 | 精确路径 | 结论 / 不覆盖 |
|---|---|---|
| source身份/环境/argv | [runs/20261008T122605Z-5d47e005/identity.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/identity.json) | 27 captured文件pin；historical HEAD=null |
| 最终运行原输出/exit | [同run execution.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/execution.json)、[receipt](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/run-receipt.json) | 历史52=39+13/25.788s/exit0；不重跑、不累计旧版数量 |
| 保存对象定位 | [run-manifest.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/run-manifest.json)→同run `cases/<test>/fixture-N/` | 每case inputs/observations、client/server.events.jsonl、SQLite、签名raw关联；Git第一阶段可能不带这些raw |
| 第一保存复核 | [reviews/full-v1.json](../../outputs/rdinp-a1-candidate-2-20261008/reviews/full-v1.json) | 9732检查、343签名raw、168SQL joins；只是已保存文件一致性 |
| 第二独立算法复核 | [reviews/independent-repair-full-v2.json](../../outputs/rdinp-a1-candidate-2-20261008/reviews/independent-repair-full-v2.json) | 3491检查；原39/新13；不是新的协议实验 |
| leaf封存 | [candidate-archive-v1/MANIFEST.json](../../outputs/rdinp-a1-candidate-2-20261008/candidate-archive-v1/MANIFEST.json)、同目录RECEIPT/VERIFICATION | 619paths/480objects；Git元数据不代表已含所有objects |
| 外部封套 | [delivery-v1/MANIFEST.json](../../outputs/rdinp-a1-candidate-2-20261008/delivery-v1/MANIFEST.json)、同目录RECEIPT/VERIFICATION | 独立deliveryId；其PENDING早于Owner补充 |
| 版本总索引 | [PROTOCOL-CONFORMANCE-INDEX-A1-C2-v1.md](../../outputs/rdinp-a1-candidate-2-20261008/PROTOCOL-CONFORMANCE-INDEX-A1-C2-v1.md) | 原始及失败来源集中导航 |
| 生效审批 | [A-OWNER-ACCEPTANCE.md](../../outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md) | 仅受限本地A，不是第三方认证 |

## 3. Claim→proof→实现→有限证据→未完成

| Claim | 证明/实现位置 | 已有测试/trace/报告 | 当前严格结论 |
|---|---|---|---|
| 同键唯一效果/不冲突权威决定 | captured Proof S2；authority.business/register | captured test_candidate V3/V4/V5/V7；run manifest→对应cases；第一/第二复核 | PROVEN_ABSTRACT，忠实实现CONDITIONAL/TESTED_ONLY |
| 不超售 | Proof S1，authority reserve/commit/cleanup | V7竞争、Q下降/重复commit，SQLite journal前缀复算 | 单逻辑池条件，不是CPU/无线配额控制 |
| 幂等/签名/前像/身份链 | CONTRACT C1/C2，SIGNING、crypto/contracts/schema | V系列对应tests、签名raw与SQL joins；索引第1/2/5/6项 | PASS_TESTED_ONLY；不认证生产信任 |
| A-B01无ghost winner/ClockError | initiator私有draft→upper→persist→self.winners；Proof T2 | test_minimal_fixes 7个b01；SQLite重开及已知COMMITTED保存，见第二review witnesses | 已接受的最小修复；全IO/任意竞态未证 |
| A-B02 I进入预算且immutable start | contracts.py:78/92、initiator initialReady；Proof T2 | 6个b02：充足、等号、+1ns不足、900ms、累计/schema；同版39回归 | PASS_LOCAL_REPAIR；安全拒绝不算成功活性 |
| deadline/唯一winner/已知效果保持 | CONTRACT C4，Proof K1/T2 | V8等号/迟到/R<C非退役；V9丢回执、第二确认失败；b01故障 | 条件性；零margin发布等号待Owner，不能全域PASS |
| 双向损失H时界 | 冻结T1、contracts H vs最新L1审查 | 旧有限枚举/最终测试不覆盖当前N>K生成重排反例 | **一般H主张已被纸面反例反驳，D4_PENDING**；N=K受限域未被该反例否定 |
| strict durable-before-expiry | CONTRACT C3、Proof T3，authority finalguard/commitreturn | V6尾段等号/超界；intentional STRICT_TAIL保留 | CONDITIONAL whole-tail bound；不是SQLite硬WCET |
| 清理/boot/restart | Proof R1，authority init/cleanup、offline recovery | V7/V12及进程退出/reopen；故意cleanup违例 | 条件适用；非断电/介质或真实boot认证 |
| 论文创新/四阶段必要性 | 最新NOVELTY Matrix/Π模拟 | 仅文献、数学、静态与纸面baseline | YELLOW/NEW_CANDIDATE方法效用；无baseline运行/性能结论 |

测试源码入口：[test_candidate.py](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/test_candidate.py)、[test_minimal_fixes.py](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/test_minimal_fixes.py)。
完整新反例/分类见[THEOREM-INDEPENDENT-REVIEW](../../outputs/rdinp-paper-final-audit-20261009/THEOREM-INDEPENDENT-REVIEW.md)，不可用旧Proof中的PROVEN标签压过它。

## 4. 失败不可遗漏

保留C2 preliminary run `20261008T122520Z-39293005`（不同source，不代替final）、`static-review-v1-failure/`、`static-review-v2-failure/`、`reviews/independent-repair-full-v1.json`及失败工具副本。最终6条前提违例为INITIAL_BUDGET×2、CLEANUP_DISPATCH、CLEANUP、STRICT_TAIL、TERMINAL_PUBLICATION。
源：[RUN-LOG](../../outputs/rdinp-a1-candidate-2-20261008/RUN-LOG.md)、C2索引“负证据”；不要统计所有历史PASS来掩盖失败。
C1原拒绝：[A-FINAL-OWNER-ACCEPTANCE-REVIEW](../../outputs/rdinp-a1-owner-acceptance-review-20261008/A-FINAL-OWNER-ACCEPTANCE-REVIEW.md)。

## 5. 历史证据与真实域资格隔离

- [v30](../../outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md)及后续Python/Node event-time保存结果属于旧候选/有限对照，不是C2回归或真实域证明。
- [旧双向重试勘误](../../outputs/rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)：Day60只覆盖单方向初始loss，不能当成双向连续loss一般保证。
- 历史跨主机校准/Day60材料仍在outputs，本轮不访问端点、不执行脚本；可沿final goal/v30历史索引检索。它们不能让C2的I/C/d/V、clock/storage/tail成为qualified。
- BQualified=false；当前无C2指定域统计/硬界资格。真实域与未来实验必须单独授权、预注册和版本绑定。

## 6. 恢复证据的实际限制

相对链接用于同机器/完整副本。Git第一阶段以安全文本、captured source与manifest为主，raw DB/trace/objects仍本地；在纯Git clone中部分links会缺失。缺失表示“未随此备份携带”，不表示原样本不存在或可重跑补造。看GITHUB_BACKUP_AUDIT及private-audit清单。sourceSnapshotId/runArtifactId/archiveId不能用新Git commit替代。
