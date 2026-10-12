# RDINP V3-B0.1 跨主机时钟资格协议接口草案

状态：设计草案，尚未实现、冻结或预注册。基于 V2 的三个失败/中断 attempt 与本地 V2 源码审阅形成。V2 证据只读保留；本文不授权重跑 V2 或启动正式实验。当前 PROBE fresh-anchor/cache/response-correlation 纯参考模型已通过10个语义用例和B=2/A=9的10,812个有限丢包轨迹；生成报文另通过11个 Draft 2020-12 Schema 正反例。这不等于跨端点、真实时钟或网络资格验证。

当前 PROBE 复核以本文后续 v1/v2/v3 记录为历史，v4 结果快照为 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-model-result-v4-20260923.json`（SHA-256 `d0200b2b1eab67f4a57c4f1fb2dac08b47c86bced5a3325330db659821bc703c`）与 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-schema-check-v4-20260923.json`（SHA-256 `cd8d9fa48b0206ed138e906d8718506a633beda113e0953cf2fe25a4f2a15b3e`）。v4增加 server trial-invalid 锁存、冲突后重放拒绝和 modeled TRIAL_FINISH rejection；注意其拒绝原因尚未加入当前 wire schema。

**冻结前未决项：** 同一 PROBE `messageAttempt` 下若收到不同原始字节，v4参考模型会锁存 `TRIAL_INVALID` 并使试验完成拒绝，但当前 `B0_TRIAL_FINISH_ACK` 的 `reason` 枚举没有 `PROBE_ATTEMPT_CONTENT_COLLISION`，PROBE Schema 也没有专门的拒绝消息。需要选择：增加有界 `B0_PROBE_REJECT`；或在现有 `B0_TRIAL_FINISH_ACK` 中增加并返回冲突码；或仅记录服务端 host failure、客户端以 deadline failure 收敛。每种方案必须写明重试/截止时间和双方终态，不得把V2“服务端记错、不回PROBE响应”的行为直接当作已冻结语义。只读对照见 `outputs/rdinp-v3b0-probe-attempt-implementation-audit.md`。

## 1. 目标与边界

本修订解决三件事：

1. 避免客户端样本证据请求和服务器候选证书响应发生 IPv4 分片，并保证双向每个数据报可独立捕获、解析和跨层关联。
2. 把计划注入丢包、实际重传、重复消息和终止截止时间分开定义，避免把合法的有界重传误判为固定发送次数错误，也避免事后放宽预算。
3. 让服务器 wrapper 有界停止真实 tcpdump 子进程，避免客户端已完成而服务器仍停留在 READY。

V3-B0.1 仍是跨主机时钟实现资格验证，不代表 UTC 精度、生产级认证、无线网络确定性或 6G 资源协商协议已获证明。

## 2. 消息信封与身份绑定

候选架构区分完整控制信封与紧凑数据块/样本信封。当前24种 START/challenge、PROBE、lifecycle、SAMPLE/CHUNK/finalize-candidate、trial-finish 和 matrix-finish UDP 消息均有闭合 JSON Schema 草案与单端候选线长估算；另有本机 runner 事件证据 Schema 草案 `outputs/rdinp-v3b0-clock-qualification-v3-host-run-evidence.schema.json`。字段边界清单见 `outputs/rdinp-v3b0-clock-qualification-v3-message-coverage.md`。本文字段表不代表这些草案已通过 JSON Schema 引擎、语义向量、wire-size 跨实现或运行时验收。BEGIN/COMMIT/RESULT 等控制消息包含完整身份；SAMPLE/CHUNK 通过已接受的传输描述符关联到完整身份：样本向量上传由 `B0_FINALIZE_BEGIN_ACK` 建立，候选材料下载由 `B0_FINALIZE_RESULT` 建立。所有消息冻结前均须通过闭合 Schema/语义验证、最坏线长预算、双实现一致性和逐包运行时断言。

生命周期评估采用 `B0_LIFECYCLE_OBSERVE` / `B0_LIFECYCLE_ACK` 草案，观察名仅限 `MID|PRE_EXPIRY|POST_EXPIRY`。`ISSUE` 检查来自此前的 `B0_CANDIDATE_ACTIVATE` / accepted ACK 与两端本地签发记录，不发送生命周期 RPC。生命周期请求携带候选证书摘要、客户端本机 wall/monotonic 锚点及 256-bit 随机 `observationRequestId`；重传沿用同一观察 ID、请求 ID和时间锚点，只递增 `messageAttempt`，同一 attempt 的重复必须逐字节相同。紧凑 ACK 通过 `observationRequestId + responseToAttempt` 关联到唯一待处理请求描述符，accepted 时回传服务器决策 wall/monotonic 锚点、`temporalValid`、`profileAdmissibleIfQualified` 和有限枚举 `decisionCode`，不传原因数组。ACK 的 `accepted` 仅表示请求被正确关联并完成评估，并不表示证书被接受。草案定义 `decisionCode` 为 full-oracle reason sets 的确定性投影：temporal-invalid 时若含 `CERTIFICATE_EXPIRED` 取该码，否则若含 `CERTIFICATE_NOT_YET_VALID` 取该码，否则取 `TEMPORAL_INVALID_OTHER`；temporal-valid 且 profile-admissible=false 时取 `INSUFFICIENT_REMAINING_VALIDITY`；其余取 `ADMISSIBLE`。客户端与离线验证器必须以已持有的候选证书、原始请求时间锚点和 ACK 服务器时间锚点重新计算完整 oracle，并验证投影码与两个标志一致；投影码不能替代完整计算。预期投影向量见 `outputs/rdinp-v3b0-clock-qualification-v3-lifecycle-decision-code-vectors.json`，尚未由 oracle 或两端实现执行。

Trial 与矩阵完成分别使用 `B0_TRIAL_FINISH[_ACK]` 与 `B0_MATRIX_FINISH[_ACK]` schema 草案。Trial 请求携带固定4项年龄检查点 `[ISSUE,MID,PRE_EXPIRY,POST_EXPIRY]`、候选证书摘要和 full trial identity；其中 ISSUE 对应 activation/ISSUE 记录，只有后三项对应 lifecycle RPC。接受的 `B0_TRIAL_FINISH_ACK` 应报告 `observedLifecycleEvaluations=3`，并由语义门禁另行确认 activation/ISSUE 记录存在。Matrix 请求是 run-scoped，携带3项已完成 trial ID 与两个计划摘要，不填充无意义的 `trialId/probeId=null`；具体 trial ID 列表及顺序仍须与冻结 plan 精确匹配。ACK 使用随机完成请求 ID 和 `responseToAttempt` 关联 pending descriptor，并返回 bounded observed counts；接受时各计数必须等于计划值，重复 FINISH 必须幂等且冲突请求 fail closed。完成 ACK 不等同于本机 host runner 成功：tcpdump 停止、namespace teardown、进程退出和 host-success marker 仍须由本机 evidence 事件序列按独立状态机证明。生命周期、trial/matrix finish 和 host-run 终态的提议转移见 `outputs/rdinp-v3b0-clock-qualification-v3-lifecycle-finish-state-machine.md`。

年龄阶段消息边界已在接口 Schema 与固定线长向量间重新核验：Trial FINISH 保留四个年龄检查点；Lifecycle OBSERVE 仅允许 MID/PRE_EXPIRY/POST_EXPIRY；接受的 Trial FINISH ACK 报告三次 lifecycle evaluation。35个最大字段实例仍低于 1,000-byte UDP payload cap（最大 972 bytes）；Python Draft 2020-12 结构验证与 Windows PowerShell CJSON 字节交叉复算结果分别见 `outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-schema-validation-result-v3-20260923.json` 和 `outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-cross-runtime-check-result-v3-20260923.json`。这些是本地固定向量检查，不是端点运行证据。

FINISH 持久性候选要求：服务端在发 ACK 前，以一个原子事务持久化 operation scope、request ID、去除 `messageAttempt` 后的语义摘要及不可变 terminal result。重启后同 ID/同语义只重放该结果并设置当前 `responseToAttempt`；同 ID 改语义或终态后另一个 ID fail closed。若提交前崩溃使请求重新评估，任何语义副作用必须与 terminal record 同事务提交，或由独立幂等键保护。该规则目前只由本地 SQLite reference model 在提交前/后注入异常并 close/reopen 检查；结果见 `outputs/rdinp-v3b0-clock-qualification-v3-finish-durable-replay-check-v1-20260923.json`，不是生产服务器崩溃恢复证据。

