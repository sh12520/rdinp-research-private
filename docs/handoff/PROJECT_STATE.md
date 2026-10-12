# RDINP — 研究状态快照

2026-10-12 · 本地文件/本会话Owner决定的交接记录，非新协议验收。
所有未特别说明的路径相对项目根；旧报告按原时间解释。

## 1. 目标与当前阶段

最终目标：在明确时延/连续损失/资源条件下，有界协商与一致资源效果的版本化协议、接口、实现、证明及可审计运行域证据；不是无条件无线保证。
源：[final goal](../../outputs/rdinp-final-goal-v1-20260924.md)。

当前实际范围已由Owner收窄为严格双边、单诚实SQLite逻辑权威，A优先、B后置。
A本地受限实现验收已完成；当前停在论文终审后的Owner决策门禁，研究评价YELLOW。
本轮只持久化交接、静态文件/安全审计和提交准备。
追加备份授权已生效：允许安全本地提交、个人Private远端创建/推送；执行状态见
[BACKUP_EXECUTION](BACKUP_EXECUTION.md)。CLI账号sh12520已认证，GitHub Private/main备份完成；
仅独立灾备位置仍待指定，不涉及研究授权。
源：[验收记录](../../outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md)、
[最新研究决策包](../../outputs/rdinp-paper-final-audit-20261009/OWNER-NEXT-DECISION.md)。

## 2. 固定基线（不要用未来Git身份替换）

| 字段 | 值 |
|---|---|
| revision | RDINP-A1-CANDIDATE-2 |
| sourceSnapshotId | sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d |
| runArtifactId | sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6 |
| archiveId | sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79 |
| deliveryId | sha256:1b7a0e5cd7bb3348271c91c482b920fc5e6037bc694a4486d6242ba97cd7f7b1 |
| historical gitHead / 当前根HEAD | 历史null永久保留；根已初始化main，当前HEAD以git rev-parse HEAD及BACKUP_EXECUTION为准 |
| OwnerAcceptance | ACCEPTED_LOCAL_A_WITH_RESTRICTIONS（追加状态） |
| AImplementationComplete | true，仅批准的本地A范围 |
| releaseApproved / BQualified / finalGoalComplete | false / false / false |

捕获源码：[identity.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/identity.json)
及同运行 `source/`。身份来源是该文件、run-receipt及验收追加记录，不是目录名猜测。

## 3. 完成程度与缺口

| 工作目标 | 当前结论 | 证据入口 / 限制 |
|---|---|---|
| 同版规范/schema/API/签名前像 | DONE_LOCAL_A | [CONTRACT](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONTRACT.md)、同目录schemas/OpenAPI；不证明全规范无矛盾 |
| 实际双端与持久效果 | DONE_LOCAL_A | [C2索引](../../outputs/rdinp-a1-candidate-2-20261008/PROTOCOL-CONFORMANCE-INDEX-A1-C2-v1.md)：历史真实loopback HTTP→SQLite→签名→客户端链，不是跨主机 |
| A-B01私有winner/clock、A-B02初始化I | CLOSED_IN_ACCEPTED_SCOPE | [Owner记录](../../outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md)五项确认；有限故障证据，不是任意IO保证 |
| 资源安全/截止/证明映射 | CONDITIONAL；新泛化告警待决 | [独立审查](../../outputs/rdinp-paper-final-audit-20261009/THEOREM-INDEPENDENT-REVIEW.md)；H重排反例、margin等号、负载/存储/clock前提 |
| 本地回归与保存复核 | PASS_TESTED_ONLY | 最终52=39+13，exit0；第一9732、第二3491保存检查，不能相加作成功实验数 |
| 同版归档与A人工验收 | DONE_WITH_RESTRICTIONS | leaf619paths/480objects、独立delivery；旧PENDING不回写；A7仍CONDITIONAL_PASS |
| 最邻近文献/论文主线 | RESEARCH_REVIEW_DONE；价值未验证 | [创新审查](../../outputs/rdinp-paper-final-audit-20261009/NOVELTY-FINAL-AUDIT.md)：YELLOW，P1候选，TAC正文缺失 |
| 公平B2/B3/B4/方法效用 | PAPER_DESIGN_ONLY；执行未授权 | [可行性报告](../../outputs/rdinp-paper-final-audit-20261009/PAPER-VIABILITY-ASSESSMENT.md)；D5待批 |
| B真实运行域/真实硬界 | BLOCKED_NOT_QUALIFIED；冻结 | 无当前候选的指定域资格；历史Day60不能外推，见[旧勘误](../../outputs/rdinp-v04-bidirectional-retry-erratum-v1-20260924.md) |
| Release/论文发表/最终目标 | NOT_COMPLETE | Owner尚未批准release；无性能优越性、6G物理联合优化或多方证据 |

没有正在运行的新研究任务；不得因旧自动化提示“继续”越过本次停止点。
旧D1–D11与2026-10-09论文D1–D6属于不同决策命名空间，不按字母覆盖；见OWNER_DECISIONS。

## 4. 关键目录

- `outputs/rdinp-a1-candidate-2-20261008/`：当前固定本地A源码、历史runs/reviews/leaf/delivery。
- `outputs/rdinp-a-local-acceptance-and-paper-review-20261009/`：追加Owner接受及初次论文差距。
- `outputs/rdinp-paper-theory-research-20261009/`：前轮科学问题/联合证明/最小baseline。
- `outputs/rdinp-paper-final-audit-20261009/`：最新四份终审；先读Owner包与理论告警。
- `outputs/rdinp-a1-candidate-20261008/`、`rdinp-a1-owner-acceptance-review-20261008/`：C1及REJECT_AND_FIX历史，不可删除。
- `outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md`：旧候选导航，不能用来替换C2。
- `outputs/`其余版本、Day60/V2/V3证据、`work/`下载/演示、`tmp/`均保留；上传范围另审。
- `work/acp_repo/`：ACP第三方Git检出，不是RDINP；HEAD与remote见备份审计。

## 5. 恢复与备份限制

本组文档+AGENTS保存有效上下文；详证据索引避免复制报告。第一方审查文本及核心源码已备份到GitHub Private；原始数据库/不可变对象/敏感结果/第三方资料仍分层留本机。**GitHub代码备份完成不等于全量灾备完成**。跨机器若缺原始路径，只能恢复设计/决定，不能宣称已独立复算全部历史。
先读GITHUB_BACKUP_AUDIT及BACKUP_EXECUTION。Owner已批准main/根初始化和审计后备份；
远端已通过CLI确认为sh12520，后续仅复核已有Private仓库；原始证据需明确安全独立目标。
Git新commit不回填旧运行HEAD。
