# RDINP V3-B0.1 跨主机时钟资格验证：预注册草案

状态：候选预注册，未冻结；本地 reference models、validators 与 synthetic fixtures 已部分实现，但生产端点尚未实现，亦未授权正式运行。所有数值均须随新包的离线模型与真实序列化门禁复核后再计算 planSha256。

## 1. 研究问题与资格边界

在两台物理主机间，V3-B0 时钟候选证据与候选证书能否通过有界 UDP 消息、幂等重试、双向证据校验及明确的本机截止时间完成一次资格矩阵？失败时，客户端、服务器和 relay 是否都能在本机截止时间内给出确定拒绝/终止态，而不把候选证书误称为正式资格证书？

本实验检验注册的跨主机应用/relay 轨迹和实现证据。它不证明 UTC 精度、任意无线拓扑、移动性、拜占庭容错、任意 B 值或 Linux 内核层丢包。模型证明覆盖注册的每个逻辑往返；有限跨主机矩阵只验证下面三条注册轨迹。

## 2. 候选假设（尚未冻结）

- B=2：对每个 stop-and-wait 逻辑操作，请求/数据方向最多连续丢 2 个数据报，确认/响应方向最多连续丢 2 个对应数据报；未丢失且处理有效的一次完整消息往返须在该操作配置的 RTO 内完成。此有界丢包假设不涵盖无界排队/调度、节点崩溃或任意晚到。
- 每个逻辑往返最多 A=(B+1)^2=9 次发送尝试，普通候选 RTO=250 ms。推导沿用 V3-B 既有最坏合法轨迹：RRD RRD RR 后第 9 次响应成功；8 次不足。V3-B0.1 仍需把这条证明应用到每种新消息身份，并以离线模型覆盖重复、丢 ACK 和重放。`messageAttempt` 从 1 连续编号，ACK/RESULT 必须回显 `responseToAttempt`；operation deadline 候选固定为首个 `sendto` 成功返回时记录的 `operationStartMonoNs + A×RTO`，不因重发/重复消息滑动。
- **注入与重试分账（V2 修正，候选规则）**：冻结的 planned fault schedule 在已 hash-pinned 的 run/attempt/plan 内，逐事件标识 `(trialId, logicalOperationId, messageType, direction, attemptReference)`。`attemptReference` 必须依该具体 `messageType` 在 hash-pinned 闭合消息 Schema 中声明的 attempt 字段取值；不得仅凭 request/response 或发送方向推断字段。当前候选映射见 `outputs/rdinp-v3b0-message-attempt-reference-map-v1-20260924.json`，其 Schema 摘要与消息类型覆盖由 `outputs/test_rdinp_v3b0_message_attempt_reference_map.py` 校验。典型请求用 `messageAttempt`、ACK/RESULT 用 `responseToAttempt`；但 `B0_TRANSFER_CHUNK` 是 server-to-client 数据发送且其 Schema 使用 `messageAttempt`，所以方向规则有例外。规范化值是该 Schema 字段的原始整数值；计划和运行证据均保留原字段名与原始值，便于复核。映射仍为候选、未冻结，也未用真实 wire ledger/PCAP 验证。计划注入计数必须与实际 relay 注入/丢弃事件的完整五元组多重集精确相等；不能只按方向×attempt 投影核验。实际发送 attempt 及重试数一律从客户端原始发送账本推导，必须按每个 logical operation 从1连续编号且不超过 A；不得以计划场景的“预期总发送数”作门禁，也不得把计划注入次数当成客户端 retry 数。每个已预注册 logical operation（含失败关闭、超时、证据不完整）均保留在分母；额外观察到的丢包单独记录，再按完整逐方向实际发送/丢失轨迹重算 B 连续丢包界。额外损失若仍满足注册的 B 假设，可以保留为合格轨迹；若越过 B 或证据无法关联，则资格结论失败，但该 operation 不得从分母删除。synthetic reference 与正反例见 `outputs/rdinp_v3b0_attempt_accounting.py` 和对应测试；该模型不替代真实客户端/relay账本与 PCAP 一致性验证。
- 本地有限 trace enumerator 穷举了 B=2 下 A=1..9 的 directional loss words：A=8 有1/3,930个失败组合（`LLDLLDLL` 请求、`LL` 响应），A=9 有0/10,812失败组合，且每条 A=9 请求轨迹至少有3个 request 到达服务器。这是单个 stop-and-wait 操作的组合模型证据，不是端到端状态机或网络结果；精确模型边界见接口草案 §5.1 和冻结阻塞审计 §4。
- 后续离线组合检查把 timing bound 加入该loss矩阵，A=9 对应10,812种loss pair与250,778种ACK身份映射出现。在合成示例`RTO=80 ms, D=100 μs, Rmax=70 ms`下全部映射均早于attempt和固定operation deadline，最坏余量9.2 ms；在`D=125 μs, Rmax=79 ms`时80种映射恰到deadline并必须拒绝。该示例现在由`outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json`显式标记`SYNTHETIC_ONLY`，并由观测证据中的profile hash绑定；v9语义检查对10个结构负例和20个配对负例验证拒绝越界D/Rmax。此处D/Rmax均不是Windows/服务器实测界；未登记可辩护运行时界前，预注册仍不得宣称跨主机确定性保证。细节见`outputs/rdinp-v3b0-clock-qualification-v3-timed-loss-composition-note-20260923.md`与`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v9-20260923.json`。
- 所有会形成重传队列的 finalize 数据消息采用 stop-and-wait；同一时刻仅一个 sample 或 certificate chunk 未确认。这样每个 logical operation 都可独立应用每方向 B 界，不让并发流水中的其他已交付包掩盖同一块反复丢失的饥饿轨迹。
- COMMIT 只建立无有效期的候选材料；材料完整下载、校验并进入 CANDIDATE_PREPARED 后，才执行单独的 CANDIDATE_ACTIVATE 并开始证书有效期。
- 普通 start/probe/evidence/candidate-transfer/finalize 操作候选使用本机 monotonic clock 起算的 250 ms 超时；为满足 10 s/8 s freshness 的候选激活与生命周期操作，另有待冻结的 80 ms RTO 备选。RTO 到期表示可调度重传，但是否同时使该 attempt 的迟到响应失去语义效力尚未冻结（D11）。现有 probe 参考模型允许已发送 attempt 的匹配响应在总 operation deadline 前被接受，即使该 attempt 的 RTO 已到；不过模型以 `receiveMonoNs` 检查总截止时间，没有单独模拟完整语义校验耗时。已进入终态后的迟到响应只记证据，不产生第二个语义成功。RTO 分组未冻结，以下 250 ms baseline deadline 表仍只是操作预算，并且已知不满足证书 freshness 合同。
- 时序资格证据块另将成功响应的 `semanticDecisionMonoNs` 与 `min(matchedSendtoReturnMonoNs + RTO, operationDeadlineMonoNs)` 比较，并要求 `R_i <= Rmax`；等于或晚于该资格阈值计为该 block 的时序主张违反，不能从分母删除。此阈值目前是 qualification-claim 判定，不自动等同于协议是否接受该响应。协议终态应以接收时刻还是语义判定完成时刻为准、RTO 到期是否退役 attempt、两类失败如何分别记录，均列入 D11，须在冻结前选择并使模型、实现、schema、测试一致。所有 timer 与 absolute deadline 只看本机 monotonic clock；超出固定截止预算时 fail closed，不把额外延迟或重试事后算作新的预算。
- D11 还必须登记并发响应的线性化点：`receiveMonoNs`（socket 接收）、`semanticDecisionMonoNs`（身份/摘要/语义校验完成）和候选 `terminalLatchMonoNs`（该逻辑操作的唯一终态被原子锁存）是不同事件，不能把日志处理顺序当成原子性保证。并发的两个有效响应最多只能有一个成为 terminal winner；相同本机时间戳需由同一 operation-local 串行器/锁下分配的唯一事件序号裁决。全局 deadline 与 `Rmax` 究竟止于 semantic decision 还是 terminal latch 仍未冻结；冻结前须记录两者并在参考模型、ledger schema、端点 CAS/锁、终态 oracle 中保持一致。带外事件账本的候选映射是 `DATAGRAM_RECEIVE_PROCESSED.semanticDecisionMonoNs` 与 `OPERATION_TERMINAL.eventMonoNs`（后者只有在实现证明于原子 latch 临界区采样时才可解释为 `terminalLatchMonoNs`）；两者分别派生，不能用 logger 追加时间冒充。服务端候选因果门禁是 PROBE 样本状态先持久化/事务提交、后发送成功响应；FINISH 必须从同一线性一致权威状态读取完整样本集，或携带已确认样本的提交版本/水位并在固定 deadline 内等待读水位追平，超时则 fail closed。FINISH 完整性快照与终态 latch 还须和并发 PROBE 更新串行化/事务化；该线性化点仍未冻结。两 PROBE 合成偏序分析见 `outputs/analyze_rdinp_v3b0_finish_visibility_interleavings_v2.py` 与 `outputs/rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json`；它显示最终一致副本会在 FINISH 时漏读已确认记录。该候选不表示现有 wire schema 已含提交水位，也不是线程、数据库、端点或网络资格证据。
- 为推动实现讨论但不替负责人批准，当前单一实现基线建议暂取 D11-B（RTO 到期退役 attempt）+ L2（在本机 atomic terminal latch 处唯一胜出）+ S1（单一权威线性一致服务端状态，PROBE提交先于成功响应）。对应机器可读 profile 为 `outputs/rdinp-v3b0-qualification-candidate-profile-v1-20260924.json`，Schema 为同前缀`.schema.json`；profile 强制 `approved=false`、D/Rmax=`null/UNPROVEN`、`qualificationEligible=false` 和 `formalHostRunAllowed=false`。此为 review candidate 而非冻结规则；若负责人选 A/L1/S2 或混合方案，须版本化更新 interface、Schema、reference model、claim registry 和摘要绑定，不能只改该 profile 标签。
- 所有消息类型（start、probe、sample finalize、begin/commit、candidate fetch/chunks/receipt/activate、consume 和 finish）都进入 loss relay 的显式分类和账本。未列入 fault schedule 的消息不注入故障，但仍计数、抓包并逐层关联。