**完整控制信封字段：** protocol 固定为 6G-RDINP；version 固定为 v3b0q-qualification-v3；type 为明确枚举；studyRunId 为运行唯一 ID；attemptOrdinal 为冻结计划中的正整数；trialId、probeId、challengeNonce 标识当前 trial/challenge；clientBootId 与 serverBootId 都绑定本次双端运行；适用传输的 transferId 为唯一标识；每个可重试的请求/数据消息带 `messageAttempt`（1..9）。对应 ACK/RESULT 带 `responseToAttempt`，其值必须指向已发送的一个消息家族 attempt。语义键按消息家族定义，见 §5.1：普通控制重试的 messageAttempt不改变语义键，PROBE的 messageAttempt则标识单次采时尝试。完整控制消息重复携带两端 boot ID；紧凑 SAMPLE/CHUNK/ACK、`B0_CERT_START_ACK` 及 `B0_CANDIDATE_ACTIVATE_ACK` 则分别由已接受的 BEGIN、START 或候选传输/激活描述符继承身份。

`B0_CERT_START_ACK` 通过 `challengeRequestId + responseToAttempt` 唯一关联尚未完成的 START 描述符；challengeRequestId 为本 run/attempt/session 内不得复用的随机256-bit小写十六进制值。成功响应回传 `challengeNonce`、`serverBootId`、`serverId` 和 `planIdentitySha256`。后者定义为四个十六进制摘要字段 `issuerBuildSha256`、`planSha256`、`targetPlanSha256`、`verifierBuildSha256` 构成的恰好四键 CJSON-1 对象的 SHA-256，客户端必须独立重算；字段向量见 `outputs/rdinp-v3b0-clock-qualification-v3-plan-identity-vector.json`。若零个或多个 pending START 匹配、challengeRequestId 被重用但语义字段不同，必须 fail closed。

`B0_PROBE_REQUEST.messageAttempt`（1..9）在 probe 专用规则中就是该 sequence 的测量尝试编号，而不是另叠加一个 probeAttempt 计数。每个新编号使用新的 client wall/monotonic send 锚点；同一编号的网络重复必须逐字节相同，服务器按 run/attempt/trial/probe/challenge/sequence/messageAttempt 缓存一次 server receive/send 锚点。成功样本中的 `attempt` 复制成功的 probe `messageAttempt`。`B0_PROBE_RESPONSE` 不重复回显 client send 时间锚点；它携带 `responseToAttempt`、sequence、服务端收发锚点和实际收到请求数据报的 `requestPayloadSha256`。客户端保留本地 send 锚点，且只有当响应完整身份匹配当前 run/trial/probe/challenge/boot pair、`responseToAttempt` 对应到该次 probe attempt、摘要匹配精确原始请求 bytes 时才能组装样本。`outputs/verify_rdinp_v3b0_probe_attempt_model.py` 已通过8个 focused semantic cases，并在注册的每方向最多连续B=2丢失及及时往返假设下，有限枚举A=9的10,812个请求/响应词组合，全部构造成功；A=8保留1条未完成轨迹。结果快照为 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-model-result-v1-20260923.json`。生成的两次请求/响应对及7个负例另由 `outputs/validate_rdinp_v3b0_probe_attempt_schema.py` 完成11/11 Draft 2020-12 检查，结果见 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-schema-check-v1-20260923.json`。该模型只覆盖单序号有限丢包词、理想及时服务响应和参考缓存，不实现真实定时器或生产端点；因此不构成实际网络资格保证。

**紧凑数据块信封字段：** protocol、version、type、transferId、chunkIndex、chunkCount、messageAttempt、chunkSha256、dataBase64。chunk ACK 附带 transferId、chunkIndex、responseToAttempt、chunkSha256、accepted 和 reason。transferId 未通过对应描述符建立或已过期的 CHUNK 必须被拒绝，且不得创建新状态。

**紧凑样本信封：** `B0_FINALIZE_SAMPLE` 使用 protocol、version、type、transferId、sequence、messageAttempt、sampleSha256、sample；ACK 使用 transferId、sequence、responseToAttempt、sampleSha256、accepted、reason。BEGIN 被服务器接受并返回 BEGIN_ACK 后，transferId 已绑定完整的 run/trial/probe/nonce/boot 身份；样本或 ACK 不再重复携带这些长字段。未建立、过期或跨身份的 transferId 必须拒绝。样本信封、ACK 与嵌套记录的 Schema 草案分别为 `outputs/rdinp-v3b0-clock-qualification-v3-finalize-sample-message.schema.json`、`outputs/rdinp-v3b0-clock-qualification-v3-finalize-sample-ack.schema.json` 和 `outputs/rdinp-v3b0-clock-qualification-v3-clock-sample.schema.json`。

完整控制子协议的10类闭合消息Schema草案集中于 `outputs/rdinp-v3b0-clock-qualification-v3-control-messages.schema.json`；紧凑 CHUNK ACK 的Schema为 `outputs/rdinp-v3b0-clock-qualification-v3-transfer-chunk-ack.schema.json`。这些文件仍是候选，未经过 Python/PowerShell 双实现的 serializer/deserializer 运行核验。

relay、客户端和验证器必须将每条紧凑 CHUNK/ACK 事件关联到唯一已接受描述符；无对应描述符、多重匹配、过期匹配或跨 trial/attempt 匹配均为证据错误。逻辑块身份由 transferId + chunkIndex 唯一确定，重传不得更换该身份。

除样本时间戳外，任何计数器均为有界整数。时间戳使用十进制字符串表示的非负整数纳秒，禁止 JSON 浮点数。所有消息由 UTF-8 JSON 编码；应用层证据摘要针对实际传输的字节序列计算，不允许接收端重新序列化后再比较摘要。

候选 wire canonicalization `RDINP-CJSON-1`：所有消息使用对象键按 Unicode 码点升序、无空白分隔符的 UTF-8 JSON；不带 BOM 和尾随换行；协议 string 值限制为 ASCII；整数使用最短十进制形式；禁止重复键、浮点数、NaN 和 Infinity。发送端必须以该 canonical byte sequence 直接发送；接收端摘要校验原始收到的 bytes，不得 parse 后重新序列化来替代原字节摘要。现有四个固定 golden vectors 已在本机 Python 3.14.4 与 Windows PowerShell 5.1.26100.6899 上得到相同字节长度和 SHA-256；Linux 服务器运行时、生产端点 serializer、所有合法值和运行时 sendto 长度仍未验证。

## 3. 双向分块 finalize 消息

| type | 方向 | 附加字段 | 作用 |
|---|---|---|---|
| B0_FINALIZE_BEGIN | client → server | transferId、objectType=CLOCK_SAMPLE_VECTOR_V1、clientBootId、serverBootId、sampleCount=25、objectByteLength、objectSha256 | 为一个 trial 声明唯一、有界的样本向量传输；此消息不启动证书有效期 |
| B0_FINALIZE_BEGIN_ACK | server → client | transferId、accepted、reason、serverBootId | 确认接受传输或给出确定拒绝原因 |
| B0_FINALIZE_SAMPLE | client → server | transferId、sequence、messageAttempt、sampleSha256、sample | `sample` 必须符合 `outputs/rdinp-v3b0-clock-qualification-v3-clock-sample.schema.json`；一个完整样本记录为一个有界数据报；重传保持逻辑身份与样本内容不变 |
| B0_FINALIZE_SAMPLE_ACK | server → client | transferId、sequence、responseToAttempt、sampleSha256、accepted、reason | 幂等确认该样本记录；只在收到并核验后计入证据集 |
| B0_FINALIZE_COMMIT | client → server | transferId、sampleCount、objectSha256 | 请求样本向量完整性、顺序与时钟语义验收 |
| B0_FINALIZE_RESULT | server → client | accepted、reason、candidateTransferId、candidateByteLength、candidateChunkCount、candidateSha256 | 成功时仅返回无有效期的候选材料传输描述符，不内嵌候选正文或可消费证书 |
| B0_CANDIDATE_GET | client → server | candidateTransferId、candidateSha256、messageAttempt | 初始化或幂等恢复候选材料下载 |
| B0_CANDIDATE_GET_ACK | server → client | candidateTransferId、responseToAttempt、accepted、reason；accepted 时含 chunkCount | 确认下载状态；成功后服务器按序发送第一个未确认块 |
| B0_TRANSFER_CHUNK | server → client | 紧凑信封：transferId、chunkIndex、chunkCount、messageAttempt、chunkSha256、dataBase64 | 以有界块传送候选材料 UTF-8 字节；下载完成不等于证书已签发 |
| B0_TRANSFER_CHUNK_ACK | client → server | transferId、chunkIndex、responseToAttempt、chunkSha256、accepted、reason | 幂等确认候选材料块 |
| B0_CANDIDATE_RECEIVED | client → server | candidateTransferId、candidateSha256、clientBootId | 客户端组装并核验候选材料后确认接收 |
| B0_CANDIDATE_RECEIVED_ACK | server → client | candidateTransferId、accepted、reason | 将传输状态置为 CANDIDATE_PREPARED；尚未启动证书有效期 |
| B0_CANDIDATE_ACTIVATE | client → server | candidateTransferId、candidateSha256、clientIssuedWallNs、clientIssuedMonotonicNs、clientBootId | 客户端申请激活已校验的候选材料；两项 clientIssued 锚点在第一次 `sendto` 前采样并在所有重传中复用 |
| B0_CANDIDATE_ACTIVATE_ACK | server → client | candidateTransferId、responseToAttempt、accepted、reason；accepted 时另含双端 wall/monotonic 锚点及 candidateCertificateSha256 | 紧凑、descriptor-bound 响应；服务器固定并幂等返回双端签发锚点，双方据同一材料和锚点构造候选证书 |

