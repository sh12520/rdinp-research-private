# A1–A7 验收闭合矩阵

依据：2026-10-08--rdinp-a-first--r00--completion-and-archive-plan.md §2；final-goal仍保留完整A/B交付目标。本轮仅离线研究，下面没有任何Gate被新判PASS。P=outputs/6g-rdinp-v0.5-reliability-candidate/，所有路径相对仓库根；归档manifest固定实际字节，不仅引用本文。

状态定义：DONE只用于限定的已复核子工作；IMPLEMENTED_NOT_QUALIFIED不表示实现完整；IN_PROGRESS为候选研究；BLOCKED为审批/实现冻结阻塞；NOT_STARTED为当前A端点缺失。没有把未知历史总代码量换成百分比。

| Gate / 要求 | 规范条款 | 当前实现位置 | 保存证据 | 反例/未完成项 | 下一步 / 依赖 |
|---|---|---|---|---|---|
| A1 单一同版合同 / BLOCKED | P总规范§1–5；STATE-MACHINE输入/终态；ERROR-MATRIX；wire interface | negotiation-message.schema.json；negotiation.openapi.yaml；negotiation_message.py:47/110；timing-contract-b-candidate/timing_contract.py | P signed-http-request-interop-test-report-v3-20261007.json是局部历史证据；本轮DECISION-REGISTER/CONTRACT-DRAFT是研究稿 | CE1/4/6/7/14/15；过期replay绝对MUST、timing前像、事件/错误/承载单位尚未统一；候选前像未接主入口 | Owner G1–G6→准许单版合同修订；本轮可完成草案，不可改正式Schema/API |
| A2 单承载可运行双端 / NOT_STARTED（完整端点）；库已实现 | 总规范四阶段；wire operations；资源合同逐有效到达回复 | signed_http_request_v3.py:32只审计，明确无listener且safeToApply=false；resource_ledger.py:380/454是库；无本版完整initiator/responder链 | P signed-http-request-interop-test-report-v3；tests/test_resource_ledger.py；不是端点运行证据 | CE17阶段宽松、CE16信任caller参数；缺客户端持久状态/发送/latch/服务端授权/业务关联回复 | G6及G1/G4批准→明确解除实现与既定本地验证冻结→实现双端。无需服务器/B，但不能现在启动 |
| A3 资源安全 / IMPLEMENTED_NOT_QUALIFIED，尾段/cleanup BLOCKED | RESOURCE-LEDGER-CONTRACT.md:11/23/27/33；总规范§3 | ledger BEGIN IMMEDIATE:139、attempt:198、reserve:380、commit:454、expire:161、boot:119 | tail local-run-v2-20261008.json；本轮saved-sqlite-review-v1.json：8保存快照/5时间见证/4strict尾段反例，独立165检查；旧test_resource_ledger源 | CE11 check≠durable；CE12lazy无清理界；CE13外部效果不在SQLite；原审计时刻非effect线性化 | G5逻辑配额/strict-tail选择→实现guard/主动清理/boot时间契约；A验证机制，B资格真实T/J/X |
| A4 截止/唯一终态 / IN_PROGRESS（研究），实现BLOCKED | 总规范§4；late reply decision v2；四阶段证明 | negotiation_terminal_trace.py:150起仅输入审计；无实际唯一latch/publish；计划校验非调度器 | v30及Node历史事件时间对照；本轮T1–T3、CE1–3/10 | receive=completed不是verify/latch；RTO退役矛盾；失败发布无dispatch预算；发前commitPossible无路径 | G1/G4→客户端单串行器、不可变截止、write-ahead；同版证据要记录而非回填旧trace |
| A5 同一次消息/事件/资源证据 / IMPLEMENTED_NOT_QUALIFIED（局部） | v30、trace-event-time README输入/限制；known-terminal合同 | outputs/rdinp-v05-trace-event-time-candidate-v1/trace_event_time_v1.py；outputs/rdinp-v05-trace-time-node-candidate-v1/trace_time_node_v1.js；P known_terminal_ledger_binding_v3.py:53只读SQLite snapshot；signed_trace_resource_evidence_v1.py:82 | Node原run66/19/47/106；本轮evidence-review-v2；P signed-trace-resource-evidence-test-report-v2、known-terminal-ledger-co-record-test-report-v3 | 当前时间线未接latch/签名/SQLite；pending/RECOVERY时间组合不支持；CE18确认与知识混轴 | 先A2/A4→采集同negotiation/phase/attempt的真实本地事件及资源事务ID→离线独立对齐；不必B主机资格 |
| A6 条件证明与实现相符 / IN_PROGRESS | full-negotiation-proof-obligations；four-stage-conditional-proof | roundtrip_reliability.py/negotiation_phase_plan.py是算术；ledger状态实现部分 | 本轮PROOF-OBLIGATIONS：乘积/组合/资源归纳/unknown/clock-rate引理；旧有限结果不升级 | CE1/3/11/17；M/C引理未证明正式实现符合；参数来源及条件失效行为未单版绑定 | G选择→合同/代码逐MUST对应→有限边界验证+证明复审。hard bounds资格属于B，不用其拖延A机制 |
| A7 同版可审计验收 / IN_PROGRESS（历史归档进展） | A-first §5六步；v30 immutable | 本轮离线checker与归档工具，不是发布工具 | evidence-review-v1失败保留、v2限范围通过；3旧代际snapshot匹配；补充索引 | HEAD=null；历史review能闭合不代表未来A1–A6同版运行；执行真实性/批准身份不是hash | 先封本轮研究/历史输入closure；A1–A6完成后另建真正A release manifest与Owner验收，不能改v30 |

