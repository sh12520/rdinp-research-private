# RDINP — 协议设计交接索引

本页是导航/解释，不是规范修订。正式固定对象为C2 captured source；最新数学告警不能被本页摘要覆盖。

## 1. 模型与关键前提

严格双边、一个诚实Responder为SQLite逻辑配额唯一权威；固定principal/key授权；无旁路写入、无回滚、原子持久事务、保留幂等历史。不是多权威原子提交、共识或共同知识；没有物理CPU/带宽控制。
本机boot绑定、单调安全整数时钟；实际速率/调度/网络/存储界需独立来源，软件检查不等于资格。
源：[CONTRACT C1–C6](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONTRACT.md)、[Proof model](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONDITIONAL-PROOF.md)。

## 2. 消息、身份、签名/API

- 单HTTP+JSON+ES256 detached JWS；两条POST `/rdinp/intent`、`/rdinp/commit`。
- 逻辑键绑定revision/authority/initiator/negotiation/intent/config/units；phase/attempt、messageId/nonce及raw/JCS请求hash关联回复。新key不是UNKNOWN安全重试。
- INTENT→DECISION，COMMIT→RECEIPT；PROBLEM非权威。相同attempt须保留raw与逻辑内容；不同attempt使用新identity/nonce。
- 精确整数JCS、域分离、无循环前像；独立plan raw hash、policy digest进入timingContractDigest。签名不认证真实世界身份或环境时间界。

源：同captured目录 [message.schema.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/message.schema.json)、[contracts.schema.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/contracts.schema.json)、[trust.schema.json](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/trust.schema.json)、[OpenAPI](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/openapi.json)、[签名前像](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/SIGNING-AND-PREIMAGES.md)。

## 3. 状态机、资源与效果知识

`INTENT_INITIAL → INTENT_REPLAY → COMMIT_INITIAL → COMMIT_REPLAY`。
首次reservation只由INITIAL产生；replay不续租/分配。服务端持久处理过INTENT_REPLAY才允许首次COMMIT_INITIAL；COMMIT_REPLAY不能首次apply。历史合法请求仍稳定重放，不因阶段守卫破坏幂等。客户端两份匹配REJECT可完成拒绝，两份COMMITTED完成确认政策。

权威状态ABSENT→RESERVED或REJECTED；RESERVED→CONFIRMED或EXPIRED；不可逆receipt固定COMMITTED/NOT_APPLIED。CONFIRMED不随tentative lease过期。EXPIRED INTENT的410不是权威拒绝。
SQLite `BEGIN IMMEDIATE`原子绑定资源、幂等、决定/回执与journal；U=RESERVED+CONFIRMED，准入Q≤保护P。commit不增U，清理只释放tentative。

效果知识独立于确认终态：commitPossible在egress前落盘；timeout/problem不能推出未生效；首个合法COMMITTED已确认效果，即使第二确认失败。终态后晚证据audit-only；无新在线恢复，重启不刷新deadline/key。
源：[authority.py](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/authority.py)、[initiator.py](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/initiator.py)、CONTRACT C2–C4、Proof S1/S2/K1/R1。

## 4. Deadline / retry / winner / strict-tail

- start s不可变；I为初始构造/持久化/start trace/首phase setup到origin的耗时；I≤I_budget才准入，不重新采样起点。
- RTO只发送下一个attempt，不退役旧attempt；接收、验签、private draft/upper、正式winner持久化、发布分开。draft上界严格早于cutoff，持久化完成后主循环才能消费。clock异常sticky fail-closed，保留合法receipt知识。
- 若各阶段有**真正有效的H_i**，前缀 `I_budget+ΣH+Σd < cutoff`；最后winner/terminal持久与queue publication计V，不再重复d_last。发布等于deadline不合格；无界暂停不能保证及时终止。
- strict-tail要求server check `t+wholeTailBudget+margin < leaseUntil`；实际全尾段界成立才推出durable completion<expiry。后监测到违例不能伪造回滚/NOT_APPLIED。
- cleanup需J+X≤G，boot变化原子失效tentative、保留confirmed/receipts；进程退出不证明断电/介质域。

源：CONTRACT C3–C5；Proof T1/T2/T3/R1；[contracts.py](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/contracts.py)、initiator/authority/events。

## 5. 必须保留的未闭合事项：D4

冻结文本有 `K=(q+1)(r+1), N≥K, H=(K−1)R+C`。最新审查反驳其一般H推论：额外attempt在回复生成流中打断丢失串，唯一成功回复可属于K之后并错过原H/cutoff。N=K的受限计数/时间论证未被该反例推翻，但不能自动收窄正式合同。
另有margin=0失败发布等号，以及证明更强余量式与cutoff构造归属不同的问题。
**不得把原H当已证明普遍时界，不得静默改N、H、loss排序或安全语义。**
源：[独立理论审查§1/§4](../../outputs/rdinp-paper-final-audit-20261009/THEOREM-INDEPENDENT-REVIEW.md)、[D4选项](../../outputs/rdinp-paper-final-audit-20261009/OWNER-NEXT-DECISION.md)。

## 6. 证明强度与政策比较

容量/唯一效果是抽象事务归纳；实现和异常路径只有有限测试+条件映射。成功活性不同于安全拒绝、UNKNOWN和eventual stop。C不能循环定义为“已成功的回复耗时”，负载相关界/guardability需完整前提。
Π核心域中B2/B3可承载相同安全/效果知识；B4额外处理witness是政策选择，不是已证明必要安全创新。
源：最新THEOREM-INDEPENDENT-REVIEW及[PAPER-VIABILITY-ASSESSMENT](../../outputs/rdinp-paper-final-audit-20261009/PAPER-VIABILITY-ASSESSMENT.md)。