`B0_TRANSFER_CHUNK` 的闭合 JSON Schema 草案为 `outputs/rdinp-v3b0-clock-qualification-v3-transfer-chunk.schema.json`。Schema 约束 base64 文本最多684个 ASCII 字符；语义验收还必须解码、重编码比对 canonical base64、核验解码后原始块为1..512 bytes、校验 SHA-256、`chunkIndex < chunkCount`，并将总块数/总字节数与 FINALIZE_RESULT 描述符绑定。

`transferId` 是每条传输数据消息的活动传输标识：`B0_FINALIZE_BEGIN` 至 `B0_FINALIZE_COMMIT`（含逐样本消息）使用 `evidenceTransferId`；`B0_CANDIDATE_GET`、`B0_TRANSFER_CHUNK`、`B0_CANDIDATE_RECEIVED` 与 `B0_CANDIDATE_ACTIVATE` 使用 `candidateTransferId`。`B0_FINALIZE_RESULT` 的通用 `transferId` 仍标识已完成的 evidence transfer，并另外返回新的 `candidateTransferId`；两者必须不同。完整信封里的通用 `transferId` 与消息表中相应命名字段必须相等，否则拒绝 `TRANSFER_ID_MISMATCH`。Compact SAMPLE 的 `transferId` 是 evidence ID；compact CHUNK 的 `transferId` 是 candidate ID。接受的 BEGIN/RESULT descriptor 分别把该 ID 绑定到同一完整 trial 身份和对应对象摘要，任何重放不得切换传输对象。`B0_CANDIDATE_ACTIVATE_ACK` 是 descriptor-bound 紧凑响应，不带通用 `transferId` 或完整 trial 身份；接收端须按 `candidateTransferId + responseToAttempt + B0_CANDIDATE_ACTIVATE` 操作类型，在当前 run/attempt/trial 的已接受候选描述符和幂等激活记录中唯一匹配，零匹配或多重匹配均 fail closed。ACK 返回的双端锚点和证书摘要只对该唯一激活记录有效。

当前覆盖的24种 UDP 消息已有逐类型候选 CJSON 最坏线长账本 `outputs/rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json`。截至2026-09-23，35个最大字段实例通过 Draft 2020-12 结构校验，Python/PowerShell 对35个固定canonical向量的字节串、长度和摘要一致，24类账本最大值逐类相符；这些仍只验证固定草案向量，不等于所有合法对象或运行时 `sendto` 测量。out-of-band runner evidence 已有 Schema 与合成链语义检查，但没有真实 host-run 记录。不能据此宣称全 protocol wire/host-evidence 门禁通过。

### 3.1 身份与摘要规则

- BEGIN、COMMIT、RESULT、CANDIDATE_GET、CANDIDATE_RECEIVED、CANDIDATE_ACTIVATE 均绑定完整运行/试验身份、nonce、transferId 与双方 boot ID；每个 SAMPLE/CHUNK/ACK 通过已登记的 transferId 绑定身份与唯一方向。服务器拒绝跨 trial 或跨 attemptOrdinal 拼接。
- transferId 在同一逻辑传输及其所有重传中保持稳定；逻辑块以 transferId + chunkIndex 识别。若相同身份对应不同内容摘要，必须 fail closed。
- SAMPLE 的语义键为 transferId+sequence；候选块的语义键为 transferId+chunkIndex；控制请求以 operationType+transferId/logicalItemId识别。一般完整控制请求的 `messageAttempt` 标识同一不可变操作的重试；PROBE 是明确例外，其 `messageAttempt` 是一次新测量的序号，新的编号带新的 client send anchors，单个编号重复则必须字节相同并命中相同缓存结果。SAMPLE envelope 自身的 `messageAttempt` 仅标识证据上传重试；嵌套 `sample.attempt` 是已成功 probe 的序号，重传 SAMPLE 时保持不变。响应的 `responseToAttempt` 必须按各自消息家族指向对应 attempt；不能跨家族解释。
- `B0_FINALIZE_SAMPLE.sequence` 与嵌套 `sample.sequence` 为冗余绑定字段，接收端必须逐条比较相等；不相等时返回 `SAMPLE_SEQUENCE_MISMATCH` 并 fail closed。sample hash 覆盖嵌套 sequence，transfer idempotency key 使用外层 sequence。嵌套 `sample.attempt` 必须等于成功 probe request 的 `messageAttempt`；SAMPLE envelope 自身的 `messageAttempt` 仅是证据上传重试号，两者不得混用。
- activation 的 `clientIssuedWallNs/clientIssuedMonotonicNs` 在客户端第一次发送前采样并在重传中固定；服务端 issued 锚点取首个通过身份/摘要检查的 ACTIVATE 到达时的 server 本机 wall/monotonic 时间，重放不得重置。各端只用自己的 monotonic 锚点算证书年龄，不可跨主机相减 monotonic 值。
- `sampleSha256` 是单个 sample JSON 值经 `RDINP-CJSON-1` 编码后的 SHA-256。样本向量严格由 sequence 1..25 的 sample 值按 sequence 升序组成；`objectByteLength` 和 `objectSha256` 分别是 `CJSON-1(sampleVector)` 的字节数和 SHA-256。所有时间戳为十进制字符串，禁止浮点及非有限数值。BEGIN envelope 独立绑定运行/试验/nonce/boot 身份，不混入 sampleVector digest。
- `sample` 对象闭合字段定义见 `outputs/rdinp-v3b0-clock-qualification-v3-clock-sample.schema.json`；compact `B0_FINALIZE_SAMPLE` envelope 定义见相邻 `...-finalize-sample-message.schema.json`。两者均为草案、尚未冻结；842-byte最大字段向量已纳入35例的 Python/PowerShell 固定字节交叉复算及 Draft 2020-12 实例校验，但尚未由生产端点实际 `sendto`，也未纳入冻结 manifest。
- `candidateSha256` 是完整候选材料规范 JSON 字节的 SHA-256；`chunkSha256` 是单块 base64 解码后的原始字节摘要。Windows 与 Linux 实现必须共用逐字节测试向量。摘要不是认证签名；base64 只用于 JSON 传输，摘要不针对 base64 文本。
- 服务端先核验样本数、多重集、每条 sampleSha256、总 objectSha256，再执行时间戳、nonce、boot ID 与生命周期检查。客户端重组候选材料后核验字节摘要和闭合 Schema；只有候选材料激活后才构造带有效期的候选证书。
- 数组的语义顺序由证据 JSON 明确定义；对象键排序不用于替代实际传输字节摘要。
- 候选材料正文不得再内嵌于 B0_FINALIZE_RESULT；这个描述符消息仅给出 transfer ID、字节数、块数和 SHA-256。证书有效期只从激活协议定义的双端锚点起算。

### 3.2 时钟偏移区间与有效期语义

V3-B0 不只运送样本；客户端、服务器和独立 verifier 必须按以下同一整数公式解释样本。该算法及下面 profile 值来自既有冻结 V3-B profile，不修改 `rdinp-v3b0-composable-clock-preregistration-v1`。

令 `theta = server_wall_time - client_wall_time`。每个样本含客户端发出时间 `c1`、服务器收到时间 `s2`、服务器回复时间 `s3`、客户端收到时间 `c4`，均使用纳秒整数。假设每个方向单向延迟在 `[0,D]`，时间戳误差上界为 `E`：

```text
request interval  = [s2 - c1 - D - E, s2 - c1 + E]
response interval = [s3 - c4 - E,     s3 - c4 + D + E]
sample lower      = max(request.lower, response.lower)
sample upper      = min(request.upper, response.upper)
```

若 `sample lower > sample upper`，样本拒绝。每台主机各自验证 send≤receive / receive≤send 的 monotonic 顺序；并计算本机 wall-monotonic residual：

```text
clientResidual = (c4Wall-c1Wall) - (c4Mono-c1Mono)
serverResidual = (s3Wall-s2Wall) - (s3Mono-s2Mono)
```

