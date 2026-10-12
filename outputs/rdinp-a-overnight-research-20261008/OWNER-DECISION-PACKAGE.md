# Owner Decision Package — A 最小冻结选择

请只审本页即可决定下一步；详细依据在DECISION-REGISTER、PROOF-OBLIGATIONS、A-GATE-MATRIX。状态全部PENDING_OWNER_APPROVAL。没有改正式协议/生产Schema/API/参考实现；没有运行协议、原测试、仿真或远端。HEAD=null。

已批准且不重问：严格双边、单资源权威；条件规范与指定域资格分开；A优先B后置；多方/实验扩展冻结。下列推荐仍未批准。批准语义也不自动授权实现或测试。

## 六项联合选择

| Decision | Option A / 影响 | Option B / 影响 | Option C / 影响 | 默认推荐 |
|---|---|---|---|---|
| G1 attempt/完成/截止 | RTO只安排下一发送，旧attempt保留到phase cutoff；验证后唯一latch，成功/失败发布分预算。保留原乘积界，但须完整重算C/Δ/V | RTO即时退役；需保证latch严格小于退役窗或重设窗口，R50/C70不能沿用 | 仅receive作为完成；实现简单但不能支撑verify/latch截止claim | **本表A + R2+L2**，不选旧卡字母隐含退役；不冻结数值 |
| G2 expired INTENT | 始终读历史OFFER；必须明确非新授权，容易被误解续租 | 新签名失效业务状态；更清楚但扩展wire/状态合同 | RESERVED稳定重放不续租，EXPIRED返回非权威problem；CONFIRMED/REJECTED历史稳定保留 | **C精化**；410/HTTP错误不判权威拒绝 |
| G3 timing digest | 删除字段，证明plan+policy已覆盖；破兼容但更小 | 定义版本化domain+精确闭合前像及无环依赖，双端复算；需Profile/入口接入 | 只保留非资格标签；小改但不能证明解释一致 | **B**，复算一致≠时间资格；用本目录新draft，不默批旧9字段 |
| G4 deadline后恢复 | 本版只安全终止并保留证据，不承诺在线关闭；离线append恢复；发前durable commitPossible | 原COMMIT用于新有界恢复profile；多预算/留存/nonce义务 | 新query/result协议；范围最大 | **A**；保留首成功回执所证明的效果知识，RECOVERY_REQUIRED不一律等于效果未知 |
| G5a 权威作用域 | SQLite逻辑配额；保护池P与准入Q分开，单事务/单权威 | 真实CPU/带宽控制器；需效果原子/补偿及恢复路径 | 混合逻辑+物理却不界定线性化；不可审计 | **A**；论文明确logical resource budget，不声称真实控制 |
| G5b lease承诺 | 保留strict durable<expiry条件；新增完整tail guard、boot/clock与主动cleanup；A实现机制，B资格T/J/X | 将lease仅作为最终事务内授权时点，durable可晚于expiry；较小但明确收窄原严格claim | 维持原final check却宣称durable及时；反例已存在，不能接受 | **A**；若Owner更重视更小实现，可明确选B并改claim，不能两者混写 |
| G6 承载/信任/来源 | 单HTTP+JSON+ES256/JWS、静态非生产授权清单、内容manifest/HEAD=null，逻辑消息预算；端点持久阶段guard | UDP/CBOR或多承载；新编码/端点/分片等，延期A | 只交审计库、不交运行双端；不满足A定义 | **A**；固定一个承载，不新增在线恢复/PKI |

G6阶段guard子选择：推荐服务端对首次效果强制前置阶段，同时允许旧结果合法重放。替代只要求诚实客户端顺序、服务端宽松；需显式收窄“服务端四阶段强制”claim。当前账本无此guard（CE17），本轮不能替Owner决定。

## 需要一并确认的授权边界

1. 上表组合是否批准进入**新的候选协议版本**？只批准条款，不把本研究稿称冻结release。
2. 批准后是否解除**所选A范围的正式合同/本地实现**冻结？
3. 是否另行允许**所选A范围的小规模本地conformance/故障边界测试**？原测试重跑也须明确包含；不许可远端、B主机、抓包、故障注入网络或正式实验。

可直接回复：批准/替换各G选择，并分别回答2、3。没有回复时维持现状；这些不是自动同意选项。

## 本轮实际成果与A状态

- Node历史记录：7保存测试、66对照、19完整成功输出相等并独立投影、47拒绝见证、106调用的raw bytes/SHA核对；3旧代际源码由已有hash匹配snapshot定位。首次失败review保留。
- SQLite历史记录：仅从8份已保存数据库bytes在私有内存只读复核；5种时间见证、4个strict-tail反例；决定/回执前像和一次效果journal独立重算。未运行原账本或重做crash实验。
- 条件证明/18个反例索引/统一伪代码/未来验收设计/七Gate映射/独立复审已成稿。M/C/F/O分层，没有当作代码完整性证明。
- A1语义BLOCKED；A2完整双端NOT_STARTED（库存在）；A3局部状态安全但tail/cleanup BLOCKED；A4实现BLOCKED；A5有限局部证据；A6草案IN_PROGRESS；A7限范围复核已完成，字节封装以sealed-archive-v1封套及独立verify为准、Owner范围验收待办，最终A release未完成。

## 最短关键路径

批准组合与有限本地权限 → 新同版合同/前像/错误/承载 → 双端+资源guard/cleanup+客户端持久latch/unknown → 同次签名/事件/SQLite证据 → 条件证明对代码复审 → A1–A7人工验收及新release manifest。

一名熟悉代码的实现者严格无scope creep，批准并解冻后A规划约10–20工作日，非保证；失败可能要求收窄条件或修订。B不在该估计内，仍需指定主机/操作者/端点/时间与loss来源/故障域/信任/统计方案的单独授权，当前无法承诺日期。paper-ready可先形成“条件规范+有限实现证据”论文，但学术新颖性/对比/投稿要求尚未审定，不能保证发表。

## Executive summary（8行）

1. 本轮做的是离线研究与历史证据闭合，没有推进正式实现或实验。
2. A不是只差归档：完整双端、latch、资源尾段和清理仍缺。
3. 最大P0是G1–G6兼容语义批准及明确本地解冻。
4. 最高风险是“及时收到≠及时锁存/发布”、commit未知效果、strict lease尾段。
5. 新CE17表明服务端未强制四阶段；CE18区分确认未完成与效果未知。
6. A5/A7历史证据、A3负证据和A6证明草案有真实增量；无Gate自动通过。
7. 下一拍板是本页六项组合与两项实现/本地测试权限，B仍冻结。
8. 无scope creep的A估计10–20工作日（批准后）；B和完整paper-ready无可靠当前日期。