## 核心闭环逐项

| 核心 | 当前可确认 | 缺口与状态 |
|---|---|---|
| system assumptions | 单权威/双边、loss scope/无dup、时间/lease条件有文本 | G1/G3/G5/G6统一，BLOCKED；真实来源B后置 |
| message/schema | 闭合主消息及局部验签/关联库 | IMPLEMENTED_NOT_QUALIFIED；同版前像/HTTP单位/错误待定 |
| state machine | 客户端状态表、ledger状态路径存在 | A端点状态机未执行；CE17，BLOCKED |
| proposal/reserve/prepared/commit/final | proposal对应不可变INTENT，reserve对应OFFER，客户端OFFER_CONFIRMED，服务器CONFIRMED | 没有独立PREPARED wire消息；不得把OFFER_CONFIRMED称标准2PC prepare。完整四阶段端点NOT_STARTED |
| session/proposal identity | negotiation/intent/request/operation与attempt/nonce区分 | 局部实现；不承诺换negotiation全局去重；wire hash缺 |
| idempotency | 逻辑fingerprint、持久request_attempts及稳定体 | 局部F；EXPIRED例外及raw bytes需G2/G6 |
| commit uniqueness | 串行RESERVED→CONFIRMED、同体重放 | M/C+旧F，不是完整实现证明；端点及新键unknown策略缺 |
| no oversubscription | U<=P的归纳与保存SQLite检查 | 逻辑配额限定；真实CPU/带宽控制不支持 |
| deadline termination | 现有trace严格数字检查 | latch/timer dispatch/publish未落地；CE2/3 |
| reject/abort/expire convergence | 两次reject、expire不复活、unknown分开有候选 | 不承诺网络分区共同拒绝；无独立ABORT消息或在线unknown关闭 |
| retry/loss/timeout | 乘积界及索引loss有限对照 | eligibility/实际response产生/C完整计入未实现 |
| clock/time bounds | 服务器monotonic/boot、safe integer；shared timeline只是label | 104天ns范围、单调nondecreasing、事件源、tail/清理接口；B真实资格缺 |
| event-level trace | request/arrival/response/receive索引已实现 | 新latch/verify/durable/publish与SQLite未贯通 |
| conformance | 多局部审计器/跨运行时结果与本轮保存复核 | auditor通过不等于endpoint通过；统一A acceptance待新版本 |
| fault/recovery | 历史受控SQLite、有限loss/负例、持久重开 | 无完整双端同版故障链；online recovery不承诺，B实际故障域冻结 |

## 本轮真实Gate增量

- A5：Node保存结果独立事件投影/反例见证复核完成；没有补成实际事件来源或资源链。
- A3：对8份已有SQLite bytes独立读核与摘要前像重算，确认4个尾段负证据；没有修复原guard。
- A6：给出一般计数/unknown/失败发布/资源归纳/无绝对时钟同步lease充分条件，并新增CE17/18边界；仍为论文证明草案。
- A7：3旧源码代际定位，保存首次失败，补充导航及内容封装；没有真正A release/Owner验收。
- A1/A2/A4：得到可执行设计和缺失路径定位，没有任何正式实现增量。不能把“研究完成”写为“实现完成”。

## 最短关键路径与工作权限

P0 Owner六项语义组合（含G5两个子选择、G6阶段guard）→明确解除“本版实现+既定小规模本地验收”冻结→P1单版合同→双端/资源/终态→同次证据→证明/验收manifest。

可独立工作：已保存结果复核、草案/反例/映射/研究归档。需要Owner：选择语义和授权边界。需要解冻：正式合同、实现、任何原测试/新协议测试。必须等B：真实host/network/time/loss/存储故障域与统计资格；不是A必须先获得的条件。

P2可选：多方、第二承载、生产PKI/轮换、在线unknown恢复、外部控制器、全局业务intent去重、扩大形式化工具/统计系统。没有自动执行。