任一 residual 绝对值超过 `maximumWallMonotonicDivergenceNs` 就拒绝。所有 ns 输入先按十进制字符串无损解析，公式运算使用任意精度有符号整数；禁止浮点中间值、静默溢出或饱和算术。

`maximumRelativeDriftPpb=rho` 在本 profile 中指**client/server 两个 monotonic clock 的最大相对速率差**，不是各自相对 SI 秒的单钟误差。对同一真实时间区间，若 `deltaClientNs>0`，资格前提为 `abs(deltaServerNs-deltaClientNs) <= ceil(deltaClientNs*rho/1e9)`；跨端资格测量须证明该 pairwise bound。若仪器只给出每台时钟相对 SI 的独立误差上限，必须先推导 pairwise worst case，不能直接把单钟误差值当 `rho`。生命周期 target→server decision 的 drift pad 使用相同定义；非同时发行锚点的最大延迟另行扣除，不能并入或抵消 `rho`。对样本扩展到候选发行点：

```text
ageClient = issuedClientMonotonicNs - clientReceiveMonotonicNs
ageServer = issuedServerMonotonicNs - serverSendMonotonicNs
pad       = ceil(max(ageClient, ageServer) * maximumRelativeDriftPpb / 1,000,000,000)
sampleAtIssue = [sampleLower-pad, sampleUpper+pad]
```

`ceil(x*rho/1e9)` 必须用整数运算实现：`(x*rho + 999999999) // 1000000000`（本协议中 `x>=0`、`rho>=0`）。Python 和 PowerShell 实现必须得到相同整数，不得把纳秒先转为 binary64。

负 age 拒绝。25 个样本按 sequence 排序后取所有 `sampleAtIssue` 的交集：`L=max(lower_i)`、`U=min(upper_i)`；若 `L>U` 则拒绝。`certifiedAbsoluteOffsetAtIssue=max(abs(L),abs(U))`。期限 `T=10 s` 的 drift allowance 是 `ceil(T*rho/1e9)=1 ms`；`certifiedAbsoluteOffsetAtExpiry=certifiedAbsoluteOffsetAtIssue+driftAllowanceAtExpiry`，必须不超过 profile 的 100 ms absolute-offset 上限。

固定 profile 参数为：`D=100 ms`、`E=2 ms`、relative drift `rho=100,000 ppb`、wall/monotonic divergence `2 ms`、证书寿命 `10 s`、V3-B 开始时 minimum remaining validity `8 s`、probe 样本数25。证书消费时，客户端与服务器各自从自己的 monotonic issuance anchor 计算 age/remaining；验证器分别检查两个值，不跨主机相减单调时钟。V3-B admission 要求两端 `remainingValidity >= 8 s` 且所有 temporal gates 通过。

候选 lifecycle RTO 与实际年龄窗口采用独立的实现门禁；其候选公式/窗口在`outputs/rdinp-v3b0-clock-qualification-v3-observation-windows-draft.md`定义。目标年龄仅是调度输入，正式实现必须分别记录send intent、首个`sendto`成功返回后的client operation-start、server decision及client completion四处本机单调时间/年龄，并由plan中冻结的operation-start窗口验证；跨主机单调时间不得直接相减。主机本地证据形状见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence.schema.json`，合成边界用例见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-20260923.json`及`outputs/verify_rdinp_v3b0_observation_age_vectors.py`，11例参考判定器结果见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-result-v2-20260923.json`。证据中的`retryTimingProfileSha256`必须绑定实际使用的D/Rmax profile；当前候选文件`outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json`被明确标记为`SYNTHETIC_ONLY`，其结构由`outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json`校验。跨记录语义检查v9已要求observed retry dispatch lag与matched-response latency不超过profile上限，并以10个Schema负例、20个配对语义负例测试越界拒绝；结果见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v9-20260923.json`。这只证明本地合成证据契约的行为，不证明host profile或生产端点合格。

为使 server/client/verifier 的拒绝 reason 可逐字节比较，计算顺序固定为：先验证闭合 Schema、样本集合恰为 sequence 1..25 及 transfer 身份；其次按 sequence 升序检查两端 monotonic 顺序与 wall-monotonic residual；再计算每条 sample interval，遇到空区间即拒绝；随后计算发行 age，任一为负即拒绝；再对所有 drift-expanded intervals 求交集；最后依次检查 at-issue offset 上限、at-expiry offset 上限和消费时两端各自的剩余有效期。验证器遇到首个失败门即记录对应冻结 reason；不得继续到后续门并选择另一个 reason。

此处 V3-B0 校准生命周期消息的候选 `RTO=80 ms` 只用于候选发行/年龄观察阶段；它不改动冻结 V3-B profile 中的 `attemptTimeoutNs=250 ms`、6 s deadline 或8 s admission 条件。候选参数与下游冻结值须作为不同 profile 字段记录，防止实现误覆盖 V3-B v1。

### 3.3 大小与资源上限

- 建议冻结每个 UDP 应用负载上限为 1000 字节；该值是协议门限，不是路径 MTU 的普遍保证。SAMPLE envelope 与 sample-record 的842-byte最大字段固定向量已通过本机 Python/PowerShell 字节一致性和 Draft 2020-12 实例校验；仍须由 Linux 服务器端 Python 与实际生产 endpoint 复算，并在发送前断言实际 `sendto` 长度，不能把固定向量结果当运行证据。

### 本地 wire/schema 验证状态（2026-09-23）

24种 UDP 类型、35个单例/accepted/rejected 最大字段实例、9份报文Schema的本地验证记录见 `outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-schema-validation-result-v3-20260923.json`；Windows PowerShell 独立CJSON向量校验见 `outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-cross-runtime-check-result-v3-20260923.json`。结果只证明这些固定实例与当前草案Schema/ledger相容。Linux服务器运行时、实际UDP端点及 `sendto` 断言仍是未完成项。
- 紧凑 B0_TRANSFER_CHUNK 信封只含 protocol/version/type/transferId/chunkIndex/chunkCount/messageAttempt/chunkSha256/dataBase64。对最长合法 ID、固定 version/type、64 字符摘要、最大 chunkIndex/count/messageAttempt，以 UTF-8 紧凑排序 JSON 序列化核算：原始块 512 字节对应 684 字符 base64，完整 UDP 应用负载为 972 字节，距 1000 字节门限保留 28 字节；最大候选材料 8192 字节恰为 16 个等长块。因此候选值为 `maxRawChunkBytes=512`、`maxChunkCount=16`。字段/schema/序列化器变更必须重算，运行时仍须逐包测量并强制不超过 1000 字节。
- 候选资源配置：聚合样本向量最大 32768 字节；恰好 25 个 sample 记录，每个记录按当前闭合 record + compact envelope 字段最大值估算完整 SAMPLE 信封 842 字节；运行时仍逐包断言不超过 1000 字节。候选材料最大 8192 字节，以 512 字节块最多 16 块。单 trial 只允许一个证据集和一个候选下载 transfer；服务端总缓存不超过 40960 字节。超限返回有界拒绝。
- 分离三种状态时限，禁止共用含糊的 `transfer TTL`。按A=9、普通RTO=250ms：evidence upload从BEGIN经25个SAMPLE到COMMIT的下界为60,750ms，含1,000-ms guard，`evidenceTransferTtlMs`候选至少62,000ms；candidate download从GET、16个CHUNK/ACK到RECEIVED的下界为40,500ms，含guard，`candidateTransferTtlMs`候选至少42,000ms（该TTL从GET被接受时起算）。候选blueprint/trial状态从服务端接受COMMIT起必须持续至B0_TRIAL_FINISH：COMMIT/RESULT 2,250ms、GET/chunk/RECEIVED 40,500ms、25-ms lifecycle send window后的Post-Expiry server decision age upper按毫秒向上取整11,747ms、FINISH 2,250ms和1,000-ms guard，合计57,747ms；建议`candidateStateRetentionMs=60,000`并于FINISH完成时正常关闭。RTO、双端anchor差、发送窗或post-expiry目标年龄改变时必须重算。原先12,000-ms TTL不成立。
- **捕获范围与 PCAP 门禁**：每条被测数据报必须是完整 UDP 数据报，IPv4 `MF=0` 且 fragment offset=`0`；任何首片/非首片、截断包或未知链路类型都使本次资格失败。capture filter 必须保留可能的非首 IPv4 fragment；只用 `udp port <test-port>` 不足，因为非首片不含 UDP 端口头。可选择在隔离接口抓取全部相关 IP 包，或采用经目标 tcpdump/libpcap 版本验证的“测试 UDP 包 + 所有相关 IP fragments”过滤器；用户态再按方向、端口和协议关联。`captured=received` 与 `dropped=0` 仅描述过滤器命中的包，不能证明被过滤掉的非首片不存在。Attempt 3 的独立归档核验见`outputs/rdinp-v3b0-attempt3-pcap-fragment-archive-audit-v2-20260923.json`。
- 数据传输使用 stop-and-wait：同一时刻只允许一个未确认的 sample 或 certificate chunk。该约束避免在并发流水下，一个逻辑块可能被反复丢弃但被其他已交付数据报隔开的饥饿轨迹；在每方向 B=2 的连续丢失假设下，每个逻辑往返可直接使用 A=(B+1)^2=9 的已冻结证明。吞吐代价计入截止时间预算。

