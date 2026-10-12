# RDINP-A1-CANDIDATE-2 — Owner 重新验收决策包

## 建议与边界

**建议重新申请 A Owner Acceptance；建议接受仅限本地 implementation-complete 候选，并保留既定条件/限制。** A-B01/A-B02 在已批准最小修复范围内有代码、定向验证、全部39项同版回归及两套离线复核支持关闭。未发现须改变 G1–G6/immutable start/strict-tail 的剩余 A blocker。

这不是 Owner 签署或正式 release。`OwnerAcceptance=PENDING`，`releaseApproved=false`，`BQualified=false`，`finalGoalComplete=false`。A7 人工验收未完成；全程序正确性/任意故障下保证也未证明。

## 1. 提交的精确基线

候选源码与报告目录：`outputs/rdinp-a1-candidate-2-20261008/`。验收应读取最终运行的 captured `source/` 或内容对象，不凭当前文件名猜版本。

| 身份 | 值 |
|---|---|
| Revision | RDINP-A1-CANDIDATE-2 |
| sourceSnapshotId | sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d |
| runArtifactId | sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6 |
| archiveId | sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79 |
| Git HEAD | null（未初始化Git） |
| 最终运行 | runs/20261008T122605Z-5d47e005，52项/25.788s/exit0 |
| 外部报告封套 | delivery-v1/MANIFEST.json、RECEIPT.json、VERIFICATION.json；另有deliveryId |

精确diff：static-review-v3/EXACT-SOURCE-DIFF.patch（sha256 e6763334be739bd84357720e703f93500d7e91451d84698544db1f090533d0d3）。27文件闭包，18个既有文件变更+2个新工具/测试文件；7文件未变。生产外部Schema、原Candidate-1、v30均未改。资源权威、HTTP端点、Clock三模块字节不变；原39测试方法AST不变。

## 2. 两项 blocker 的关闭证据

| 问题 | 最小修复 | 验证与结论 |
|---|---|---|
| A-B01 暂存winner/ClockError | initiator.py:34/60/103/119：私有draft；合法upper后持久化成功才成为可消费winner；ClockError单独sticky传播，禁止后续推进；receipt先单独持久保存；winner persist异常恢复pre-winner状态并停止 | test_minimal_fixes.py的7个b01方法：INTENT/COMMIT/确认单次clock恢复、抢占、竞争attempt、persist前后两fixture、私有draft进程退出；重开SQLite无失败阶段ghost、无后续phase sends，COMMITTED未丢。独立reviews/full-v1及independent-repair-full-v2复算。推荐CLOSED_FOR_RESUBMISSION，非Owner已关闭 |
| A-B02 初始预算I遗漏 | contracts.py:78/92及schema：I为immutable start→首phase origin；累计可行性和保守lease前缀含I；initiator.py:173超I在首发送前拒绝；Proof T2分离I/C/d/V，不改变deadline/strict-tail | 6个b02方法：预算足够、等号、+1ns不足、900ms有限延迟、四阶段累计等号Contract拒绝、schema/digest绑定；原deadline/R/C/lease不增。独立预算复算340/600/860/1120ms，各有严格slack。推荐CLOSED_FOR_RESUBMISSION |

## 3. 实际执行与保留的失败

- 按修正后静态审查→定向13→完整52执行；最终39原有+13新增全部通过，未删样本、弱化条件或相加历史计数。完整运行含真实loopback HTTP→服务端持久事务→签名响应→客户端终态，非审计器替代双端。
- 第一保存结果复核PASS：9732检查/343签名raw/168SQL请求joins；第二独立算法PASS：3491检查，另定向复核3027；均只是已保存文件复算，不是新协议运行或执行真实性认证。独立源见offline_repair_review.py。
- 协议测试本轮无失败；静态辅助脚本两次失败、离线复核一次失败及其精确源均保留。一次批次未因静态失败停止的偏差已披露，早期13项不作为最终同版证据；之后按序重作。见RUN-LOG、索引负证据区。
- 故意前提违例全部保留：I超预算两条、清理dispatch/total、尾段超界、最终发布超界。其测试通过不等于这些前提成立。
- 原报告“静态22项”纠错：旧实际21，新合同静态22，新scope静态36；不得混用测试数量/源码子集身份。历史原文未覆盖。

## 4. A1–A7 状态

| A1 | A2 | A3 | A4 | A5 | A6 | A7 |
|---|---|---|---|---|---|---|
| PASS | PASS | CONDITIONAL_PASS | CONDITIONAL_PASS | PASS | CONDITIONAL_PASS | CONDITIONAL_PASS，Owner待批 |

精确来源、限制和判定范围见A-GATE-MATRIX.md。A3/A4/A6的条件不是以外部前提掩盖已知反例：本轮两条已知实现/预算反例已直接修复；时间界/持久化假设仍必须明说。

## 5. 更新证明及回归风险

CONDITIONAL-PROOF.md T2现在含I；SEMANTIC-REPAIR-REVIEW.md给出事件分段、归纳与异常/退出路径。抽象容量、单一权威状态机、双向丢包计数与unknown不可区分只在各自模型内证明；实际代码/有限枚举为TESTED_ONLY；时间/存储/签名诚实性及忠实实现为CONDITIONAL；全程序证明/真实域资格UNRESOLVED。

新receipt持久化占用C，winner持久化占用d或最后V；实际域必须重新满足界，不能继承旧域资格。新增required initialBudgetMs及版本/签名域升级不与旧消息/DB静默互通。并发由原cv串行器保护；永久存储失败/磁盘回滚仍不保证cleanup/按时发布。strict-tail guard及资源事务未改、原等号/竞争/重启/迟到/unknown回归全通过，但不声称覆盖任意故障。

## 6. 尚未完成的批准/资格

本轮未发现未修的A范围blocking反例。仍需Owner对以上固定字节基线作最终A接受决定；正式Release另行批准。B的实际主机/端点授权、运行域D/R/C/d/I/V/尾段/清理/boot/storage资格、统计方案、生产信任均后置且冻结，不应借此再扩展A，也不得宣称已完成。

Owner现在只需决定：是否接受本固定Candidate-2作为受限本地A基线。推荐**接受本地A，保留全部条件与B/Release冻结**；替代是再安排只读最终Owner复核。若复核发现新实质反例，单独最小修复授权，不自动继续扩展或签发。

接受后该包可作为未来单独授权B研究的版本输入；“可作输入”不等于允许启动B或保证最终B可资格化。当前停止于重新提交，等待Owner决定。
