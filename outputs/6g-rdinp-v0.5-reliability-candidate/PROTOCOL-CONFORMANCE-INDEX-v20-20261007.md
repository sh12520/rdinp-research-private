# 协议候选导航 v20：D7 原始输入绑定的完整 evaluation

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)和
[索引 v19](PROTOCOL-CONFORMANCE-INDEX-v19-20261007.md)保留原样。

[D7 新评价路径](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/README.md)：
完整七字段 registry→plan→新 raw bytes→独立 Python/Node block→完整 evaluation，
比较两种实现的**全部 canonical evaluation bytes**。
[输入 Schema](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/raw-input-bundles-v1-candidate.schema.json)
8 个 bundle 必填字段；[输出 Schema](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/raw-bound-evaluation-v1-candidate.schema.json)
23 个 root / 11 个 entry 必填字段，14 个资格 gate 固定 false，另 qualified=false。
不是对不透明 block/result/旧 child DTO 进行信任聚合。

每个计划 key 保留一个槽；ABSENT_BUNDLE、INCOMPLETE_ENDPOINT_RECORDS、
RECOMPUTED_BLOCK 分别保留，PASS/FAIL/MISSING 加总始终等于完整计划分母。
合法未配记录仅记原因未知；格式/来源/身份坏输入拒绝整批，不静默删样本。
保存 block 若非 null，必须与 raw 重算完整 bytes 相同。
allSubmittedBundlesAudited 不混同 allSubmittedBundlesRecomputed，
无提交时 vacuous true/completeBlockCount=0 不代表存在证据。
相同 runtime/fault 的不同 source stratum 与 D-only/Rmax-only key 不丢失。

[最终 21 项报告](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/test-report-v1-20261007.json)：
**21 项 / 49.379 秒 / exit 0 / OK**。
[最终调用记录 v2](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/local-run-v2-20261007.json)
46 次顶层实际 Node 调用：45 次评价 CLI、1 次 inline 六项 source-byte pin 负控。
Node diagnostic.valid 19 次、拒绝 26 次，其中 3 次评价包含未配完整 bundle。
19 包含四次“真实 Node 成功返回后人为损坏给 Python”的门禁负控，
不能解释为 19 次 Python 发布成功，更不是独立科学样本。
嵌套 Node 身份上下文进程不在顶层计数中。

混合输入回归：4 计划槽得到 1 PASS/3 MISSING，
同时保留 1 完整、1 未配完整、2 未提交的不同证据状态。
错误输入/坏第二 bundle 不发布半份评价，缺 Node/两实现 bytes 不同不 fallback。
[20 项通过 checkpoint](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/local-run-v1-20261007.json)、
[四份源码快照](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/test-source-checkpoint-20-v1-20261007.json)、
[早期观察勘误](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/development-observation-erratum-v1-20261007.json)
均保留；不覆盖错计数记录，也不把 unit OK 当作汇总正确证据。

本轮复核历史 132/7/34/12/16/34 个 report pins 未变。
[513 项快照](cross-runtime-signed-trace-resource-test-report-v4-20261007.json)、
D7 22/execution 10/raw 11/block 13/Node 17/本轮 21 是独立套件，不能合成一个测试总数。
生产端点写入和旧 execution-row 格式未迁移；无真实故障/采样/独立性/主机资格。
旧 Profile/Schema 的 semantic/completion 常量冲突、
[R2+L2](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)仍待决，
semantic PASS/晚 terminal 仍不升级 D11 latch。
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍 false；
D7 v2/v3 未获批准冻结，D1–D11 及真实 D/Rmax/资源/多方/跨主机资格不变。
[V0.4 单方向初始丢包勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)仍有效。

下一步版本化本地回归入口，以及四阶段资源/截止/终态证明义务对照。
无远端、部署、生产 Schema/线上枚举、正式矩阵/实验重跑、sudo/namespace。
全目标保持 active，未宣称完成。