## 4. 接收状态机与幂等规则

| 当前状态 | 输入 | 条件/动作 | 下一状态 |
|---|---|---|---|
| EMPTY | BEGIN | 身份有效、sampleCount=25、aggregate digest 和字节数在限额内；创建有界证据状态 | RECEIVING_EVIDENCE |
| RECEIVING_EVIDENCE | 相同 BEGIN 重放 | 声明摘要和尺寸相同；返回同一 BEGIN_ACK | RECEIVING_EVIDENCE |
| RECEIVING_EVIDENCE | FINALIZE_SAMPLE | sequence 范围有效、样本摘要正确；首次写入并确认 | RECEIVING_EVIDENCE |
| RECEIVING_EVIDENCE | 相同 sequence、相同摘要/内容重放 | 不重复占用内存，返回同一 SAMPLE_ACK | RECEIVING_EVIDENCE |
| RECEIVING_EVIDENCE | 相同 sequence、不同摘要/内容 | 记录冲突并拒绝整个证据集 | REJECTED |
| RECEIVING_EVIDENCE | COMMIT | 缺样本、摘要或语义校验失败；返回有界拒绝码 | REJECTED |
| RECEIVING_EVIDENCE | COMMIT | 全部块齐全、总摘要和语义均通过；生成并缓存 candidate 与下载 transfer 描述符 | SENDING_CANDIDATE |
| SENDING_CANDIDATE | 相同 COMMIT 重放 | 返回完全相同的 RESULT 描述符，不重复签发候选 | SENDING_CANDIDATE |
| SENDING_CANDIDATE | CANDIDATE_GET / CHUNK_ACK | 按序 stop-and-wait 发送无有效期候选材料块；重复 GET/ACK 幂等 | SENDING_CANDIDATE |
| SENDING_CANDIDATE | CANDIDATE_RECEIVED | 候选材料摘要与服务器缓存一致 | CANDIDATE_PREPARED |
| CANDIDATE_PREPARED | 相同 CANDIDATE_RECEIVED 重放 | 返回完全相同的 ACK | CANDIDATE_PREPARED |
| CANDIDATE_PREPARED | CANDIDATE_ACTIVATE | 身份/摘要匹配；固定客户端原始锚点与首次服务器接收锚点；产生唯一候选证书摘要 | CERTIFICATE_ISSUED |
| CERTIFICATE_ISSUED | 相同 CANDIDATE_ACTIVATE 重放 | 返回已缓存的完全相同锚点和证书摘要 | CERTIFICATE_ISSUED |
| 任意客户端逻辑操作 | 固定 operationDeadlineMono 到期 | 停止重传，写入本机 `DEADLINE_EXCEEDED`；若远端终态未确认，再写 run-level `PEER_OUTCOME_UNCONFIRMED`，不得伪称远端已终止 | 本地操作终态 |
| 任意服务端 transfer/trial 状态 | 对应 server-side retention TTL 到期 | 回收有界状态并记录预注册的过期原因；不得由重放刷新 TTL | EXPIRED |

传输状态的终态为 CANDIDATE_PREPARED、REJECTED 或 EXPIRED；证书状态另有 CERTIFICATE_ISSUED 与 CERTIFICATE_EXPIRED。对相同身份的重放不得改变既有状态或重签不同证书；跨身份重放不得命中缓存。缺块、摘要错误、schema 错误、nonce/boot 绑定失败、尺寸超限和 deadline 超时均使用冻结的 reason 枚举，不能返回未结构化异常。

accepted ACK/RESULT 必须携带 `reason="NONE"`；拒绝结果必须携带一个具体错误 reason，禁止空串、null 或未枚举值。建议 reason 枚举：NONE、INVALID_IDENTITY、TRANSFER_COLLISION、TRANSFER_ID_MISMATCH、SIZE_LIMIT、CHUNK_COUNT_LIMIT、CHUNK_INDEX_RANGE、CHUNK_DIGEST_MISMATCH、CHUNK_CONTENT_CONFLICT、MISSING_CHUNKS、EVIDENCE_DIGEST_MISMATCH、INVALID_UTF8、INVALID_MESSAGE_SCHEMA、INVALID_EVIDENCE_SCHEMA、MESSAGE_ATTEMPT_INVALID、RESPONSE_ATTEMPT_MISMATCH、SAMPLE_SET_MISMATCH、SAMPLE_SEQUENCE_MISMATCH、CLOCK_MONOTONIC_ORDER_INVALID、SAMPLE_OFFSET_INTERVAL_EMPTY、NEGATIVE_ISSUE_AGE、WALL_MONOTONIC_DIVERGENCE_EXCEEDED、AGGREGATE_OFFSET_INTERSECTION_EMPTY、PROFILE_OFFSET_BOUND_EXCEEDED、EXPIRY_OFFSET_BOUND_EXCEEDED、INSUFFICIENT_REMAINING_VALIDITY、NONCE_BINDING_FAILED、BOOT_BINDING_FAILED、CANDIDATE_NOT_PREPARED、ACTIVATION_IDENTITY_COLLISION、ACTIVATION_TIME_BINDING_FAILED、ACTIVATION_FRESHNESS_EXCEEDED、CANDIDATE_DIGEST_MISMATCH、OBSERVATION_WINDOW_MISSED、DEADLINE_EXCEEDED、TRANSFER_EXPIRED、CANDIDATE_STATE_EXPIRED、TRIAL_STATE_EXPIRED。

`PROBE_ATTEMPT_CONTENT_COLLISION` 当前**不在**上述生产候选 reason 枚举中。若需求负责人确认由现有 `B0_TRIAL_FINISH_ACK` 返回 collision-latched 终态，可在该共享 rejection enum 中增补该值；对应非生产、未冻结的单消息 ACK Schema 候选位于`outputs/rdinp-v3b0-clock-qualification-v3-trial-finish-collision-ack-candidate.schema.json`，16项本地检查（含 Draft 2020-12 schema 自身验证）见`outputs/rdinp-v3b0-clock-qualification-v3-collision-candidate-schema-check-v4-20260923.json`。最新交错参考模型 v5 为8/8通过：除冲突终态及重复 FINISH 只重绑定`responseToAttempt`外，还拒绝0、10、负数、布尔、浮点、字符串和null等非法`messageAttempt`，并检查这些输入不会消耗终态；见`outputs/rdinp-v3b0-clock-qualification-v3-probe-finish-interleaving-check-v5-20260923.json`。此注释不是 wire contract 变更；若选择立即通知方案，则应改选独立`B0_PROBE_REJECT`路径并重新审查 attempt/deadline 预算。

## 5. 重试和确定性终止契约

### 5.1 单个逻辑操作的尝试、确认与绝对截止时间（候选规范）

#### 计时profile的端点类型（候选 v2，D11 未决）

机器可读profile分别登记`protocolCompletionEndpoint`与`timingClaimEndpoint`，不得把无类型的`completionMonoNs`或单一`Rmax`同时解释为语义校验和终态锁存。`SEMANTIC_DECISION`对应`semanticDecisionMonoNs`；`TERMINAL_LATCH`对应同一发起端单调时钟域中、在线性化锁临界区采样的`terminalLatchMonoNs`。若选L2且只登记`R_semantic`，还必须登记`Q_latch`（语义决策至锁存的额外上界），并以`R_completion=R_semantic+Q_latch`检验严格A=9门`(A−1)×D+R_completion<RTO`；不得将缺失的`Q_latch`按0处理。若两个profile端点不同，协议完成gate与timing-claim gate须并列报告，不能由前者或后者替代。D11仍未决时将`protocolCompletionEndpoint`设为`UNRESOLVED_D11`并阻止协议完成时序门；候选Schema/profile、校验器和边界测试位于`outputs/rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-v2.schema.json`、`outputs/rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json`、`outputs/validate_rdinp_v3b0_endpoint_typed_timing_profile.py`及`outputs/test_rdinp_v3b0_endpoint_typed_timing_profile.py`。它们是本地合成候选，不选择D11，不构成运行时上界或host qualification。

本节含已形成的候选不变量，也含尚未裁决的 D11 分支；除标记为已冻结的局部格式约束外，不得将本节直接视为 V3 wire-semantic freeze。特别是 RTO 到期后旧 attempt 是否仍可胜出、deadline/`Rmax` 终点、FINISH 状态读取与终态 latch 的原子顺序必须在研究负责人选择后再同步进生产 Schema、reference model、实现与正式计划。审阅矩阵见 `outputs/rdinp-v3b0-d11-review-matrix-v1-20260924.md`。