### Relay 故障事件原始账本与独立对账（候选要求）

- `plannedDrops` 只表示预注册 schedule；观察账本必须独立记录 relay 实际丢弃的每个数据报，不能从计划行或 attempt outcome 反向合成“已观察”的注入事件。每行包含完整 fault identity `(trialId, logicalOperationId, messageType, direction, attemptReference)`，并保留 `attemptField`、原始字段值和 `faultClass=PLANNED|UNPLANNED`。`attemptReference` 由 messageType 对应的 hash-pinned Schema 字段逐包解析。
- 验证器须分别将计划多重集与实际 `PLANNED` relay 行精确比较，并将实际事件与独立的逐 attempt request/data 与 response/ACK outcome 对照；缺事件、重复、错误 trial/operation/type/物理方向/字段/attempt/classification 均 fail closed。额外 `UNPLANNED` 丢包单独统计，并参与方向连续丢包界复算。所有原始观测缺口仍保留在预注册分母。候选 reference model 当前只提供 synthetic 语义检查，不代表真实 relay 日志/PCAP 的逐包关联已实现。

### 候选 RTO / deadline 配置表（草案，不冻结）

#### A=9 时序公式中的响应端点（v2 候选补充）

公式里的`Rmax`必须是从匹配attempt成功`sendto`返回到所选**协议完成端点**的完整单调时钟上界，不能默认把语义校验时间当作终态锁存时间。端点typed候选profile为`outputs/rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json`；当前`protocolCompletionEndpoint=UNRESOLVED_D11`，故语义时序门可计算、协议完成时序门必须阻塞。D11-L1可令完成端点为`semanticDecisionMonoNs`；D11-L2则令`R_completion=R_semantic+Q_latch`，其中`Q_latch`须为已注册且可辩护的语义决策至原子锁存上界，再检验`(A−1)×D+R_completion<RTO`。没有`Q_latch`时不得用零补齐，也不得把语义claim通过说成L2终态及时完成。

