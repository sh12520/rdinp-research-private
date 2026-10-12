# RDINP V0.5 单次往返可靠性 Profile（候选）

2026-09-26 适用条件补正：方向连续丢包界必须针对**目标操作/阶段筛选后的发送序列**，不能仅用并发报文混合后的全接口 loss-run；网络复制也会使 `2ΣA` 不再是物理开销上界。见[流作用域勘误](../rdinp-v05-loss-stream-scope-erratum-v1-20260926.md)。现有 Profile/计划 Schema 未表达流筛选与复制政策，算术通过不代表该运行域已资格验证。

2026-09-28 本地[四阶段方向流诊断](PHASE-DIRECTION-LOSS-SCOPE-CANDIDATE.md)进一步把筛选所得的损失界和 attempt 上限绑定到所提供计划的原始字节；只审计调用方给定的有限事件，计划可信来源、捕获完整性、应答关联和未来硬界仍未验证。聚焦测试 **8/8**、V0.5 Python 候选套件 **169/169**；不提升发布资格。

后续 [v2 增量](PHASE-DIRECTION-LOSS-SCOPE-CANDIDATE-V2.md)再要求 `negotiationId` 与事件中的 `phasePlanSha256`，并限制包括同一 attempt 重发在内的实际发送总数；当时聚焦 **10/10**、完整 Python 本地套件 **171/171**。上述 v1/v2 数字和报告保留为历史快照，资格状态未变。

2026-09-28 v3 诊断补充：同一 `negotiationId` 下即使换了操作、阶段或方向，也不能暗中更换计划摘要；相反方向或 COMMIT 操作的计划漂移负例在修正前均未被发现。当前聚焦 **11/11**、完整 Python 本地套件 **172/172**；见[版本化 v3 测试报告](phase-direction-loss-scope-test-report-v3-20260928.json)。这仍只检查调用方提供事件中的摘要字符串，不认证真实消息或捕获。

隔离的[逐操作/阶段作用域侧车](../rdinp-v05-loss-scope-contract-v1-candidate/README.md)已把这一条件与四阶段计划原字节绑定并运行负例；它仍固定 `hardBoundQualified=false`，不是生产 Profile 修订或真实网络证明。

本目录把双向连续丢包的**单次逻辑请求–响应操作**尝试数和首响应守卫表示为可校验接口。它是对 V0.4 范围缺口的版本化候选，不修改 V0.4/Day60 冻结材料，也不证明资源协商全链路的 deadline、时钟、安全或真实无线网络资格。

`roundtrip-reliability-profile.schema.json` 封闭字段和类型；`roundtrip_reliability.py` 检查 JSON Schema 无法表达的整数公式。`examples/b2-bidirectional-candidate.json` 是纯候选数值，不是已获资格的主机 Profile。

`negotiation-phase-plan.schema.json` 与 `negotiation_phase_plan.py` 进一步把初次决定、决定重放、初次提交、回执重放固定为四个有序交换；资源拒绝分支在第二阶段后终止，不发送 COMMIT。校验各阶段重试/守卫、分支截止时间、消息数上界与共享单调时钟模型下的保守 lease 数值。`examples/b2-four-phase-shared-clock-candidate.json` 的接受路径 4×9 次尝试、2,000 ms 总截止时间和 72 条最大请求/响应数据报，及拒绝路径 2×9 次尝试、1,000 ms 截止时间和 36 条最大数据报，都只是算术样例；`resourceLeaseProofStatus=OPEN` 和 `qualificationStatus=SYNTHETIC_ONLY` 明确阻止把它当作完整协议或跨主机证书。

计划中的所有整数输入和校验器派生的截止/预算/释放算术均限制在 `0..9007199254740991`（IEEE-754/JCS 安全整数范围）；Schema 与 Python 参考校验器须一致拒绝越界输入或会越界的中间结果。`V_R/V_C` 终态发布 sidecar 与 timing-contract B 候选也在返回余量前检查其派生总和仍处于该范围。该上限避免 Python 任意精度整数与 JavaScript `Number` 对同一 JSON 计划得出不同校验结果；它只约束本候选数值合同，不是实际计时参数的资格证据。

`NEGOTIATION-STATE-MACHINE.md` 把接受/拒绝分支、重复请求、COMMIT 后未知效果和资源 epoch 约束写成候选规范，避免将本地超时误称为权威拒绝。