- **逻辑操作键**：每类消息必须定义键，不要求所有类型都有 transferId。challenge start 使用 `studyRunId + attemptOrdinal + trialId + probeId + challengeRequestId`；challenge 建立后的 trial operation 使用 `studyRunId + attemptOrdinal + trialId + probeId + challengeNonce + operationType + logicalItemId`；证据/候选数据再追加相应 `transferId`。matrix-finish 使用 `studyRunId + attemptOrdinal + planSha256`，不伪造 trialId/probeId。PROBE 每个 sequence 的每个 `messageAttempt` 是独立采时条目，键追加 sequence+messageAttempt。键相同而该键规定的不变字段/内容摘要不同，立即 fail closed；不得另开缓存项。
- **尝试字段**：一般逻辑操作的发送端从 `messageAttempt=1` 连续递增，最大值 `A=9`；普通控制/上传/下载重试沿用相同逻辑键及不变语义数据，只改变该消息 Schema 指定的 attempt 字段。具体字段必须按消息类型从闭合 Schema 解析，不能单凭方向推断。候选全表及其来源摘要见 `outputs/rdinp-v3b0-message-attempt-reference-map-v1-20260924.json`；该映射尚未冻结，也未证明运行时实现遵循它。通常请求发送使用 `messageAttempt`，ACK/RESULT 使用 `responseToAttempt`；重要例外是 server-to-client 的 `B0_TRANSFER_CHUNK`，其 Schema 中仍是 `messageAttempt`，客户端 `B0_TRANSFER_CHUNK_ACK` 则以 `responseToAttempt` 确认对应块尝试。PROBE 是明确例外：每个新的 `messageAttempt` 代表一次新的采时发送，必须采新的 client wall/monotonic send anchors；成功样本 `attempt` 等于该 messageAttempt。相同 PROBE messageAttempt 的网络重复则必须逐字节相同并命中原 server 时间戳缓存。ACK/RESULT 的 `responseToAttempt` 必须指向接收端确实观察到的该消息家族发送尝试；大于发送端已实际发出的最大 attempt 的 ACK 无效。
- **计时起点与 D11 attempt 生命周期**：每台主机只使用自己的 monotonic clock。`operationStartMono` 是首个 UDP `sendto` 成功返回后的本机时间；每次 attempt 的 RTO 从该次 `sendto` 成功返回时起算。候选 RTO 表为 ordinary=250 ms、activation/lifecycle=80 ms，均未冻结。RTO 是请求端观察的完整 request/data→matching ACK 往返上限，不是单向链路延迟上限。RTO 到期触发下一 attempt 的资格与旧 attempt 是否退役是两个分开的语义：D11-A 保留所有已发送 attempt 至固定 operation deadline；D11-B 在 RTO 时退役该 attempt。`min(sendtoReturnMono + RTO, operationDeadlineMono)` 是独立时序资格 cutoff；相等/越界记 timing-claim violation，但在 A/B 未决定前不能把它自动等同于 wire-level rejection。边界事件均使用本机 monotonic 计时和预注册的严格比较，不以 socket/logger 处理顺序替代。
- **执行调度边界（候选，未冻结）**：生命周期 `J=25 ms` 仅是从预定target到首个 `sendto` 成功返回后operation-start的候选窗口，不是OS/运行时WCET或调度上界。首发年龄窗、每attempt RTO、固定operation deadline、服务端决策年龄和客户端完成年龄必须分别记录；本机进程若被暂停到无法按固定deadline继续，应在恢复时将该trial标为 `LOCAL_SCHEDULER_OVERRUN`/窗口失败，不得延长RTO、deadline或事后放宽 `J`。这保证的是“观察到违例则资格失败”的fail-closed语义，不保证普通操作系统进程能在任意有限墙钟时间内被调度或退出。out-of-band host-run evidence schema 现为本机终态分类提供候选 `LOCAL_SCHEDULER_OVERRUN`、`OBSERVATION_WINDOW_MISSED` 与 `CLIENT_VALIDATION_FAILED` 失败码；它们只标记资格/runner失败，不是新的UDP reason。10/10合成 Draft 2020-12 + 语义交叉用例通过，但不构成端点或运行时证据。Day55 localhost实测为176/176安全、168/176精确结局，发送回调最大观测46.515ms、最终守卫分发最大观测76.850ms，计时门禁仍为 `BLOCKED_LOCAL_SCHEDULER_BOUND`；这些数据不是跨主机或V3-B0上界，不得直接充作 `J`/RTO预算。当前V3-B0 MID arithmetic在额外单次年龄reserve为54.820017ms处到达8s admission线，再多1ns失败；只有另有目标host可辩护的运行时界及证据来源、并在预注册中纳入相应reserve，才可作确定性时序主张。详细复算见`outputs/rdinp-v3b0-day55-scheduler-sensitivity-audit.md`、`outputs/rdinp-v3b0-clock-qualification-v3-host-evidence-schema-semantic-crosscheck-v4-20260923.json`及当前候选逐attempt语义检查`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v8-20260923.json`。
- **固定 deadline 与逐 attempt 预算（完成端点待 D11 冻结）**：`operationDeadlineMono = operationStartMono + A×RTO`，在首发时一次计算，重传、重复到达或收到部分数据都不得滑动/延长。每个 attempt 的独立资格 cutoff 候选为`min(sendtoReturnMono + RTO, operationDeadlineMono)`；协议是否在该 cutoff 使 attempt 失效由 D11-A/B 决定，不能把两种语义混为一条规则。A=9 的合法最坏路径中，第9次 attempt 只需有界成功往返余量`Rmax`，其 per-attempt RTO cutoff 可以晚于固定 operation deadline，此时全局 deadline 优先。首发后，operation-start 至 operation deadline 的预算须严格大于`(A−1)×(RTO+D)+Rmax`；第`j`次 attempt 的 sendto 成功返回后，剩余预算须严格大于`(A−j)×(RTO+D)+Rmax`；超时后准备重发第`j`次时，预算还须覆盖本次有界调度/发送延迟`D`，即严格大于`D+(A−j)×(RTO+D)+Rmax`。但`Rmax`必须绑定已选定的完成观测点：semantic decision 与 terminal latch 两个候选值应先同时记录，D11 未决定前不能据单一端点宣称 qualification PASS。不满足已冻结预算就停止重发并锁存本地`DEADLINE_EXCEEDED`，不得延长 deadline 或把调度迟延记成网络丢包。
- **重试调度与成功RTT联合门禁**：有界丢包证明只计message attempt，不自行证明超时回调能按计划发出全部attempt。B=2最坏`LLDLLDLLD`轨迹在成功attempt 9前需要8次timeout→retry调度；令`D`为从前一 attempt 的 RTO 到期点至下一次`sendto`成功返回的本机单调时钟上界（含唤醒、回调、用户态处理和 sendto 调用），令`Rmax`为从一次`sendto`成功返回到客户端接受匹配成功响应的完整单调时钟上界，则最坏完成时间为`8×(RTO+D)+Rmax`。它须严格小于固定`9×RTO` deadline，即`8×D+Rmax < RTO`（不是`9×RTO`）；等价于八次重试调度总迟延`8×D`严格小于响应余量`RTO−Rmax`。现有`Rmax < RTO`但没有正slack时，不能推得任何正`D`仍可保证deadline。证据中的每个重试调度延迟可由相邻 `sendtoReturnMonoNs` 重建：`D_i = sendtoReturn_i − (sendtoReturn_{i−1}+RTO)`；成功往返观测可由`completionMonoNs − sendtoReturnMonoNs[matchedResponseToAttempt]`得到。逐次实测最大值仅是该run的观测，不是平台上界；正式profile仍须注册`maxRetryDispatchLagNs`、`maxSuccessfulResponseLatencyNs`及来源，并逐attempt核验上述预算规则，或明确把A=9限定为抽象loss-word结果。若增加operation deadline reserve，须同步加到freshness/TTL/trial/matrix预算中。整数敏感性与逐attempt剩余预算复算见`outputs/rdinp-v3b0-clock-qualification-v3-retry-dispatch-slack-check-v3-20260923.json`；组合后的完整loss-word/ACK身份枚举见`outputs/rdinp-v3b0-clock-qualification-v3-timed-loss-composition-note-20260923.md`和`outputs/rdinp-v3b0-clock-qualification-v3-timed-loss-composition-v1-20260923.json`。Hash-bound时序证据契约由候选profile `outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json`和跨记录检查v9 `outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v9-20260923.json`承载；示例`D=100 μs, Rmax=70 ms`使全部A=9映射数学上提前9.2 ms完成，但它只是合成profile，不是runtime界或冻结profile。
- **时序 profile 资格类别（候选，未冻结）**：`SYNTHETIC_ONLY` 只可用于本地夹具；`OBSERVED_HOST_PROFILE` 只能支持显式限定操作系统、硬件、负载、路径与操作类别的条件/统计运行域结论，有限样本最大值不是硬 WCET；`EXTERNAL_PLATFORM_BOUND` 还需审查适用的可执行平台/调度合同。统计 profile 必须绑定冻结计划、原始计时账本摘要、独立抽样单位、n、违反数、置信上界和运行域；当前 profile Schema 尚未编码这些资格材料。报告信封已有非生产候选 Schema `outputs/rdinp-v3b0-timing-qualification-report-candidate.schema.json`。后续 v8 synthetic checker 对结构、语义和合成精确区间复算通过16/16（`outputs/rdinp-v3b0-clock-qualification-v3-timing-report-schema-check-v8-20260924.json`），但仍不解析真实主机证据、不审查外部硬界或接受主机资格。因此不得仅改 profile/report 标签或状态来解除主机资格阻塞。样本统计方案见`outputs/rdinp-v3b0-clock-qualification-v3-runtime-timing-statistical-plan-v1-20260923.md`。
- **触发重试**：若到该 attempt 的 RTO 截止点仍未收到身份、摘要、状态和 `responseToAttempt` 均匹配的 ACK/RESULT，且尚有 attempt 与绝对 deadline 预算，则发送下一个 attempt。对 PROBE，下一个 attempt 还必须生成新的 client send anchors；其他消息按原语义数据重发。relay 计划注入次数单独计数；timeout 与重发是运行观察，不得回写计划丢包计数。该规则表示“可启动下一 attempt”，不单独决定旧 attempt 仍否有资格胜出。
- **迟到与重复响应（D11 OPEN）**：完成操作前，ACK 必须关联真实已发送 attempt、身份与请求摘要匹配，并通过本地 semantic validation。候选 A 允许任一已发送 attempt 的有效响应在绝对 operation deadline 前竞争；候选 B 拒绝其 RTO 已到期的 attempt。操作成功究竟在线性化的 semantic decision（L1）还是唯一 atomic terminal latch（L2）时发生，以及 deadline/`Rmax` 使用哪一个时点，均尚未裁决。无论选项如何，最终必须只有一个 terminal winner；同 operation 的后续同键同结果 ACK 只记 duplicate evidence，不重复应用状态转移；终态后的迟到或冲突包不得改写终态，矛盾证据须使资格记录失败。必须分别记录`receiveMonoNs`、`semanticDecisionMonoNs`和候选`terminalLatchMonoNs`，不能用 packet arrival 或 logger 追加时刻代替未选定的线性化事件。
- **服务端幂等与 PROBE/FINISH 可见性**：服务端首见逻辑键时原子地缓存不可变的语义结果。普通重复请求内容一致则返回同一结果，并把本次收到的 `messageAttempt` 填入 `responseToAttempt`；PROBE 的 key 含 sequence+messageAttempt，同一尝试且请求摘要相同返回同一对 server timestamps，内容不同 fail closed；新的 messageAttempt 创建新的采时条目。对已确认 PROBE，样本/幂等结果候选要求先持久化提交、再发送成功响应；FINISH 必须从同一线性一致权威状态读取完整样本集，或通过显式提交版本/水位在固定 deadline 内等待可见，超时 fail closed。FINISH 完整性快照与终态 latch 的线性化次序仍待 D11 决定；必须原子/可串行化，或将 read-snapshot 结果不可变地锁存。不能以 eventual-consistency 读到的样本数量证明已确认集合完整。对应双 PROBE 有限交错证据见`outputs/rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json`；其交错计数不是概率或端点证据。服务端不创建第二份资源、不重签不同候选、不重复应用状态转移。对 CHUNK，服务端是发送端、客户端 ACK 是接收确认；服务端按块独立计 `messageAttempt`，相同块摘要不变。
- **LIFECYCLE 的幂等键**：`studyRunId + attemptOrdinal + trialId + probeId + challengeNonce + observationId` 标识一个预注册观察；该观察只有一个随机 `observationRequestId`。客户端在第一次发送前固定 `clientNowWallNs/clientNowMonotonicNs`，所有 messageAttempt 都重用同一对锚点和其余语义字段。服务器第一次接受时只计算一次并缓存决策 anchors/flags/code；同一请求 ID与语义字段的重传返回相同决策和原 server anchors，只把 `responseToAttempt` 设置为当前实际收到的 attempt。相同 request ID 携带不同语义字段、或同一 observationId 以第二个 request ID 再评估，均 fail closed，且不增加 lifecycle evaluation 计数。ACK `accepted=true` 代表评估已记录，逻辑接受/拒绝由重新计算的 decision flags 决定。
- **TRIAL/MATRIX FINISH 幂等键**：TRIAL_FINISH 绑定 trial identity、candidateCertificateSha256 和精确有序的4个 observation ID；MATRIX_FINISH 绑定 run/attempt、两个 plan hash 和精确有序的3个 trial ID。每个操作在首发前生成一个唯一完成 request ID，重试只增加 messageAttempt、不改变其余字段。首个完成请求原子缓存终态和有界计数；同语义重放返回相同语义 ACK 与 counts、仅更新 `responseToAttempt`；request ID重用且内容变化、或已有终态后请求不同集合，fail closed。`B0_MATRIX_FINISH_ACK.accepted` 只证明服务器协议状态中的3个trial完成条件，不替代本机 tcpdump/namespace/子进程退出证据；host-success 只能由本地 runner 在验证所有清理后生成。
- **尝试成功模型**：只有一个方向中的每个逻辑发送流最多连续丢 `B=2` 个数据报，另一方向相同；若送达且处理有效，匹配响应须在该 attempt 的 RTO 内返回。只在同一逻辑操作内 stop-and-wait 时，`A=(B+1)^2=9` 的包丢失证明可直接应用。它不涵盖进程崩溃、无线节点切换、任意延迟、超出连续丢失界、排队饥饿或无界 OS 调度；超出任一前提时结论为 fail-closed，不得声称确定性网络保证。
- **终态一致性边界**：在 B 与 RTO 前提成立时，语义拒绝必须由收到拒绝的一方记录同一 operation key/reason；服务端重复请求返回同一拒绝，客户端确认后双方记录相同语义终态。若通信假设已失效且 `DEADLINE_EXCEEDED` 前无法交换并确认终止消息，各端只能保证本机有界退出和服务器状态 TTL 有界回收；本地记录 `PEER_OUTCOME_UNCONFIRMED`，不得声称双方达成一致拒绝。若研究主张要求“任意网络故障下全局共同终态”，该主张在异步分区下不可由单向超时保证，需缩窄假设或另立可达性/共识机制。
- **有界状态回收**：服务器状态以首个接受消息的服务器本机 monotonic 时间启动 TTL；重放不能刷新 TTL。证据上传、候选下载及 candidate/trial 状态使用独立 TTL；清理器到期前不得释放活动状态，到期后必须返回 `TRANSFER_EXPIRED` / `CANDIDATE_STATE_EXPIRED` / `TRIAL_STATE_EXPIRED` 中预定原因，不能恢复或隐式重建。