计时语义按接口草案 §5.1：每个逻辑操作首个成功 `sendto` 后固定本机 monotonic deadline，最多 9 次发送；响应对 attempt 有显式 `responseToAttempt`。表中单操作预算是不可滑动的固定 deadline cap `9×RTO`，不是无条件的成功时延保证；B=2/A=9 的完整成功保证还须注册每类消息的调度迟延 `D` 与成功往返上界 `Rmax` 并满足`8×(RTO+D)+Rmax < 9×RTO`，否则只保留抽象loss-word结论并在实现中按该固定deadline fail closed。

| profile | 操作范围 | RTO | max attempts | 固定截止上限 | 状态 |
|---|---|---:|---:|---:|---|
| ordinary | START、PROBE、FINALIZE_BEGIN/SAMPLE/COMMIT、CANDIDATE_GET、每个 CHUNK/ACK、CANDIDATE_RECEIVED、TRIAL_FINISH、MATRIX_FINISH | 250 ms | 9 | 2,250 ms | 候选，待状态模型与环境测量 |
| freshness-critical | CANDIDATE_ACTIVATE、生命周期 observation | 80 ms | 9 | activation client-age bound 745 ms；lifecycle operation bound 720 ms | 候选；加入25-ms观察operation-start窗后MID算术余量54.8255 ms；仍未实测，不得视为已证明 |

加入客户端最大观察发送抖动 `J=25 ms` 后，MID新鲜度约束为 `targetAgeNs + Jns + 9×RTOms×1e6 + driftPad(targetAgeNs + Jns + 9×RTOms×1e6) + guardNs <= validityNs - minimumRemainingNs`，其中`driftPad(x)=ceil(x×rho/1e9)`，`rho=100,000 ppb`是双端monotonic时钟pairwise相对速率差上限。候选80-ms RTO的MID准入余量为54.8255 ms；86 ms是仅按该算术约束满足的最大整数候选（余量0.8201 ms），87 ms首个失败（低于8秒线8.1808 ms）。86 ms余量太小，不能视为运行建议。RTO仍须结合目标环境测量、调度/排队预算和重传率目标选取并预注册。

