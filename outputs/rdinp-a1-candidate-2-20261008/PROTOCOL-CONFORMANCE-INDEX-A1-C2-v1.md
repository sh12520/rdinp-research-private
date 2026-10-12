# RDINP-A1-CANDIDATE-2 — 最小修复证据索引

范围：严格双边/单 SQLite 逻辑资源权威；只修 A-B01/A-B02。新索引，不修改历史 v30 或 Candidate-1。OwnerAcceptance=PENDING，releaseApproved=false，BQualified=false，finalGoalComplete=false。

## 固定身份

| 对象 | 本版身份 / 来源 |
|---|---|
| Revision | RDINP-A1-CANDIDATE-2 |
| Git HEAD | null；workspace git rev-parse 返回not a git repository |
| sourceSnapshotId（完整27文件） | sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d |
| runArtifactId（最终52项） | sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6 |
| archiveId（leaf 619paths/480objects） | sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79 |
| 报告封套 | delivery-v1/MANIFEST.json、RECEIPT.json、VERIFICATION.json；独立deliveryId，不等于前三者 |

## 主证据链

1. **基线/变更**：BASELINE-IDENTITY.json、baseline-source/ 精确25文件；static-review-v3/EXACT-SOURCE-DIFF.patch，SHA e6763334be739bd84357720e703f93500d7e91451d84698544db1f090533d0d3；STATIC-SCOPE-REVIEW.json 检查36。原39方法AST相同；authority.py/endpoint.py/events.py逐字节相同。
2. **合同/证明**：CONTRACT.md、SIGNING-AND-PREIMAGES.md、三schema/OpenAPI、CONDITIONAL-PROOF.md（T2含I；T3尾段不变）。phase1-static-audit-v1.json 检查22，是8文件合同子集，sourceSnapshotId a6d048c4…不是完整sourceSnapshotId。
3. **先定身份再运行**：runs/20261008T122554Z-a2fb2d97 定向13/13，3.623s，exit0，runArtifactId sha256:40b0447dc19d3c8643433e3b35210d3fc48fa7a2408a35fa0941f01dab6c3818；与最终完整运行同source。
4. **最终完整回归**：runs/20261008T122605Z-5d47e005/identity.json、source/、execution.json（Base64原stdout/stderr/sha/exit）、run-manifest.json、run-receipt.json、cases/：39原有+13新增=52项，25.788s，exit0。不把定向/历史计数加进本轮52。
5. **第一离线复核**：以最终 captured source/review_saved_run.py 执行，仅读已保存文件；reviews/full-v1.json，PASS_WITH_EXPLICIT_SCOPE_LIMITS，52项/9732checks，343签名raw、168SQL请求joins；hash-consistent latch等号变异拒绝。
6. **第二独立算法**：offline_repair_review.py（不导入实现/测试/第一复核器），SHA 4636bf3cc3453846d9429b12e1a18a427c1ded9ca666e5a53762546321b0a961；reviews/independent-repair-full-v2.json（3491 checks）及independent-repair-targeted-v1.json（3027）；重开SQLite、精确方法集合、I/预算/无ghost/保留receipt复算；两个private state负控制拒绝。
7. **语义路径复查**：SEMANTIC-REPAIR-REVIEW.md；保留T2归纳条件、私有draft/upper/persist/formal winner事件分离与永久存储失败限制。
8. **归档/交付**：candidate-archive-v1 的MANIFEST/RECEIPT/VERIFICATION，619paths验证；本索引、A-GATE-MATRIX.md、OWNER-DECISION-PACKAGE.md及封存后checkpoint在独立外部delivery-v1中，无自hash环。

## 负证据与所有实际尝试

- preliminary directed runs/20261008T122520Z-39293005：13/13 exit0，但source0311bde4…，且发生在修复scope auditor前；保留，不作为最终同版验收替代。
- static-review-v1-failure/：GBK默认解码错误；static-review-v2-failure/：substring把phase_start误判为第二个start。失败工具副本及转录保留。命令批次未按失败停止的程序偏差已披露，随后按顺序重作定向和完整验证。
- reviews/independent-repair-full-v1.json FAIL，及offline_repair_review-v1-failed-source.py：原post-leaf报告应对照其外部封套而不是较早leaf快照；v2修正引用，不降低协议条件。原封存source/run/archive/delivery全部再次核对。
- 最终运行保留6条前提违例：INITIAL_BUDGET两条、CLEANUP_DISPATCH、CLEANUP、STRICT_TAIL、TERMINAL_PUBLICATION。通过表示检测/保存符合预期，不表示这些配置获真实时限资格。
- 旧静态审计纠错：Candidate-1 phase1-static-audit-v3.json实际21项，不是旧报告写的22。此补充纠正描述，旧文不动；Candidate-2新增I检查后合同audit才是22项。

## 历史身份（只作来源，不作此版资格）

Candidate-1 source4183c7e7… / run d7f81937… / archive9f1cbb5c… / delivery49205e34…；原拒绝验收见../rdinp-a1-owner-acceptance-review-20261008/A-FINAL-OWNER-ACCEPTANCE-REVIEW.md。历史v30仍sha256 ce8e007edb822c8fdb6760761c82c3d27a4aa4917aa7b6346e511f79ce226ac6。不引用旧513项或Node有限对照作为新候选完整回归/运行域资格。