#### 消息发送责任分工

| 操作 | 发送端及重试者 | 逻辑键的 item | 完成确认 |
|---|---|---|---|
| START、PROBE、FINALIZE_BEGIN、SAMPLE、COMMIT、CANDIDATE_GET、CANDIDATE_RECEIVED、ACTIVATE、LIFECYCLE、TRIAL_FINISH、MATRIX_FINISH | client | 固定 operation ID / sequence / observation ID / run-plan identity | server ACK/RESULT，回显 responseToAttempt |
| candidate CHUNK | server | transferId + chunkIndex | client CHUNK_ACK，回显 responseToAttempt |
| 每个 host shutdown/capture wait | local runner | runId + process role/PID | 本机 wait/exit status；不走 UDP 重试 | 

`CANDIDATE_GET_ACK` 是 GET 的确认；只有它通过后服务器才开始当前未确认 CHUNK。客户端验证每块后返回 CHUNK_ACK；丢 ACK 时服务器重送相同块并递增该块的 `messageAttempt`。重复 GET 只恢复当前下载游标，不创建第二个候选 transfer。该分工令当前 TTL 计数 `GET + 16×(CHUNK/ACK) + RECEIVED` 有明确定义。

以上只是可实现、可审计的候选契约；RTO、attempt deadline guard、各消息故障注入范围及操作 ID 仍须进入新 Schema、有限状态模型和预注册后才能冻结。统计时序声明应按当前24类UDP消息形成的12个逻辑请求/响应家族计数（11个client发起、1个server发起CHUNK）；联合(D,Rmax)基线为M=12，分别声明为M=24。逐家族目录见`outputs/rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json`；该目录仅核对类型覆盖，不是资格结果。