除非计划明确注明，ACK 不独立自主重传：客户端请求/样本的 ACK 在同一操作请求重放时幂等返回；候选 CHUNK 由服务器按 transferId+chunkIndex 自主 stop-and-wait 重发。所有重试都须满足逻辑 deadline 与 phase deadline，且不会延长 TTL。

## 3. 负载与传输预算

### 样本证据上行

- 固定 25 个 sample 记录，每条记录独立发送为 B0_FINALIZE_SAMPLE；同一 sequence 的重传保持 sample 内容与 sampleSha256 不变，只有 `messageAttempt` 增加。
- 单个 sample record 的候选闭合 Schema 位于 `outputs/rdinp-v3b0-clock-qualification-v3-clock-sample.schema.json`；V2 失败归档中的75个实际样本记录最大规范化长度为554字节。新 compact `B0_FINALIZE_SAMPLE` envelope 草案位于 `outputs/rdinp-v3b0-clock-qualification-v3-finalize-sample-message.schema.json`；按字段最大值构造得到842-byte候选负载。24种当前已列 START/challenge/PROBE/lifecycle/SAMPLE/CHUNK/finish/finalize-candidate消息的逐类候选线长账本见 `outputs/rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json`，最大值972 bytes；该账本不是 JSON Schema 引擎验证、Python/PowerShell 双实现核对或运行时测量。冻结前须补齐 runner evidence schema、双实现序列化复核，并在运行时逐包断言 <=1000 字节。
截至2026-09-24，上一条中“该账本不是 JSON Schema 引擎验证或 Python/PowerShell 双实现核对”的状态已由本地固定向量检查更新：35个最大字段实例覆盖24种UDP消息类型，9份 Draft 2020-12 Schema 对35个正例通过，并拒绝35个未知属性变异与35个缺失 `type` 变异；CPython 3.13.9 与 Windows PowerShell 5.1 对全部35个实例复现相同 CJSON 字节长度和 SHA-256，逐类最大值与账本相符，最大 `B0_TRANSFER_CHUNK` 为972字节。向量、Schema校验、跨运行时校验与本地Python运行时快照分别见 `outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v3-20260924.json`、`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-schema-validation-result-v4-20260924.json`、`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-cross-runtime-check-result-v4-20260924.json` 和 `outputs/rdinp-v3b0-clock-qualification-v3-server-runtime-vector-check-local-v1-20260924.json`，共同绑定向量SHA-256 `463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d`。这仍不证明全部合法值、Linux服务器Python 3.12.4、生产端点实际 `sendto` 长度或网络抓包；1000字节是应用UDP payload限制，不是IP包/路径MTU。冻结前仍须在Linux服务器运行时复核，并在未来生产序列化器 `sendto` 前逐包强制断言 <=1000 字节，且用可保留非首片的抓包完成实现验证。

- 总证据规范化序列最大 32768 字节；服务器最多保存 25 条、单 trial 一个证据集，并在 COMMIT 校验有序多重集、单条摘要和 aggregate objectSha256。

### 候选证书下行

- B0_FINALIZE_RESULT 仅返回描述符，不携带证书正文；客户端用 B0_CANDIDATE_GET 拉取。
- candidate blueprint 正文最多 8192 字节，以 base64 JSON 块传输；紧凑 B0_TRANSFER_CHUNK 信封固定字段和最长值下，512 原始字节对应 684 字符 base64，完整数据报为 972 字节，为 1000 字节门限保留 28 字节。因此候选 `chunkRawBytes=512`、`maxChunkCount=16`，8192 字节对象可由16个等长块表示。构造信封由 6G-RDINP、v3b0q-qualification-v3、最长39字符 transferId、64字符摘要、chunkIndex<=15、chunkCount<=16、messageAttempt<=9 和 dataBase64 构成。版本/字段有任何变化均须重新计算。
- finalize/candidate 子协议的10种控制消息、SAMPLE/CHUNK请求与ACK、START/challenge/PROBE 四种消息、lifecycle request/ACK，以及 trial/matrix finish 四种消息，共有24种闭合 Schema 草案；另有 out-of-band host-run evidence Schema 草案。超限的完整身份 `B0_CANDIDATE_ACTIVATE_ACK` 与 `B0_CERT_START_ACK` 已分别改为候选描述符/挑战请求描述符关联的紧凑 ACK；`B0_PROBE_RESPONSE` 以精确请求摘要关联本地保留的客户端时间锚点；lifecycle ACK 以随机观察请求 ID 关联 pending descriptor，并回传服务器本机评估锚点与有界判定字段。当前候选令 PROBE `messageAttempt` 兼作单一测量尝试计数，成功 sample.attempt 镜像它；还需状态模型验证其 A=9/RTO 及幂等语义。lifecycle `decisionCode` 优先级和端侧完整 oracle 重算、finish 数组与计数语义也未在实现中验证；host-run事件顺序和 HOST_SUCCESS 条件尚待语义验证。全局 wire/host-evidence 门禁仍开放。
- candidate blueprint chunks 逐块 stop-and-wait；接收端以 transferId+chunkIndex 幂等存储。重组后核验 raw-byte SHA-256、candidateSha256 与闭合 blueprint Schema；候选证书要等 CANDIDATE_ACTIVATE 后才形成。
- evidence 与 candidate 的 server-side 缓冲总量 <=40960 字节。按25个SAMPLE、最多16个候选块及 `A×RTO=2,250 ms` 推导：`evidenceTransferTtlMs` 的 BEGIN+25 SAMPLE+COMMIT下界为60,750 ms，含1,000-ms guard后至少62,000 ms；`candidateTransferTtlMs` 从GET被接受起算，GET+16 CHUNK/ACK+RECEIVED下界为40,500 ms，含guard后至少42,000 ms。blueprint/候选/生命周期状态从服务端接受COMMIT起须继续存活到trial FINISH；按25-ms发送窗后的rounded server-age upper bound，候选预算为COMMIT/RESULT 2,250 + candidate download 40,500 + lifecycle 11,747 + FINISH 2,250 + shared processing/cleanup guard 1,000 = 57,747 ms，`candidateStateRetentionMs`暂建议60,000 ms（余量2,253 ms）。共享guard必须覆盖候选本地校验/激活前处理及结束清理的未单独计时工作；须从实现明确分配并测量。若采用其他RTO、rho、发送窗或生命周期年龄则重算。此前12,000-ms TTL不成立；每个TTL起点、释放时点必须和实现一致。

