# RDINP — A 本地受限 Owner 验收记录

生效日期：2026-10-09（Asia/Shanghai，用户日期）。对象仅为 RDINP-A1-CANDIDATE-2。批准来源：本会话 Owner 的“A 本地验收与研究阶段转换”指令；其先决条件是对既有证据的最终只读确认。该确认现已通过，故按已授予的记录权限生效。不是独立第三方认证、正式 release 或运行域资格。

## 1. 生效状态与固定身份

```text
OwnerAcceptance = ACCEPTED_LOCAL_A_WITH_RESTRICTIONS
AImplementationComplete = true
releaseApproved = false
BQualified = false
finalGoalComplete = false
gitHead = null
```

**结论：A 已正式完成所定义的本地受限验收。** AImplementationComplete=true 只覆盖严格双边、单 SQLite 逻辑资源权威、HTTP/JSON/ES256 静态非生产信任、离线恢复边界的本地实现。绝不等于完整原始研究目标、全程序正确性证明、真实网络确定性或论文已可发表。

| 固定对象 | 不可变身份 |
|---|---|
| 协议候选 | RDINP-A1-CANDIDATE-2 |
| sourceSnapshotId | sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d |
| runArtifactId | sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6 |
| archiveId | sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79 |
| 历史报告 deliveryId | sha256:1b7a0e5cd7bb3348271c91c482b920fc5e6037bc694a4486d6242ba97cd7f7b1 |
| 运行 | runs/20261008T122605Z-5d47e005；52项，25.788s，exit0（历史运行，未重跑） |

本记录是封套之后的追加 Owner 状态记录；不属于原 source/run/archive/delivery 的哈希前像，不另造或回填其身份。旧 OWNER-DECISION-PACKAGE/A-GATE/receipt 中的 PENDING 是当时事实，保持不变；本记录仅对上述固定基线追加生效决定。未来任何源码或运行变更不能沿用本次验收。

## 2. Phase 1 五项生效条件：逐项只读确认

| 条件 | 本轮确认 | 精确依据 / 限制 |
|---|---|---|
| 1. source/run/archive/外部封套一致 | PASS | 27文件source digest、最终run manifest/receipt、leaf manifest 619路径/480对象及12对象delivery均核验；现有源码与捕获源码/对象一致；没有Git HEAD，未初始化Git |
| 2. 同版52=原39+新增13 | PASS | 从captured source AST与原baseline AST核对39方法不变；新增13方法；解析既有execution stdout/stderr和exit，精确方法集合52，最终run source与定向run相同。没有把历史/定向计数累加为52 |
| 3. A-B01关闭 | PASS_LOCAL_REPAIR | 冻结initiator.py:34/60/88–121：draft私有，upper严格验证→持久化成功→正式self.winners；ClockError单独sticky通知主控制器，不由普通REQUEST_FAILED吞掉；合法receipt先持久保存。保存的INTENT/COMMIT/确认clock故障、persist前后异常、竞争/抢占/退出样本重开SQLite无失败阶段ghost或后续阶段发送，COMMITTED知识保留；仍依赖健全存储/非拜占庭条件 |
| 4. A-B02关闭 | PASS_LOCAL_REPAIR | 冻结contracts.py:78/92和Proof T2:33：I从immutable start到首phase origin，进入累计cutoff、全链T2和保守lease前缀；超I首发送前拒绝。固定deadline/R/C/lease/tail未提高，authority.py与Candidate-1字节相同，strict-tail未改。I等号入场仍要求全链严格余量；安全拒绝不算成功活性 |
| 5. 失败/违例保留 | PASS_AS_DISCLOSED | 原始3次Candidate-2运行、静态工具两次失败及工具副本/终端转录、独立复核v1失败及工具副本保留于leaf；一次执行顺序偏差如实披露。复算保留6条：INITIAL_BUDGET×2、CLEANUP_DISPATCH、CLEANUP、STRICT_TAIL、TERMINAL_PUBLICATION。终端转录不是原始stdout捕获；未补造缺失历史证据 |

实际只读动作（均exit0；不是协议测试）：