`negotiation-terminal-trace.schema.json` 和 `negotiation_terminal_trace.py` 为这套候选状态机提供合成终态账本：绑定计划原始字节，检查两个决定与两个回执的重放一致性、COMMIT 对已确认 OFFER 摘要的绑定、各阶段 attempt/截止时间、资源效果计数以及超界/恢复的非成功语义。终态/阶段时间戳受 `0..9007199254740991` 安全整数范围约束，派生阶段/转换 deadline 若越过该上限也失败关闭；每种资源效果计数在 Schema 中限定为 `0/1`。三个正例和负例测试属于**输入账本的一致性检查**，不独立核验签名、数据库或 PCAP；输出显式保持 `fullProtocolQualified=false`。

`negotiation_trace_transcript.py` 对完整两阶段拒绝、四阶段提交、两次完整 INTENT 决定相冲突，以及未确认 COMMIT 的 `RECOVERY_REQUIRED` 分支提供跨产物绑定。未确认分支支持两种 trace 前缀：两组 replay-confirmed OFFER 对之后的 outstanding `COMMIT_INITIAL`，或再加一组成功的 `COMMIT_INITIAL` 对之后的 outstanding `COMMIT_REPLAY`。两者都核对实际请求字节、完整 phase/request identity 与 COMMIT→OFFER 绑定，并要求 trace 保留资源效果 `UNKNOWN`；它们不推断未确认请求是否送达/执行，也不把第一次回执升级为已完成的重放确认。当前仍未绑定截止后的 `COMMIT_NOT_APPLIED` 恢复响应；也不能从手填时间戳证明真实 deadline、签名、网络交付或远端资源效果；输出保持 `fullProtocolQualified=false`。

### 2026-09-26：跨产物 INTENT/COMMIT 恢复绑定

新增 candidate-only 审计路径：两次均有合法消息对、但决定 body 不同的 INTENT 初始/重放可绑定到 `RECOVERY_REQUIRED` trace；两次逻辑请求 identity/body 必须不变、消息 ID 与 nonce 不重复、trace 摘要逐项对应原始响应。未确认 COMMIT 的绑定覆盖两个前缀：两条一致 OFFER 消息对后有 outstanding `COMMIT_INITIAL`，以及一条已完成的 `COMMIT_INITIAL` 成功回执之后有 outstanding `COMMIT_REPLAY`（response 为 null）。校验 trace 与实际请求字节、attempt、消息计划、稳定请求 identity 和 OFFER 决策摘要对应，并要求资源 disposition 为 `UNKNOWN`；不声称签名或远端效果已验证。负例覆盖 trace 摘要替换、重放 requestId 改写、COMMIT 决策摘要替换、pending replay 身份/摘要替换和 attempt 篡改。聚焦套件 **5/5**、Python 全套 **127/127 无 skip**、Node 安全摘要/紧凑承载套件 **13/13** 通过。这里只证明提供文件间的候选结构一致，不证明消息实际上送达、验签、真实时间或资源副作用；截止后的 `COMMIT_NOT_APPLIED` 响应仍未跨产物绑定。

`negotiation-message.schema.json` 定义四类封闭签名消息和 request/response attempt 关联字段；`negotiation_message.py` 对单个交换检查绑定计划、完整已签名请求逻辑对象的 JCS/SHA-256、稳定决定/回执摘要复算、阶段尝试数、身份和方向，并对完整的两阶段拒绝/四阶段提交合成消息序列检查重放决定、操作标识与 COMMIT 绑定。结构正确但 `decisionDigest`/`receiptDigest` 错误的响应会失败关闭。`NEGOTIATION-WIRE-INTERFACE.md` 写明跨 attempt 的幂等/重放语义和 fail-closed 终止。`negotiation.openapi.yaml` 是已知对端的 HTTP 绑定候选，不是经过网络或密码学资格验证的 API。多数结构测试中的签名值是占位符；摘要校验本身不表示签名有效。

`security/` 增加了确切决定/回执摘要前像、真实临时 ES256/JWS/COSE 签名负例、Node→Python 独立 JWS/COSE 验签与摘要检查，以及实验性紧凑 CBOR 承载和发送前包长门禁。独立 Python 解码器已重建 Node 发出的紧凑合成消息，且响应关联在 JSON/CBOR 转换后保持不变。合成 COSE 承载最大 812 字节，但尚未冻结字段映射或证明任意合法标识均可在真实无线单数据报内传输。旧 COSE Ed25519 编号不符合标准，V0.5 Schema 暂不声明 Ed25519 支持。