### 候选证书签发时点门禁

V3-B 既有预注册固定候选 profile 为有效期 10 s、V3-B trial start 至少剩余 8 s，即证书年龄预算只有 2 s。若在 FINALIZE_BEGIN/COMMIT 时启动证书有效期，候选材料最多 16 块、按每块 2.25 秒计算下载最坏可占 36 s，证书可能在客户端收齐候选材料前已过期；增大 trial deadline 不能解决有效期冲突。

本草案使用 `candidate blueprint → CANDIDATE_PREPARED → CANDIDATE_ACTIVATE`：传输的是无有效期材料，激活交换之后才构造候选证书。激活请求绑定客户端首次发送的wall/monotonic时间，服务器首次接收时记录对应的server wall/monotonic时间，重放返回相同锚点。为满足既有10s/8s合同，客户端收到激活ACK时的最坏本机年龄必须不超过2,000ms（并留有实现guard）。按普通RTO=250ms、A=9，激活操作2,250ms上界不满足合同；80ms激活/lifecycle RTO仍只是待验证候选。激活sendto返回延迟另限25ms，因此client age ACK bound为745ms；lifecycle MID准入余量在25ms operation-start窗后为54.8255ms。必须由端点执行实际年龄门禁和真实链路验证，不可称为已经保证。冻结前必须用有限状态模型验证真实发送、接收、调度及V3-B start门禁，或另行选择有界`notBefore` / 重新版本化下游契约。

## 4. 预登记三条跨主机轨迹

| trial | probe 丢失计划 | finalize/candidate 丢失计划 | 预期 |
|---|---|---|---|
| V3B0Q-NO_LOSS-C1 | 无 | 无 | 25/25 样本完成，candidate 上传/下载摘要一致 |
| V3B0Q-RESPONSE_DROP_2-C2 | sequence 13 的响应 attempts 1、2 丢失 | sequence 25 的 B0_FINALIZE_SAMPLE_ACK 对 `responseToAttempt=1,2` 丢失 | probe 在 attempt 3 成功；样本重传幂等并在 attempt 3 收到 ACK |
| V3B0Q-B2_COMPOSED_WORST-C3 | sequence 13 请求 attempts 1,2,4,5,7,8 丢失；响应 attempts 3,6 丢失 | B0_FINALIZE_BEGIN_ACK、B0_FINALIZE_RESULT、B0_CANDIDATE_GET_ACK 各对 attempts 1,2；CHUNK_ACK(index=0) 对 responseToAttempt 1,2；B0_CANDIDATE_RECEIVED_ACK 对 attempts 1,2；候选激活专用 80 ms RTO 下 B0_CANDIDATE_ACTIVATE_ACK 对 attempts 1,2 丢失 | probe target attempt 9 成功；各 control/transfer 操作以相同身份幂等恢复；激活仍须在冻结 freshness guard 内完成 |

故障计数必须按 messageType、direction、trialId、logical identity 和 messageAttempt/responseToAttempt 精确核对。计划注入丢失为显式 schedule；跨主机未注入 timeout 是残余观测，不冒充 relay 注入。任一额外 attempt 仍必须连续编号、<=9、在固定 operation deadline 内，且服务器/relay/client 三端账本能解释；计划注入计数不可因额外 timeout 改写。

