# RDINP V3-B0 本地候选整合审阅：性质、证据与放行缺口 v1

日期：2026-09-28。状态：`LOCAL_REVIEW_CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。本文只汇总现有隔离候选和本地复核，不替代研究负责人决定、协议冻结、生产 Schema/枚举或正式实验授权。旧快照和原始证据保持不变。

## 候选范围与可主张性质

| 层次 | 当前本地候选 | 当前可以说什么 | 不可外推之处 |
| --- | --- | --- | --- |
| 双边 V0.5 | [四阶段规范](6g-rdinp-v0.5-reliability-candidate/RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md)、闭合消息/计划 Schema、OpenAPI、状态机与资源账本 | 在**逐操作、逐阶段、逐方向、消息身份筛选后的实际发送流**满足连续丢包界，且每个到达请求在完整处理界内产生可关联响应时，单次请求–响应尝试数 `A_i=(Bq_i+1)(Br_i+1)`，阶段时间守卫 `G_i=(A_i-1)R_i+C_i`。拒绝分支是两阶段，提交分支是四阶段；实际重发必须计入数据报开销。资源可行性和终态判断还以权威事务、租约、发布预算、时钟桥接、线长及认证为条件。 | Day60 只验证单方向初始丢包，不能证明双向一般命题。若 COMMIT 效果未确认，按时终态保持 `UNKNOWN/RECOVERY_REQUIRED`，不能因本地截止推断对端未提交，也不能把租约后回执追认为按时成功。样例参数不是实际硬界。 |
| 固定 N 方 V0.6 方案 B | [隔离候选](6g-rdinp-v0.6-nparty-option-b-candidate/README.md)：N≥3、单个非拜占庭资源权威、PREPARE/VOTE 与 DECISION/ACK 两波、持久单点决定 | 本地模型、SQLite journal、成员 outbox、Schema/绑定和跨组件合成回路可检查“只有全员及时 ACCEPT 且资源可行才 COMMIT；持久 COMMIT 后缺 ACK 不回滚”；每成员每波仍需独立双向流界和计划预算。 | 尚非双边 V0.5 的获批扩展；无互操作端点、目标存储/签名/时钟/无线资格，也不解决多资源权威共识。成员本机的 `TIMELY_*` 需额外时钟桥接界。 |
| D7 统计身份链 v3 | [隔离候选](rdinp-v3b0-d7-registry-v3-candidate/README.md)及 [v7 测试记录](rdinp-v3b0-d7-registry-v3-candidate/test-report-v7-20260928.json) | 七字段键 `(claimId, operationClassId, stratumId, runtimeStratumId, faultStratumId, claimMetric, independentBlockId)` 在 schedule→registry→plan→evaluation 的本地审计中无损；Python 与 Node 对四层候选 Schema 做精确字节 pin 和形状校验。 | 源输入/预注册字节检查是可选且不等于来源认证；不是生产 builder/ledger/聚合器，也不确定 claim 独立性、M/N、p/c 或正式统计资格。 |

## 2026-09-28 本地复核

在各候选目录分别执行 `D:\Anaconda3\python.exe -B -m unittest discover -s tests -q`（D7 用 `-s .`）：V0.5 **174/174**、V0.6 **103/103**、D7 **22/22**，均以退出码 0 结束。另在 V0.5 执行 `node security/test_digest_and_signature.js` **7/7**、`node security/test_compact_cbor_binding.js` **6/6**，退出码均为 0。环境为 Python 3.13.9、Node v24.15.0。这是当前本地执行结果，不是远端、独立双端、真实无线或断电持久性测试。V0.6 Python 套件包含可用 Node 时的跨运行时向量；上述总数不得当作独立网络实验样本数。

本次审阅的关键输入 SHA-256（原始文件未修改）：

| 输入 | SHA-256 |
| --- | --- |
| V0.5 `RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md` | `bf6df69935a54e53e024139515835b9ef55ed989339d1ff1f10cba556dc5f3dc` |
| V0.5 `negotiation-message.schema.json` | `bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd` |
| V0.5 `negotiation-phase-plan.schema.json` | `15b05275c93b1c7578aa0e1bfeee2cbac094914c2f2d8db78d7aa790b0effa67` |
| V0.5 `negotiation.openapi.yaml` | `2aa5af68fb5f1002e98f6416925439578a71172c9274a61753e12607669b43bb` |
| V0.6 `group-message.schema.json` | `7eacfc87ed19c5081c82a3499e0b38e39480087454e2b59f125399ff0d53db9c` |
| V0.6 `group-plan.schema.json` | `f0fc0dd4e7585557812c54dc15dad727a0d9f523c6e3e7f70675a8da7275a088` |
| D7 `test-report-v7-20260928.json` | `e38424b3f8dd42e3f57ec1f520d046c1adc86517d3e4b96cfe12dcd4e9088dae` |

## 阻断与下一门禁

1. [负责人输入表](rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍为 `approved=false`、`protocolDecisionFrozen=false`、`formalHostRunAllowed=false`；D1–D11 未选择。先按[决策顺序](rdinp-next-owner-decision-gate-v1-20260924.md)请负责人选 D1 主张层级。建议 C：条件式协议定理与指定运行域统计结论分开；这只是建议，不是既成批准。若走统计路线，再决定 D7 故障层/源 `stratumId` 身份及 p、置信度、独立 block、M/N。
2. 与协议线缆/终态有关的待决语义须单独签收：[PROBE 同 attempt 异内容如何通知](rdinp-v3b0-probe-collision-owner-decision-card-v1-20260926.md)、[INTENT 到期重放](rdinp-v05-expired-intent-replay-open-decision-v1-20260925.md)、[租约后 COMMIT 恢复](rdinp-v05-post-lease-commit-recovery-owner-decision-card-v1-20260928.md)、[是否纳入 N 方](rdinp-v05-multiparty-scope-gap-v1-20260925.md)。现有推荐不等于修改生产消息类型、原因枚举或终态。
3. 真实 `D/Rmax`、完整 `C/V`、逐流方向丢包与复制政策、资源控制器/租约释放、目标持久性、签名信任根、跨时钟转换及线长/MTU 硬界尚无可辩护资格证据。没有硬界，只能维持条件命题或另行预注册统计运行域；本地 PASS 不改变 `BLOCKED_NOT_QUALIFIED`。
4. 待负责人确认语义后，把同一版本的规范、生产 Schema/API、双端实现、claim registry、预注册计划与负例同步更新，先做本地互操作门禁；仅在另行获得用户明确协调/授权时，才考虑正式跨主机实验和证据评审。

此审阅记录完成的是候选整合与本地回归，不代表[最终目标](rdinp-final-goal-v1-20260924.md)已完成，也不改变当前目标为进行中的状态。
