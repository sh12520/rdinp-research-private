# V0.5 两阶段拒绝 / 四阶段提交的三流组合 v1

2026-10-08。隔离本地候选，`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
旧协议、生产消息 Schema/枚举、B0/D7 registry 与历史证据不变。

## 本次推进

[单阶段三流](../rdinp-v05-phase-flow-link-candidate-v1/README.md)已有 [Node 有限向量对照](../rdinp-v05-phase-flow-node-candidate-v1/README.md)，但不能把四次独立通过直接宣称一次完整协商。
旧完整 transcript/trace/bundle 已覆盖选定消息、请求历史、双向 loss 观察、资源账本等不同层次；本接口不取代那些审计，也不冒称它们没有已有保护。新增部分将单独的 responder egress 记录逐阶段接入完整消息语义，并检查**未选定的提供响应**的业务 body 一致性。

[audit_negotiation_flow_bytes](negotiation_flow_v1.py)接收四个必填参数：plan bytes、negotiation record bytes、外部 plan SHA、外部 record SHA。plan 固定代际；record 是闭合的 `recordVersion/qualificationStatus/sourcePhasePlanSha256/declaredTranscriptTerminal/phases` 对象。[新 Schema](negotiation-flow.schema.json)仅约束候选证据，不是生产线上消息。

每条 phase 是 `phaseId/flowBase64/flowSha256/selectedArrivalIndex`。完整嵌套 flow bytes 与 SHA 保留，不重序列化来伪造原 bytes。单阶段审计证明所选 arrival 对应提供的 request egress，且有唯一关联、完全相同 bytes 的 response egress。索引只能是已有整数事件索引，boolean 不接受。声明拒绝必须恰有 INTENT_INITIAL/INTENT_REPLAY；声明提交必须有四个正确顺序阶段。

各阶段所有提供的 arrival response body 须等于该阶段所选 response body；随后实际调用固定旧 `audit_complete_transcript_bytes`，检查跨阶段参与者、negotiation、profile、INTENT/COMMIT replay、OFFER→COMMIT→receipt 绑定及所选 messageId/nonce 唯一性。INTENT 与 COMMIT 保持不同 requestId/operationId，不做 D7 操作域 alias。

响应 egress 可重排，重复 arrival 保留不同事件，各需一条提供 egress；完全相同的 response bytes 可重复出现。这不新增线上 nonce 冻结策略。未选定响应的全局 freshness、真实资源权威、是否实际被接收/及时验证/锁存，均没有由本接口证明。

实际提供 endpoint 数据报逐条相加，不按 distinct attempt 折叠。输出两分支候选上限分别 36/72，deadline 候选值 1000/2000 ms、lease 2100 ms，**仅抄固定候选 plan**，没有测量或资格含义。parent bytes 64 MiB、单 flow 16 MiB 上限仅为本地输入防护，不是获批 MTU/缓存/WCET。

## 有限本地结果

[实际运行](local-run-v1-20261008.json)：7 项 unit / 1.272621 s / exit 0，failure/error/skip 均 0；202 个历史与本次来源 pins 前后相同。保留 48 份完整 record Base64/SHA、结果及调用 journal：8 个结构自洽、40 个拒绝，含 7 项私有依赖读入漂移负控；未改实际文件。

实际原函数调用 59 次单阶段 flow、14 次完整 transcript；包装器委托给真实原函数，不制造通过结果。这是同一 Python 运行时组合，不是新接口的独立 Node 验证或 73 个科学样本。未重跑原历史 unit 套件。

正例覆盖两个分支、1/2/9 个重复 arrival、second attempt、所选到达与响应 egress 重排。负例覆盖闭合字段、branch/phase 数量顺序、选定索引、流 SHA 与 bytes 脱离、缺 response egress、跨 negotiation/request/operation、重放业务变化、未绑定 OFFER/receipt、外部 hash、未审阅 plan 自重算及来源漂移。

两个冲突反例只改变未选定 response 的业务 body（OFFER resourceEpoch 或 receipt acceptedResourceEpoch），重算稳定 digest 并保持完整 pair/三流绑定。旧单阶段 flow 审计仍 true，新组合接口拒绝。同阶段每对消息有效不足以说明它们的业务决定一致；此结论不等于真实 responder 产生冲突，也不选择运行时遇冲突后的协议终态。

[报告](test-report-v1-20261008.json)、[保存证据复核器](validate_saved_negotiation_flow_v1.py)绑定实际调用与来源。runner `--evidence-output` 和 verifier `--validation-output` 均独占创建新的版本化文件；禁止覆盖旧结果。

## 完成边界与后续

`negotiationFlowAuditValid=true` 仅是提供记录的完整消息语义/字节连接成立；`structuralTranscriptTerminal` 是结构内容，不是客户端或双端已经知道的真实终态。17 项捕获/收发/验签/时限/资源/硬界/执行认证/终态知识/资格/冻结/运行许可等字段恒 false。

此 API 暂不支持 pending COMMIT、RECOVERY_REQUIRED、loss 观察或资源 SQLite 连接；已有对应的旧接口继续保留。不得将这一本地结构组合替代完整目标中的资源可行性、一致终态证明和真实跨主机证据。

下一项本地工作可对这个**新组合接口**做独立 Node 对照，以及连接旧 loss/trace/resource 证据时明确检查流成员和身份；不能用旧单阶段 Node 通过代替新组合验证。[D7 操作域待决卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)未获选择，登记桥接分支保持停止。D1–D11、真实 D/Rmax/C/lease 与跨主机资格未关闭；[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)仍有效。