正式运行选择规则：最多 3 个全新 attempt ordinal，第一份同时通过 eligibility 与 instrument-fidelity 门禁的完整矩阵为确认性结果。失败目录归档后再决定是否按预注册 ordinal 继续；禁止同目录清理重跑。V2 attempt 不计入 V3 的重复，也不得改标为成功。

## 5. 候选截止时间推导

令 B=2、A=(B+1)^2=9、普通 RTO=250 ms、候选 freshness-critical RTO=80 ms、N=25、sampleSpacing=5 ms。单操作上界分别为 2,250 ms 和 720 ms。80 ms 仍是待验证候选，不是冻结参数；其适用范围仅限 CANDIDATE_ACTIVATE 与生命周期 observation。

### 单 trial 候选上界

| 阶段 | 数量/算法 | 上界 |
|---|---:|---:|
| B0_CERT_START | 1 × 9 × 250 ms | 2,250 ms |
| probe 样本 | 25 × 9 × 250 ms + 24 × 5 ms | 56,370 ms |
| FINALIZE_BEGIN | 1 × 9 × 250 ms | 2,250 ms |
| FINALIZE_SAMPLE + ACK | 25 × 9 × 250 ms | 56,250 ms |
| FINALIZE_COMMIT / RESULT | 1 × 9 × 250 ms | 2,250 ms |
| CANDIDATE_GET | 1 × 9 × 250 ms | 2,250 ms |
| 候选材料 chunk + ACK | 16 × 9 × 250 ms | 36,000 ms |
| CANDIDATE_RECEIVED | 1 × 9 × 250 ms | 2,250 ms |
| **CANDIDATE_PREPARED 前阶段小计** | 上述八项之和 | **159,870 ms** |
| ACTIVATE 与生命周期年龄轴 | activation ACK最迟745ms（25-ms `sendto` return cap +720-ms operation bound）；ISSUE为两端本地记录；lifecycle operation-start窗分别为MID 1,000–1,025ms、PRE_EXPIRY 7,000–7,025ms、POST_EXPIRY 11,000–11,025ms；每次最多再用720ms完成操作；最晚client completion age上界11,745ms，rounded server decision age上界11,747ms | **11,745 ms** |
| TRIAL_FINISH | 1 × 9 × 250 ms | 2,250 ms |
| 状态提交/本机调度余量 | 候选 guard | 1,000 ms |
| **候选总上界** | 159,870 + 11,745 + 2,250 + 1,000 | **174,865 ms** |

候选 `perCertificateDeadline=190,000 ms` 时算术余量为 15,135 ms。该总上界不替代年龄安全：MID 最坏 server decision age 在纳入25-ms client operation-start window与`rho=100,000 ppb`后上界为1,745.1745 ms；扣除200-ms freshness guard后，server remaining validity下界为8,054.8255 ms，距V3-B 8,000-ms admission线只余54.8255 ms。实现/调度余量尚未由证据证明，因此deadline通过不能推出freshness通过。

两端activation anchor非同时建立：client intent anchor在首个ACTIVATE sendto前采样，server anchor在第一条被接受的ACTIVATE到达时采样；`sendto`成功返回延迟候选上限25ms，故server anchor相对client intent anchor最晚可能晚`A×RTO + 25 = 745 ms`。所以POST_EXPIRY不能只按客户端名义年龄超过10秒选值。预注册候选条件为：`clientPostOperationStartAge - maximumActivationAnchorLag - driftPad(clientPostOperationStartAge) >= certificateValidity + expiryConfirmationGuard`。按候选RTO80ms、`rho=100,000ppb`和200-ms expiry guard，整数毫秒目标下限更新为10,947ms；草案取整到11,000ms，最小server age为10,253.9ms，确认余量53.9ms。该目标必须由实际client和server两侧monotonic年龄证据确认，不可仅核对sleep/target标签。

ISSUE不发网络RPC；PRE_EXPIRY从旧候选9,200ms改为7,000ms，含25-ms client operation-start window后最迟server decision age为7,745.7745ms，仍低于10秒有效期。POST_EXPIRY候选11,000ms的server decision年龄区间为10,253.9–11,746.1745ms，client completion age上界11,745ms；最早server decision仍高于有效期及200-ms确认guard共53.9ms。候选总和为`159,870 + 11,745 + 2,250 + 1,000 = 174,865 ms`；从COMMIT起的server state retention按rounded server-age upper bound计为`2,250 + 40,500 + 11,747 + 2,250 + 1,000 = 57,747 ms`，60,000-ms retention余量2,253ms。各阶段候选窗口和无损整数公式见`outputs/rdinp-v3b0-clock-qualification-v3-observation-windows-draft.md`；仍须端点实现门禁与目标服务器运行时核验。

