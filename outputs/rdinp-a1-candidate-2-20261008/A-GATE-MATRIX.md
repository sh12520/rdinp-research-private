# A1–A7：Candidate-2 重新提交验收矩阵

判定是本轮候选自查与独立算法复核建议，不是 Owner 签署。`OwnerAcceptance=PENDING`；releaseApproved=false；BQualified=false。PASS 仅限所列本地 A 范围；不将时间/存储前提隐藏为无条件成立。

冻结源：`sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d`（27 文件）；完整同版运行：`runs/20261008T122605Z-5d47e005`（52/52）；技术归档：`sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79`（619 paths）。本表为封存后的外部报告，纳入 delivery-v1，不回填 leaf。

| Gate / 最小条件 | 本轮状态 | 精确规范/实现/同版证据 | 仍有的限制 |
|---|---|---|---|
| A1 单一合同、schema/API、身份前像 | PASS | CONTRACT C1/C4/C5；SIGNING supplement；contracts.schema required initialBudgetMs；contracts.py:78/92；phase1-static-audit-v1.json 的22项；static-review-v3 的36项；test_v1*、test_b02_initial_budget_closed_schema_and_bound_digest | 版本/签名域升级，仅新候选；不对旧DB静默迁移；静态检查不是完整规范一致性证明 |
| A2 实际可运行双端 | PASS | 原 test_v2_actual_four_phase_chain、test_v2_actual_rejection_two_matching_decisions、test_v2_standalone_cli_real_dual_endpoint；full run 对应 cases/ 的 inputs、raw、双方 events、SQLite；endpoint.py/authority.py 与原基线未变 | localhost 实际HTTP/SQLite，不是审计器模拟双端；不代表跨主机资格或第二语言实现认证 |
| A3 逻辑资源安全、清理、重启 | CONDITIONAL_PASS | CONTRACT C3；Proof S1/S2/T3/R1；原 test_v5*、test_v6*、test_v7*、test_v10*、test_v11*、test_v12*；reviews/full-v1.json 的81个效果prefix、22个唯一commit、49个最终资源检查；authority.py byte相同 | 保护逻辑配额，不是物理资源；严格尾段、清理/boot/存储需实际界；保留故意 STRICT_TAIL 违例，不算真实资格 |
| A4 deadline、唯一winner/终态、效果知识 | CONDITIONAL_PASS | initiator.py:34/60/103/119/152/173；CONTRACT C4/C5；Proof K1/T1/T2；7项 b01测试（含persist前后两个fixture）、6项 b02测试；原v8/v9/v12未改继续通过；reviews/independent-repair-full-v2.json 的重开DB/无后续阶段发送/known COMMITTED 证据 | I/C/d/V/scheduler 实际界未资格；永久存储失败不保证修复/发布；终态后晚回执audit-only，不承诺在线unknown关闭 |
| A5 签名/事件/SQLite效果同次贯通 | PASS | reviews/full-v1.json：343签名raw，168请求/arrival SQL joins，51持久winner→合法latch joins，9732总检查；独立修复复算3491检查；private cutoff/ghost/I控制拒绝 | 字节/签名/状态一致性，不是不可抵赖执行证明；role clock只在本机时域比较；SQLite INSERT不等于durable return |
| A6 条件证明与实现相符 | CONDITIONAL_PASS | CONDITIONAL-PROOF T2:33、T3:43；SEMANTIC-REPAIR-REVIEW.md；contracts.Contract prefix/guard；同版39+13含全部四个累计cutoff等号拒绝 | 抽象S1/S2/T1归纳/计数与unknown不可区分；具体代码仅有限测试与审查；全程序证明、硬界、任意崩溃/介质故障UNRESOLVED |
| A7 同版可追溯包与人工验收 | CONDITIONAL_PASS | identity/source27→execution52→run-manifest/receipt→两套review→candidate-archive-v1/MANIFEST/RECEIPT/VERIFICATION（619paths/480objects）→delivery-v1；原归档/外部封套pins再次复核；精确diff保留 | 技术封存已完成；Owner接受/正式release尚未批准；HEAD=null；最终外部报告以delivery对象为准，不回改leaf checkpoint |

结论：A-B01/A-B02 推荐在本地候选范围关闭并重新申请 A Owner Acceptance。没有在本轮发现仍需扩展语义修复的 A blocker；这一判断不是全程序无缺陷证明。A7 的人工动作尚未完成，不能据此自动宣布 A 已完成。