1. `D:/Anaconda3/python.exe -B assemble_delivery.py delivery-v1`：核验现有封套、leaf每个对象/文件、source和run pins，两套保存review身份；不写任何旧文件。
2. `D:/Anaconda3/python.exe -B -c "import offline_repair_review as a; ... a.review(...) ..."`：只读取既有文件、SQLite私有内存反序列化；3491 checks，39/13精确集合、故障/预算见证，两个private state负控制拒绝；不调用CLI保存或启动协议/测试。
3. 用importlib只加载最终捕获的 `source/review_saved_run.py`，执行 `Review(...).execute()` 和 private `negative_controls(...)`：9732 checks、52个保存测试、6条违例、hash-consistent latch等号变异拒绝；仅读保存结果，不运行测试或HTTP端点、不写原文件。
4. 人工静态阅读冻结initiator/contracts/Proof T2/T3及修复测试源码、旧scope差异与日志；没有用报告摘要代替实际路径检查。

本轮未发现提交证据矛盾或未关闭的 A 范围 blocker。这里“关闭”是 Owner 接受的本地修复范围内成立，不升级为对任意执行无缺陷的证明。

## 3. A1–A7 追加验收状态

旧矩阵不改；下表是其补充状态。CONDITIONAL_PASS 原有条件继续有效。

| Gate | 技术判定（沿用范围） | 本次Owner动作 / 边界 |
|---|---|---|
| A1 合同/schema/API/前像 | PASS | 接受固定候选合同闭包；不认证生产互操作或全规范形式一致性 |
| A2 可运行双端 | PASS | 接受既有真实loopback HTTP→SQLite→签名回复→客户端终态链；非跨主机认证 |
| A3 逻辑资源安全 | CONDITIONAL_PASS | 接受逻辑池/事务/lease/重启实现；容量不是CPU/带宽控制，尾段/清理/storage界未资格 |
| A4 deadline/winner/效果知识 | CONDITIONAL_PASS | 接受两项最小修复；I/C/d/V/clock/scheduler条件保留，不保证无界暂停下按时完成 |
| A5 同次证据贯通 | PASS | 接受保存签名/事件/SQLite一致性；SHA/审计器不是真实执行认证 |
| A6 条件证明与实现映射 | CONDITIONAL_PASS | 接受抽象引理、条件推导及有限实现验证的分层；非全程序证明 |
| A7 版本/归档及人工验收 | CONDITIONAL_PASS | 技术封存已核对；**Owner本地受限接受子项现已完成**。保留限制，Release未批，不把此行改为无条件证明 |

## 4. 永久保留的适用限制

- 严格双边、单诚实逻辑资源权威；不是分布式共识、跨权威原子提交或共同知识保证。
- 稳定身份/幂等/签名诚实性以及SQLite原子持久、无回滚/无旁路写入、boot/clock来源可靠是条件；进程退出测试不是断电/介质故障资格。
- 成功截止、lease strict-tail、清理界依赖真实I/C/d/V、损失/交付/调度/存储上界；有限最大值或本地通过不证明这些硬界。
- UNKNOWN/RECOVERY_REQUIRED允许；HTTP错误/超时不能推断未生效；合法COMMITTED知识不因第二确认失败丢弃；终态后晚回执audit-only，不新增在线恢复。
- 新revision/签名域及required initialBudgetMs不向旧DB或旧消息静默兼容；该版本已知预算值只是未资格fixture。
- 抽象PROVEN、实现TESTED_ONLY、端到端CONDITIONAL、全程序/运行域UNRESOLVED的分类不变。原final-goal仍未完成。

## 5. 补充证据导航与阶段转换

以下链接都指向原始只读材料：

- [固定源码与运行身份](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/identity.json)
- [运行manifest](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/run-manifest.json) / [execution](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/execution.json)
- [leaf manifest](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/candidate-archive-v1/MANIFEST.json) / [外部封套](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/delivery-v1/MANIFEST.json)
- [第一保存复核](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/reviews/full-v1.json) / [第二独立算法复核](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/reviews/independent-repair-full-v2.json)
- [冻结T2/T3](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONDITIONAL-PROOF.md) / [精确diff](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/static-review-v3/EXACT-SOURCE-DIFF.patch)
- [旧矩阵](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/A-GATE-MATRIX.md) / [失败与执行日志](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/RUN-LOG.md)
- [本次学术研究缺口审查](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a-local-acceptance-and-paper-review-20261009/PAPER-RESEARCH-GAP-REVIEW.md)

下一阶段仅为已授权公开文献与只读学术审查。没有启动B、服务器访问、新协议测试、协议增强或多方协商。该固定A基线可作为以后另行批准B研究的输入，不构成B运行许可。完成配套研究审查后停在下一次Owner研究路线决策点。