三个 transfer/state 生命周期另按其自身起点计算：`evidenceTransferTtlMs=62,000`；`candidateTransferTtlMs=42,000`（从GET接受起算）；`candidateStateRetentionMs=60,000`（从server接受COMMIT起算）。候选retention下界按25-ms observation send window后的rounded server-age upper bound为`2,250 + 40,500 + 11,747 + 2,250 + 1,000 = 57,747 ms`，余量2,253ms。每项均为候选算术，不是实现观察。

### 整个矩阵

- 3 个 trial ×190000 ms =570000 ms。
- matrix finish 往返 2250 ms；启动 readiness、最终 capture drain 和状态落盘合计预留 30000 ms。
- 合计上界 602250 ms；候选 matrixDeadline=630000 ms。
- hostSessionTimeout 候选 660000 ms，必须大于 matrixDeadline 并容纳 server/relay 有界退出。
- 以上都以 timer 单调、RTO 上界成立、服务端/relay 每次操作公平处理、worker 调度/磁盘提交不超过 guard 为条件。超出这些条件时必须在期限前拒绝，不得声称操作成功。

## 6. Oracle 与证据

- 25 个 sequence 恰好各有一个通过语义校验的样本；actual request attempts 由账本推导，不再要求固定 aggregate clientProbeSends。嵌套 sample `attempt` 镜像成功 PROBE 的 messageAttempt；外层 B0_FINALIZE_SAMPLE.messageAttempt 是独立的证据上传重试号，重复上传不改变已观测 probe attempt。target sequence 的预登记成功 attempt 仍精确匹配；所有序列 probe attempts 连续且<=9。
- 每条 B0_FINALIZE_SAMPLE 的外层 sequence 必须与规范 sample 对象内的 sequence 相等；不相等按 `SAMPLE_SEQUENCE_MISMATCH` 拒绝，禁止以外层 transfer key 归档一个内部序号不同的样本。
- 时钟语义由接口草案 §3.2 的整数算法唯一裁决。验证器须用十进制字符串无损解析所有 ns 值；逐样本检查 client/server monotonic 顺序和 wall-monotonic residual；按 request/response 两区间求 sample intersection；以 `ceil(max(ageClient,ageServer)*rho/1e9)` 扩展至发行点；再对全部25个样本求交集，并核验 at-issue/at-expiry absolute-offset profile 上限。reason 优先级与首个失败门顺序也由该节冻结，避免 client/server/verifier 对同一输入选出不同语义拒绝。
- 时钟 oracle 的跨实现金样例位于 `outputs/rdinp-v3b0-clock-qualification-v3-clock-oracle-vectors.json`。它覆盖有效双样本交集、单样本空区间、负发行年龄、wall/monotonic residual 越界及聚合交集为空。sample/message 序列化金样例位于 `outputs/rdinp-v3b0-clock-qualification-v3-finalize-sample-message-vector.json`，包含 canonical bytes、长度和 SHA-256。正式 V3 实现必须以 Python 与 PowerShell 分别逐字段得到相同结果；当前仅做过本地算术/尺寸复算，尚未作为两端实现测试。
- 每次 lifecycle observation 记录 `targetAgeMs`、send intent、首个`sendto`成功返回后的client operation-start age，以及客户端/服务器各自在本机 monotonic clock 计算的actual age；validator依据plan中预注册的operation-start窗口验收。候选公式和server age传播范围见`outputs/rdinp-v3b0-clock-qualification-v3-observation-windows-draft.md`及`outputs/rdinp-v3b0-clock-qualification-v3-observation-window-model-result-v3-20260923.json`。目标年龄只是调度请求，不是观测事实。窗口外产生`OBSERVATION_WINDOW_MISSED`，不得仅因语义reason符合而视为通过。分别记录client send-intent/start/completion age和server decision age；不能由一端年龄替代另一端。
- `J=25 ms` 是target至首个成功 `sendto` 返回后的operation-start候选窗，不得作为调度WCET。预注册冻结前须为每个会影响operation deadline/age window的本机执行路径登记`executionReserveNs`、计时区间、来源和验证方法；缺失或未验证的reserve不得默认为0。任一固定deadline或年龄窗因本地计时器/事件循环迟到而错过时，记录结构化`LOCAL_SCHEDULER_OVERRUN`或`OBSERVATION_WINDOW_MISSED`，不得延长RTO、补发超额attempt或将本机调度延迟归为网络丢包。该次资格结果必须失败；若操作系统可能无限期不调度进程，则只能声明恢复后fail-closed，不能声称在任意有限墙钟时间内终止。out-of-band host-run evidence draft 为此列出独立于UDP reason的`LOCAL_SCHEDULER_OVERRUN`、`OBSERVATION_WINDOW_MISSED`和`CLIENT_VALIDATION_FAILED`失败码；这些编码检查仍为合成测试，不证明执行reserve。
- A=9有限丢包模型还须与本机超时回调时间组合：以B=2最坏`LLDLLDLLD`轨迹计，attempt 9之前有8次超时到重发转移；若每次重发调度最坏迟延为`maxRetryDispatchLagNs=D`，完整成功往返上界为`maxSuccessfulResponseLatencyNs=Rmax`，最坏完成时间为`8×(RTO+D)+Rmax`。固定deadline为`9×RTO`，故必须证明`8×(RTO+D)+Rmax < 9×RTO`，等价于`8×D+Rmax < RTO`。只写“response < RTO”没有正slack，不能推出对任意正调度迟延的deadline保证。每个attempt的response deadline为`min(sendtoReturnMono+RTO, operationDeadlineMono)`；全局deadline优先。operation-start后及每次重发时，必须按接口草案§5.1用`(A−j)×(RTO+D)+Rmax`（重发发送前另计本次D）检查剩余预算；不能沿用“每次attempt都必须再剩完整RTO”的条件，否则会把仍能在全局deadline前成功的attempt 9误判为不可发送。dispatch lag可由相邻client `sendtoReturnMonoNs`与注册RTO计算，成功RTT可由客户端完成点减matched attempt的`sendtoReturnMonoNs`计算；observed maxima不等于运行时上界。候选整数敏感性及逐attempt剩余预算结果见`outputs/rdinp-v3b0-clock-qualification-v3-retry-dispatch-slack-check-v3-20260923.json`；当前观测 Schema 含`retryTimingProfileSha256`且验证 observed D/Rmax caps 的结果见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v9-20260923.json`。其绑定的`outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json`明确是`SYNTHETIC_ONLY`，不是runtime上界。若采用额外operation deadline reserve，必须同时纳入所有年龄/状态TTL/全局deadline预算并在计划中显式冻结，不能靠扩大本次deadline事后吸收迟到。
- 计划的 probe、sample-finalize、candidate-transfer fault counters 精确匹配上表；重传、重复 ACK、COMMIT 重放及候选重放都必须同身份、同 payload/hash。
- 在 B/RTO 假设内，客户端与服务器须对同一 semantic reject 记录相同 operation key 与 reason；若超出通信假设且终止消息未获确认，只记录本地 `PEER_OUTCOME_UNCONFIRMED`，不得声称跨端一致拒绝或共识。
- 所有应用 UDP payload <=1000；PCAP 中禁止 IPv4 MF=1、fragment offset 非零、截断/未知包。完整 PCAP payload 与 relay hash-chained ingress/egress multiset 一一对应。
- 候选 blueprint 只能在重组/摘要/Schema 校验后交给 client；激活后构造的候选证书必须显式标记 qualificationCandidate=true、formalQualification=false。只有独立资格报告通过后才可产生正式 V3-B 可消费资格证书。
- Host runner 必须分别记录 sudo launcher PID 与实际 tcpdump PID，对真实 tcpdump 进程发停止信号，设置 drain/exit deadlines；残留子进程、无退出码、无 capture summary 或缺少 HOST-SUCCESS 时整次 host attempt 无效并归档。

## 7. 冻结前的必做核验

1. 先解决 10 s/8 s profile 与 candidate transfer/activation 的兼容性；在此之前不冻结版本号、planSha256 或矩阵期限。
2. 固定 sample vector 规范编码和跨 Python/PowerShell 测试向量；以闭合 Schema 最大字段计算 wire size，保证 worst-case <=1000 字节。
3. 用有限状态模型枚举 B=2 下 start/probe/sample/begin/commit/get/chunk/receipt/activate/consume/finish 的丢失、重复与迟到；核实 TTL、A=9、deadline、幂等终态和 certificate actual-age window。
4. 重算 per-certificate/matrix/host deadlines；覆盖 activation、lifecycle、capture PID stop/drain、失败归档和有界 teardown，确保公式与状态机起止时点一致。
5. 修复 V2 host wrapper 的 PID 监管问题：pidfile 指向真实 tcpdump 子进程；SIGINT、wait、bounded escalation 和证据 marker 均可审计。
6. 以全新目录实现 V3，更新 Schema、manifest、plan、runbook 和证据 oracle；V2 归档保持只读。
7. 新包完成无特权/离线 gate 后再生成 SHA-256 部署包；Windows 与 Ubuntu 的正式运行仍由用户协调，不由后台任务自动启动。
8. 若目标环境没有可执行的硬实时/网络上界，另由研究负责人选择是否将结论降为“指定运行域内的统计资格”，并在运行前冻结 p、置信度、同时声明数 M、操作类别及独立运行块。零违反样本量公式与示例见`outputs/rdinp-v3b0-clock-qualification-v3-runtime-timing-statistical-plan-v1-20260923.md`。统计资格不能替代`8D+Rmax<RTO`中的硬界，也不能解锁原本要求确定性保证的正式矩阵。