### 2026-09-26：四阶段异构 guard/transition 回归

新增 `tests/test_timing_contract_b_candidate.py::test_composition_uses_each_phases_own_guards_and_transitions`，四个阶段分别采用 `(Bq,Br,R,C,D,Δ)`=`(1,2,17,13,110,5)`、`(0,3,19,7,70,4)`、`(2,0,23,11,65,6)`、`(1,1,29,9,105,0)`。候选计算得到 `A=[6,4,3,4]`、`G=[98,64,57,96] ms`，拒绝/提交响应界分别为 167/330 ms；含终态发布成本时 `187<200` 与 `370<400` 通过，恰好等于截止的负例失败关闭。timing-contract B 聚焦测试 **8/8**、完整 Python 候选套件 **128/128 无 skip**、Node 签名/紧凑承载测试 **13/13** 通过。此回归只检查异构候选输入的逐阶段算术和严格截止比较，不建立 `C/Δ/V` 的真实硬界、端点时钟、资源提交或跨主机资格；生产 Schema/枚举未改，发布仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

### 2026-09-26：四阶段计划 Node.js 独立复算

新增 `tests/phase_plan_node_audit.js`，以独立 Node.js 路径复核 V0.5 计划封闭字段、四阶段顺序、双向尝试数、guard、拒绝/提交阶段和终态预算、消息数及 lease release 算术。解析器拒绝重复 JSON key、非整数/指数数字写法及不合法 UTF-8；派生乘加用 `BigInt` 计算，再强制 JCS safe-integer 上限，结果恒标记 `fullProtocolQualified=false`。Python 测试将同一原始计划字节分别交给 Node 与 Python，覆盖 B=2 同构计划、每阶段参数不同的异构计划、严格截止边界、错误 attempt、safe-integer 中间溢出和 JSON 解析负例。新跨运行时聚焦测试 **4/4**；完整 Python discovery **132/132 无 skip**；Node 签名/紧凑承载套件 **13/13**。这仅增强本地候选算术实现的一致性证据，不独立实现/批准 JSON Schema、建立 `C_i/Δ_i/V_i` 硬界、测试真实端点或提升发布资格；生产 Schema/枚举未改。

`resource_ledger.py` 与 [RESOURCE-LEDGER-CONTRACT.md](RESOURCE-LEDGER-CONTRACT.md) 增加多智能体本地持久资源参考模型：计划原始字节决定服务器本机租约；并发资源准入、管理 epoch、幂等重放、一次提交、进程直接退出后恢复和过期释放都有负例测试，决定/回执摘要与 Node 实现交叉核验。**它目前只在调用时清理过期预约**，没有合格的定时清理器；若释放超过计划预算，审计会明确失败。也没有独立网络签名入口或权威“未提交”错误回执，不得把它当作完整协议。

本候选要求两个方向各自的连续丢包上界在**实际发送的请求或响应流**上成立。每个到达的请求在 `cleanExchangeBudgetMs` 内产生一条可关联的响应，且客户端在不可变绝对时刻重试：

```text
maxAttempts = (requestLossBurstBound + 1) × (responseLossBurstBound + 1)
firstResponseGuardMs = (maxAttempts - 1) × retryIntervalMs + cleanExchangeBudgetMs
operationDeadlineMs > firstResponseGuardMs
```

此算术是单次往返的必要且充分重试预算，不是四类协商消息或资源 lease 的直接替代公式。最终协议必须另行给出后续决定重放、COMMIT、回执重放、资源释放、双端终态及安全处理的组合证明与接口。

### 2026-09-26：持久 COMMIT 回执本地自洽审计

候选 SQLite 行现保存 `receipt_context`（COMMIT_RECEIPT 稳定响应上下文，不含 body）。`inspect_invariants()` 对每条已保存的 COMMIT 回执重建对应稳定 COMMIT_REQUEST 与指纹，再经回放校验重算回执摘要；输出 `durableReceiptCount` 和 `durableReceiptDigestsAudited`。缺列的旧候选库显式拒绝打开，不做隐式迁移。新用例覆盖成功审计、receipt context 单点损坏和旧列布局拒绝；资源账本聚焦 **25/25**、完整 V0.5 Python discovery **134/134**（Anaconda Python 3.13.9，无 skip）、Node 签名/紧凑承载 **13/13**。该标志只表示同一未认证 SQLite 文件中的回执、上下文、OFFER 和请求指纹自洽；能同时改写该文件者仍可伪造相互一致的数据。它不独立证明资源副作用、数据库真实性、外部控制器状态、清理调度或网络资格；`resourceEffectsIndependentlyVerified=false`、`fullProtocolQualified=false` 仍保持。