V2 的 maxAttemptsPerRoundTrip=9 是既有 probe 交换模型中的参数，不能未经证明直接视为分块 BEGIN/CHUNK/ACK/COMMIT 整个子协议的重试证明。

对 Attempt 2 失败归档的只读复核进一步确认：C3 实际客户端 probe 发送数为 34；序列 9 成功于 attempt 2，目标序列 13 成功于 attempt 9。冻结计划预期 24 个非目标样本各发 1 次，加目标序列 9 次，共 33 次。也就是说，额外 1 次来自非目标序列 9 的一次合法重传候选，并非目标序列超过 9 次。V2 服务器按固定总发送数拒绝了该 trial；这暴露的是 oracle 将合法有界重传和计划注入次数混为一谈，而不是证据允许事后把 V2 改判成功。

V3 预注册前必须对 probe 和 finalize 分别建模并冻结：

1. B 的含义（每方向最大连续丢失数，还是全链路总连续丢失数）。
2. 每类逻辑消息的超时起点、重试时钟、最大 attempt 数、总 phase deadline 和 matrix deadline；各主机只用本机 monotonic clock 判定截止时间。
3. 故障注入计划中的精确注入次数、方向和序号；这些计数与应用实际重传次数分别报告，不能互相代替。
4. 成功条件：每个逻辑操作最多一个语义成功结果；允许同一逻辑消息的重复到达，但重复内容必须逐字节/摘要一致且幂等。
5. 失败条件：超出冻结 attempt/deadline、内容冲突、跨层账本不一致或证据不全时，必须在本机 deadline 前进入唯一拒绝/终止态。

probe 层建议采用以下新 oracle：25 个 sequence 各恰好形成一个已接受样本；每个 sequence 的客户端 attempt 从 1 连续编号、不超过 9，且成功 attempt 必须有唯一匹配响应；指定 targetSequence 的成功 attempt 仍须精确等于场景目标；非目标 sequence 允许因 timeout 多发 attempt，但服务器/relay 必须按幂等身份处理，且每次 attempt、超时、响应均进入 hash-chained ledger。把 expectedClientProbeSends 从跨 trial 的固定总数改成由实际逐 sequence attempt 账本推导的观测量；fault injector 的计划丢弃次数和方向则继续精确门禁。若要把额外 attempt 判为在 B=2 模型内，需由冻结的有限状态模型证明，并报告实际 attempt 分布；不得只凭“总数未超过某值”接受。

另一个必须明示的预注册项是 **故障注入覆盖范围**。V2 relay 将 control traffic 排除在注入计划之外。V3 若继续沿用该划分，就只能声称 finalize 在本次实际路径上完成了跨主机互通，不能声称 finalize 的 BEGIN/CHUNK/COMMIT/ACK 已通过 B=2 注入丢包资格。若要声称完整 finalize 子协议满足 B=2，则必须让新 relay 按冻结规则覆盖这些消息，并把窗口、重传、幂等、丢失 ACK 与重复 COMMIT 一并纳入 retry model 和证据 oracle。两个方案只能在运行前二选一并写入 manifest；不得运行后扩大资格声明。

运行验收不得只要求固定总发送次数，也不得在看到观测结果后扩大预算。建议对冻结的注入轨迹要求精确核对计划注入计数；对未注入的额外重传，按预先证明的上限验收并完整记录。若研究问题仍要求 exact attempt oracle，则预注册必须说明超时竞态如何被判定，并把可能出现的边界重传纳入合法轨迹集合。

## 6. 证据与资格验收门禁

正式结果只有同时满足以下条件才可报告为 V3-B0.1 qualification pass：

- 三端（client/server/relay）studyRunId、attemptOrdinal、planSha256、trialId 和 boot 身份匹配。
- 三个 trial 全部完成；每个 trial 的 25 个样本身份集合、多重集和生命周期观测符合冻结计划。
- 客户端、服务器和独立验证器对 25 个样本逐条重算完全相同的 request/response/sample 区间、wall-monotonic residual、发行年龄与 drift pad；所有样本 `L<=U`，且聚合 `max(lower_i)<=min(upper_i)`。任一实现间数值不同、整数溢出、非十进制时间戳或空交集均失败关闭。
- at-issue 与 at-expiry 的 `max(abs(L),abs(U))` 均满足 profile 上限；证书有效期、独立双端 monotonic issuance anchors 和 V3-B admission 的两端剩余有效期各自通过。不可用“客户端通过”替代服务器门禁，也不可跨主机相减 monotonic 时钟。
- 所有 UDP payload 长度不超过冻结上限；PCAP 无分片、截断、解析错误或未登记消息。
- PCAP 解析出的完整 payload 与 relay ingress/egress hash-chain 多重集逐条对应；不以集合投影隐藏重复包。
- fault-plan 与 relay 观测分离：验证器把计划多重集与原始 observed `PLANNED` relay event 逐行精确比较，同时以 `UNPLANNED` event 独立计数；不得从 `attemptOutcomes` 或 planned schedule 合成实际观测行。每个 relay event 保存 trial/operation/messageType/物理 direction、Schema-selected `attemptField`、原始 attempt 值、规范化 `attemptReference` 与 `faultClass`。observed event 还须独立匹配逐 attempt 数据/ACK 结果；缺行、重复、字段/方向/类型/attempt/class 不符均 fail closed，分母不缩减。候选映射与测试见 `outputs/rdinp-v3b0-message-attempt-reference-map-v1-20260924.json` 和 `outputs/test_rdinp_v3b0_message_attempt_reference_map.py`，但真实 relay ledger/PCAP 关联尚未实现。
- 实际 retries 在预先证明的预算内；deadline、fail-closed 和幂等门禁全部通过。
- 候选证书只被标记为 qualification candidate；验证器必须门禁客户端和服务器的实际本机 monotonic 观察年龄，而非只核对请求携带的 targetAgeMs。只有独立资格验证器基于完整服务器、客户端、relay 和 PCAP 证据生成资格报告后，才能解除 V3-B composition 的阻塞。

## 7. 目前仍需冻结的参数

下列值不能从 V2 结果自动继承，必须在新 manifest / preregistration 中定值：最大 UDP payload、最大证据字节数、chunk 原始字节数、最大 chunkCount、每类控制消息重试上限、各 phase deadline、transfer 缓存生命周期、B 的作用范围、允许的额外重传轨迹集合、正式 attempt 数和确认性选择规则。

特别是 chunk 原始字节数应由最坏合法信封的真实序列化长度反推，而不是先假定 480/600 等数字。冻结后将其写入 manifest、Schema 常量或测试向量，并以运行时发送前断言复核。

## 8. 实施顺序

1. 将本文与 V2 失败归档一起保留；不修改 V2 目录或证据。
2. 在新 V3 工作目录实现分块接口、状态机、缓存上限和双向账本事件。
3. 建立确定性有限状态 retry model，分别推导 probe、chunk、commit 和 finish 的合法轨迹与最坏 attempt/deadline。
4. 完成 schema、预检和 PCAP/relay 多重集门禁后，生成全新的冻结 manifest 与部署包。
5. 先做无正式数据的预检；通过后才由用户协调 Windows 与服务器运行一次新版本正式 attempt。
6. 任一正式 attempt 失败时原样归档；不得回写旧摘要或覆盖旧证据。

2026-09-23 本地 FINISH 检查：`verify_rdinp_v3b0_finish_semantics.py` 的 12 个 trial、9 个 matrix 语义 cases、12 个 Draft 2020-12 schema-instance cases 全部通过；隔离 SQLite reference store 的 close/reopen 与 commit-boundary 检查 8/8 通过。快照分别为 `rdinp-v3b0-clock-qualification-v3-finish-semantics-check-v2-20260923.json` 和 `rdinp-v3b0-clock-qualification-v3-finish-durable-replay-check-v1-20260923.json`。这些只支持草案状态机/事务规则的本地模型；生产服务端 cache/ledger、精确错误码映射、真实 SQLite recovery/power-loss 和端点 ACK 顺序仍未验证，不能据此启动或宣称资格实验完成。

2026-09-23 历史 oracle 复核：新脚本 `recompute_rdinp_v3b0_saved_lifecycle_oracle.py` 独立重算保存的 V2 样本年龄及偏移边界，不导入原 V2 oracle；12/12 保存决策字段与冻结计划相符，结果见 `rdinp-v3b0-clock-qualification-v3-independent-saved-oracle-check-v1-20260923.json`。这仅验证历史数据的一致性，不代替 V3 两端实现、ACK 对照或正式资格实验。

