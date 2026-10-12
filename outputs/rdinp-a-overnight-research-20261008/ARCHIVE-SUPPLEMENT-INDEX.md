# v30 补充归档索引 — 离线研究，不是下一正式协议版本

Parent: [原v30](../6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md)，SHA `ce8e007edb822c8fdb6760761c82c3d27a4aa4917aa7b6346e511f79ce226ac6`。v30保持原样；本页不是v31、release或冻结批准。

纳入已满足本次有限归档审查条件的内容：

1. [Node原始运行](../rdinp-v05-trace-time-node-candidate-v1/local-run-v1-20261008.json)，SHA `874f6b761a19aa615ae47f43628d5203bf51a28efbd9a07ffa6b6682e0a83616`。
2. [独立离线复核v2](evidence-review-v2.json)：7保存测试、106调用、66对照，19成功完整输出相等/事件投影复算，47拒绝的独立违规见证，283pins一致及3种旧来源快照匹配。
3. [复核范围与缺失边界](EVIDENCE-AUDIT.md)、[离线checker](audit_saved_evidence.py)。
4. [首次审查失败](evidence-review-v1.json)与[初版checker源码](audit_saved_evidence_source_v1.py.txt)也保留；不隐去失败或把修订审查当原协议重跑。

sourceSnapshotId = sealed-archive-v1/ARCHIVE-MANIFEST.json内source descriptor摘要；runArtifactId = 原始Node run的SHA；archiveId = 该manifest外置SHA封套sealed-archive-v1/ARCHIVE-RECEIPT.json。三者不同，不能以v30或日期替代。receipt缺失或验证失败即未封装完成，不能仅凭此索引推定成功。source descriptor是多代际研究来源集合，不是单一可执行A版本。

另纳入限定复核的SQLite尾段原run、8份保存DB bytes及saved-sqlite-review-v1.json；4个反例不隐去。新规范/伪代码/证明/矩阵/决策包只归类RESEARCH_DRAFT，不放进“已批准协议”。

资格：SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED。保存结果相容性与归档完整性不是及时成功、唯一latch、SQLite效果、实际双端或运行域资格。所有原科学资格gates不变；未合并历史513测试与本次数据。