### 2026-09-26：入站 attempt 身份与阶段上限

资源账本候选在 SQLite 同一事务中记录每个请求 attempt 的完整已签名 JCS 逻辑对象摘要、消息 ID 与 nonce；同一 attempt 的内容变化或跨 attempt 复用 ID/nonce 会失败关闭且不产生第二次资源效果。尝试数也按已绑定四阶段计划逐阶段限制，不能只依赖 Schema 的全局 289 上限。旧候选库缺此历史表时拒绝隐式迁移。新增持久重开/冲突、旧库和超限用例后，账本聚焦 **28/28**、完整 V0.5 Python discovery **137/137**（Anaconda Python 3.13.9，无 skip）。这不核对原始线缆字节、不独立验签、不定义冲突的线上回复，也不提升真实网络资格；生产 Schema/枚举未改。

### 2026-09-26：错误方向消息的结构化拒绝

候选 HTTP 入站门禁及成对消息审计原可对单条消息完成 Schema 校验，但若结构合法的响应被放入请求位置，后续读取请求专属字段会抛出缺字段异常。现于使用方向专属字段前明确检查请求/响应消息族，返回 `valid=false` 与错误原因；新增两项负例覆盖入站响应、成对审计两种方向互换及组合 HTTP 审计。聚焦消息对测试 **11/11**、完整 V0.5 Python discovery **139/139**（Anaconda Python 3.13.9，无 skip）。此处仅修补候选本地入口的失败关闭语义；未接入真实端点、生产密钥或资源事务，未修改生产 Schema/枚举，不提升协议资格。系统默认 Python 3.14 环境因未安装 `jsonschema` 无法运行该套件；通过结果来自上述已有依赖的 Anaconda 环境。

### 2026-09-26：发起端 attempt 原字节序列候选审计

`audit_request_attempt_wire_history_bytes` 对调用方提供的同一阶段完整请求字节序列检查：同一 attempt 重发必须原字节一致；首次出现的 attempt 连续递增且不超绑定计划预算；新 attempt 不复用消息 ID、nonce、签名值，也不改变稳定业务字段。它输出每个 attempt 的原字节 SHA-256，便于以后与独立端点证据对接。新增正/负用例覆盖同 attempt 换 JSON 排版、身份复用、序号缺口、错误消息族、超限和业务字段变动；消息对聚焦 **15/15**、完整 V0.5 Python discovery **143/143**（Anaconda Python 3.13.9，无 skip）。函数不读取 PCAP，不能验证调用方序列的来源、完整性、真实发送/到达或签名，输出资格标志保持 false；未改生产 Schema/枚举，也不提升真实网络资格。

### 2026-09-26：终态消息对与逐 attempt 原字节联合审计

`audit_complete_transcript_attempt_histories_bytes` 在既有四阶段/拒绝分支消息对审计之后，对每一阶段运行上述字节序列检查，并要求选中的终态请求原字节确实存在于对应序列。单独有效的终态消息对若缺少对应请求、仅给出其重新排版版本，或历史阶段数量不一致，均被拒绝；成功分支与拒绝分支的正例均覆盖。新增三项测试后，终态消息对聚焦 **8/8**、完整 V0.5 Python discovery **146/146**（Anaconda Python 3.13.9，无 skip）。这个历史快照只联结调用方提供的两类合成字节视图，不认证真实端点捕获来源、完整性、签名、时延或资源效果；当时终态 trace 尚未直接纳入该序列，下一节补充此联结。生产 Schema/枚举未改，`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 不变。

### 2026-09-26：恢复 trace 与请求发送字节的联合账本

新增 `audit_trace_transcript_attempt_histories_bytes`：在原有终态/恢复 trace↔消息审计通过后，逐阶段核对选中请求的原字节、trace 的 `requestAttemptsSent` 与提供的发起端原字节条目数，并拒绝非选中请求跨阶段复用消息 ID/nonce。正例覆盖成功、拒绝、冲突 INTENT 恢复及初次/重放 COMMIT 无回执恢复；负例覆盖缺失的待决 COMMIT、trace 发包数与历史不符及非选中 attempt 身份复用。修正一处消息开销漏洞：相同 attempt 即使逐字节相同，额外实际发送也占用请求数据报预算，不能只按不同 attempt 数计费；10 条重复请求会超出示例阶段的 9 条上限。新增六项测试后，消息对/trace 聚焦 **26/26**、完整 V0.5 Python discovery **152/152**（Anaconda Python 3.13.9，无 skip）。这里的 `requestAttemptsSent` 按调用方提供的原始发送条目计数；是否确为完整端点 egress、捕获去重、实际签名/收发、时延和资源效果仍未认证，所有资格标志继续为 false。生产 Schema/枚举未改，`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED` 不变。

### 2026-09-26：重试活性所需的逐请求响应

双向连续丢包界不能替代响应生成义务：允许已到达请求被实现层静默去重时，`Bq=Br=2`、9 次请求仍存在合法失败轨迹。可选有限状态负例模式验证这一点（根目录测试 **8/8**）。资源账本新回归对四阶段各 9 个有效 attempt 逐次返回稳定决定/回执，且只预约、提交一次；账本聚焦 **29/29**、完整 V0.5 Python discovery **153/153**（Anaconda Python 3.13.9，无 skip）。它只覆盖本地 API，不证明真实网关逐次发包、签名、响应相关性、捕获完整性或 `C_i` 硬界；这些仍是正式端点门禁。没有修改生产 Schema/枚举或发布资格。

进一步的 `audit_arrival_response_mapping_bytes` 对调用方提供的单阶段到达事件逐条要求恰好一条与请求绑定的响应，包含原字节完全相同的重复到达；缺失、额外、错阶段和超预算输入都有负例。消息对聚焦 **19/19**、完整 V0.5 Python discovery **156/156**。输入不是可信捕获，函数将捕获来源、真实响应 egress、签名、时限及完整资格标志保持为 false，不能作为真实端点未静默去重的证据。

### 2026-09-28：资源租约纳秒表示门禁

阶段计划中的 `resourceLeaseMs` 即使是安全整数，换算成服务器 `nowNs + leaseMs×10^6` 仍可溢出本地审计的整数范围。新负例先复现原账本的未归类 `OverflowError`；现于创建预约前检查纳秒截止，对越界单调时钟或墙上时间转换失败也明确拒绝并回滚。账本聚焦 **34/34**、完整 V0.5 本地候选 **165/165** 通过；详见[合同与范围](RESOURCE-LEASE-NS-RANGE-CANDIDATE.md)及[版本化测试报告](resource-lease-ns-range-test-report-v1-20260928.json)。这不证明真实时钟、长期租约、目标存储或资源释放调度资格，生产接口未改。

运行本地检查：

```powershell
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -q
python -m unittest -v tests.test_roundtrip_reliability
python roundtrip_reliability.py examples/b2-bidirectional-candidate.json
python -m unittest -v tests.test_negotiation_phase_plan
python negotiation_phase_plan.py examples/b2-four-phase-shared-clock-candidate.json
python -m unittest -v tests.test_negotiation_terminal_trace
python -m unittest -v tests.test_negotiation_trace_transcript
python negotiation_terminal_trace.py examples/b2-four-phase-shared-clock-candidate.json examples/committed-synthetic-trace.json
python -m unittest -v tests.test_negotiation_message_schema tests.test_negotiation_message_pair tests.test_negotiation_message_transcript tests.test_negotiation_openapi
python -m unittest -v tests.test_cross_runtime_signed_transcript
python -m unittest -v tests.test_resource_ledger
node --test security/test_digest_and_signature.js security/test_compact_cbor_binding.js
```

`requirements-test.txt` 固定本次本地测试用的 Python 依赖版本（`jsonschema`、`cryptography`、`PyYAML`）；它仅是候选测试环境，不是协议或生产依赖。较早的完整 discovery 在 Python 3.12.14、上述三项版本以及 Node.js v24.15.0 环境下 **118/118 通过**，包含跨 Node/Python 签名/承载检查与 terminal-publication sidecar 8/8；其后加入的安全整数边界校验和测试见下方新增记录。若不安装依赖，签名、Schema 或 OpenAPI 测试将导入失败或 skip，不能把部分运行当成整套验证。

### 终态发布成本 `V_R/V_C` 旁路候选

现有 `negotiation-phase-plan.schema.json` 的正算术只覆盖所分配的阶段截止与转换预算；最后响应裁决之后的持久终态发布成本不能被默认为零或偷偷算进最后一个 `C_i`。新增 `terminal-publication-budget.schema.json` 与 `terminal_publication_budget.py` 作为**隔离 sidecar**：要求填拒绝/提交两分支各自的非负候选上界，绑定阶段计划原始字节，并检查 `rejectTerminalDeadline > D_0+Δ_0+D_1+V_R` 与 `terminalDeadline > Σ(D_i+Δ_i)+V_C` 的严格余量。这个算术检查只判断声明值与已声明 plan 是否自洽；Schema 固定 `publicationBoundsStatus=OPEN`、`qualificationStatus=SYNTHETIC_ONLY`，输出恒为 `fullProtocolQualified=false`。样例测试用的 10 ms 仅是合成算术值，不能成为 `V_R/V_C` 参数依据；真实终态落盘/回调的硬界和它是否已包含于 `C_i` 仍须有可审阅来源和负责人决定。运行 `python terminal_publication_budget.py examples/b2-four-phase-shared-clock-candidate.json examples/b2-terminal-publication-budget-synthetic.json` 可检查样例；退出码 0 只表示算术相容，输出仍是 `OPEN / SYNTHETIC_ONLY / fullProtocolQualified=false`。运行 `python -m unittest -v tests.test_terminal_publication_budget` 执行 sidecar 正负与 CLI 测试。

### 2026-09-26：Profile 与终态 trace 的安全整数闭合

全目录 Schema 扫描发现，单次往返 Profile 的四个毫秒值以及终态账本的根/阶段时间戳缺少整数上界；资源 effect 计数虽被语义校验器限制为 0/1，却未在 Schema 表达。候选 Schema 已将这些时间值统一限制在 `0..9007199254740991`，effect 计数限制为 `0..1`；对应 Python 校验器现拒绝超安全整数，并在阶段 deadline、前序转换 deadline 或 `(maxAttempts-1)*retryIntervalMs+cleanExchangeBudgetMs` 派生越界时失败关闭。新增的 Schema 全目录结构测试会阻止未来再引入无上界整数节点。使用 Anaconda Python 3.13.9 与现有本地依赖执行完整 discovery：**125/125 通过，无 skip**；Node.js v24.15.0 的签名/紧凑承载套件：**13/13 通过**。这是候选软件边界修订，不是线上 Schema/枚举批准、真实时钟/网络资格或生产发布。

### 2026-09-26：跨运行时安全整数截止（Profile/trace 闭合前复验 122/122）

计划及预算 JSON 的跨运行时整数上限现固定为 `9007199254740991`，即 JCS/IEEE-754 safe integer 上限；输入和派生求和/乘法一旦越界即拒绝，覆盖各阶段 guard、总/拒绝截止、租约释放截止、终态发布 `V_R/V_C` 预算以及 `timing-contract-B` 摘要合同。这样可避免 Python 对超安全整数做精确算术、而 JavaScript `Number` 舍入造成的计划/摘要分歧；Node 样例确认 `JSON.parse('9007199254740993')` 会得到 `9007199254740992`。本机以 Anaconda Python 3.13.9（`jsonschema` 4.25.0、`cryptography` 46.0.3、`PyYAML` 6.0.3）和 Node.js v24.15.0 复跑完整 discovery，**122/122 通过，无 skip**。这是第二套运行时/依赖组合下的候选软件回归；不是现实计时参数的硬界、生产算法批准或真实网络资格。固定 requirements 环境的 118/118 是早期快照，保留作追溯。

### 2026-09-28：未确认 COMMIT 的重复发送计数

修正 trace↔消息审计将 `requestAttemptsSent`（实际发送条目数）误等同于 `messageAttempt`（逻辑序号）的问题。同一 attempt 原字节重复发送的 `COMMIT_INITIAL` 与 `COMMIT_REPLAY` 现可绑定；联合原字节历史仍严格核对发送总数和最后一条未确认 COMMIT。修订前负例、边界和本地回归见[候选合同](PENDING-COMMIT-EGRESS-COUNT-CANDIDATE-v1.md)及[版本化报告](pending-commit-egress-count-test-report-v1-20260928.json)。V0.5 Python 全套 **174/174**、Node **13/13**；D7 v3 七字段身份链独立复验 **21/21**。这些仅是本地合成检查，不证明捕获完整性、真实时限或资源效果。
