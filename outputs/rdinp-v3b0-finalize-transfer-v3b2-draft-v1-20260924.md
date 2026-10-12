# RDINP V3-B0 finalize-transfer v3b2 — 候选协议草案

状态：离线研究候选；未冻结、未部署、未通过跨主机实测。它只规定 V3-B0 时钟资格结果的有界传输和终态化，不构成时钟正确性证明，也不等同于 6G 意图协商协议的最终规范。

本草案取代 v3b1 草案中“每个逻辑消息最多 9 次发送”的丢包保证解释。V3-B0 探测阶段原有的 `RTO=250 ms / maxAttempts=9` 不变；本草案只改变 finalize / certificate-transfer 控制阶段。

## 1. 条件故障模型与三副本规则

资格条件是：每个方向的登记 study-flow UDP 数据报流中，连续丢失数最多为 `B=2`。因此每个逻辑传输消息按序连续发送 `B+1=3` 个相同语义副本。副本使用 `copyOrdinal=1,2,3`；它是组内副本序号，不是等待超时后的第几轮重试。每个方向的 7 个合法长度 3 损失词为 `DDD, DDL, DLD, DLL, LDD, LDL, LLD`，每个词至少送达一个副本。

连续性是必要条件。25 个样本的请求必须按 `sampleIndex` 排列，每个样本的三个副本连续；服务器对每个首次接受的逻辑请求只产生一个三副本、连续的 ACK 组。不得把不同逻辑消息的副本交错发送。若损失界限只在每消息/每会话局部成立，而不是在所登记的方向数据报流上成立，则本证明不适用。

消息的语义摘要排除 `copyOrdinal`，但绑定协议版本、run/trial/probe/transfer 身份及完整业务字段。接收端按该摘要幂等：相同键和相同摘要只执行一次并复用缓存响应；相同 transfer 身份下同一个样本索引出现不同内容时，该 transfer 进入 `REJECTED`，不得覆盖既有样本。若 nonce 被另一个 transferId 重用，拒绝新的 BEGIN，但不得因此破坏 nonce 已绑定的原 transfer（避免冲突请求污染既有状态）。UDP 到达可重排；实现按稳定逻辑键重组，不以到达顺序代替样本序号。

ACK 的 `copyOrdinal` 是 ACK 组自身的副本序号；`causedByRequestCopyOrdinal` 标识触发首次处理的请求副本。一个 ACK 组的三个数据报必须连续，业务内容及 caused-by 字段相同。

## 2. 消息类型与接口

闭合 JSON Schema 位于 [b0-finalize-transfer-v3b2.schema.json](rdinp-v3b0-finalize-transfer-v3b2.schema.json)。十种消息为：

| 请求 | 响应 | 主要约束 |
|---|---|---|
| `B0_FINALIZE_BEGIN` | `B0_FINALIZE_BEGIN_ACK` | 固定 transfer 身份、nonce、client boot、25 个样本及 transcript 摘要；nonce 与摘要只绑定一个 transfer。 |
| `B0_FINALIZE_SAMPLE` | `B0_FINALIZE_SAMPLE_ACK` | 一条消息只带一个 1-based sampleIndex；25 个唯一索引，内容与索引冲突则拒绝。 |
| `B0_FINALIZE_COMMIT` | `B0_FINALIZE_COMMIT_ACK` | 仅在 25 个样本齐全、顺序重建摘要相同且既有语义 oracle 全通过时提交候选证书；否则返回有限 missing-index 列表或拒绝码，不得签发。 |
| `B0_CERTIFICATE_GET` | `B0_CERTIFICATE_CHUNK` | 一个请求一个块。客户端收齐后校验连续索引、长度、摘要、canonical JSON 和原有证书 Schema。 |
| `B0_FINALIZE_ABORT` | `B0_FINALIZE_ABORT_ACK` | 客户端在失败阶段请求终态化；OPEN 转为 ABORTED。已提交返回 `COMMITTED_TOO_LATE`，不得谎报撤销成功。 |

共同身份键为 `(protocol, version, studyRunId, trialId, probeId, transferId)`。`studyRunId`、`trialId`、`probeId` 仅允许 ASCII `[A-Za-z0-9._:-]`，长度上限依次为 40、32、32 字符；`transferId` 是持久化的 128-bit 随机标识。所有 wire object `additionalProperties=false`，所有发送前 canonical JSON 最终字节数必须 `<=1000`；超限即本地拒发并终止，禁止依赖 IP 分片。Schema 之外仍须校验实际序列化长度。成功 Commit ACK 的 `certificateId` 确定性定义为 `sha256:` + 小写 `certificateSha256`，避免另一套非确定性证书身份。

证书上限为 65,536 canonical bytes。以 384 raw bytes 为块长，最多 171 块，base64 字段最多 512 字符；实际每条响应仍受 1,000-byte 整包上限约束。精确 canonical 最大向量以单独的 wire-vector ledger 生成和测试，不能由字符数估算代替。

`B0_CERTIFICATE_CHUNK` 成功体必须包含 `certificateSha256`, `chunkIndex`, `chunkCount`, `chunkDataBase64`；失败体包含请求绑定的 `certificateSha256`, `chunkIndex`, `errorCode`，且不得出现块数据/数量字段。状态机内部的 `state`、`accepted`、`reasonCode` 等 orchestration 字段不直接上网；发送前由字段白名单构造闭合 wire response envelope，并按 Schema 验证。

`SAMPLE_ACK` 的 `accepted=true` 只允许 `ACCEPTED`/`IDENTICAL_REPLAY`，拒绝状态只允许四种错误码；`ABORT_ACK` 的拒绝码与 `terminalState` 一一绑定（例如 `COMMITTED_TOO_LATE -> COMMITTED`），避免只通过字段枚举、却表达互相矛盾的终态。

## 3. 状态机与终态含义

```text
NONE --valid BEGIN--> OPEN
OPEN --new/identical SAMPLE--> OPEN
OPEN --valid COMMIT with all 25 samples--> COMMITTED
OPEN --client ABORT--> ABORTED
OPEN --same-transfer sample/content/semantic collision--> REJECTED
OPEN --fixed server-local lease expires--> EXPIRED
COMMITTED --duplicate COMMIT/GET--> COMMITTED (same cached certificate/chunk)
COMMITTED --ABORT--> COMMITTED_TOO_LATE (never claim ABORTED)
ABORTED/REJECTED/EXPIRED --replay--> same terminal state and cached reply
```

服务端每个 host session 最多保存 15 个 transfer，同一时刻最多一个 OPEN transfer；每个最多 25 项样本、最多 65,536 字节证书及有限幂等响应。transfer lease 从首次接受 BEGIN 起固定为 5 s，重复 BEGIN 或其他重放不得延长；session 固定上限 360 s。nonce 被不同 transfer 复用时只拒绝新 BEGIN，不得污染原 transfer。非 OPEN 状态不重新运行语义检查。冲突与不完整 commit 不得生成证书。

客户端结果区分 `COMMITTED`、`REJECTED`、`ABORTED` 与 `ABORT_UNCONFIRMED`。最后一种表示客户端的确定性本地失败已发生，但没有观测到服务器 abort ACK；除非随后获得带身份绑定的权威终态记录，否则不得宣称双方一致终止。候选模型要求 abort 使用三副本请求及三副本 ACK，并预留独立终态化窗口；进程崩溃、主机重启或 lease 丢失不受 UDP 损失证明覆盖，必须由 boot-id 变化检测和有限 lease fail closed。

## 4. 截止时间与资源预算（条件候选）

每个 finalize transfer 分四个固定 phase：BEGIN（1 个逻辑请求/响应）、SAMPLE_BATCH（25 个逻辑样本/ACK）、COMMIT（1 对）、CERTIFICATE_GET（7 对）。每个 phase 固定截止时间 800 ms，不通过不断重置相对 timeout 延长期限。transfer lease 从 BEGIN 起固定 5 s；transfer 正常 phase 总额度为 3.2 s，额外保留 0.8 s 做 abort，并留 1.0 s 余量。全 trial 的探测模型保持现状；工作预算 18.2 s、最迟终态 19.0 s。候选预注册采用 5 个场景 × 3 次重复，共 15 个 trial；15 × 19 s = 285 s，matrix deadline 候选为 300 s（留 15 s 收尾余量），服务器会话上限候选为 360 s。

多逻辑操作 phase 必须是有界批处理流水模式，不是逐条 stop-and-wait：客户端按 sampleIndex 1..25 顺序发出所有 SAMPLE 三副本组（每组 copies1/2/3连续、不跨组交错），同时接收/收集各样本 ACK；CERTIFICATE_GET 在 COMMIT_ACK 给出 chunkCount 后按 chunkIndex 升序发出全部 GET 组并收齐响应。服务器对首次接受的逻辑请求只生成一个 ACK 三副本连续组；客户端按身份/索引去重。每个 phase 使用同一个不可延长的绝对 deadline；未在 deadline 前收齐唯一响应则失败进入终态化流程。时延模型只对整个批次计一次 request/response 路径遍历，不能实现为每条逻辑操作等待一个 RTT。若实际实现是 stop-and-wait，本节 800ms 上界无效，必须重新设计预算。

离线模型采用这些尚未验证的前提：每方向单程延时 `<=100 ms`；服务端批处理 WCET `<=100 ms`；客户端调度/验证/账本 WCET `<=100 ms`；客户端上行服务率 `>=25 Mbit/s`；服务端下行服务率 `>=10 Mbit/s`；有效 PMTU `>=1,048 bytes`。v3b2 canonical 最大向量按统一序列化规则实际生成并通过闭合 JSON Schema 校验；10 类消息最大长度依次记录在 wire-vector ledger，最大包为 certificate chunk 1,000 B。由该账本重算的条件 phase 上界为 BEGIN 401.85376 ms、SAMPLE_BATCH 451.336 ms、COMMIT 402.35728 ms、CERTIFICATE_GET 420.7312 ms，均小于 800 ms。四个上界仍依赖上述延迟、吞吐和端点 WCET 假设，不是目标主机已实测成立或 WCET 证明。

三副本成功 transfer 的 schema 最大向量上限为 204 个 UDP 数据报/试验：请求 80,811 B、响应 56,169 B，应用层共 136,980 B；按每包 48 B 的 IP+UDP 头计共 146,772 B。L2、隧道、排队及无线接入开销不在此数内。独立 ABORT 最多再用 6 个数据报、2,946 application bytes；这些是从候选 schema 的最大 canonical 向量推导的本地上界，不替代发送侧 size gate 或实际运行字节账本。

旧 attempt3 最慢观测试验为 12.5234575 s。将四个 800 ms phase 和 800 ms abort reserve 叠加得到 16.5234575 s 的保守候选投影，距 18.2 s 工作预算尚有 1.6765425 s。此投影不是 WCET 证明：该三次旧观测样本量小，而且真实传输新增操作尚未在目标主机运行。

## 5. 明确排除的结论

- 不声称可靠 UDP 一般保证；可证性只覆盖“方向数据报流连续丢包界 B=2 + 副本连续 + 单程 delay/服务率/端点 WCET 均满足候选前提”的联合模型。
- 不声称低时延、抖动、时钟同步精度或硬实时；800 ms 是协议 phase deadline，不是实测服务质量。
- 不声称完成 V3-B0 资格报告、V3-B 组合或 6G 网络内的无线承载验证。
- 不运行旧 attempt3 的正式实验，不覆盖其失败归档；后续运行须新版本、新空数据目录、冻结 plan/build hash，并由 Windows 与服务器操作员按同一 attempt ID 协同。

## 6. 进入新主机试验前的门槛

1. 将本 Schema 与 reference state machine 在服务器 Python 与 Windows 正式客户端 JSON runtime 上做一致性向量测试；测所有最大 ID/边界字段 canonical 序列化均 `<=1,000` B。
2. 对重排、重复、丢失副本、跨组边界、nonce 重放、同键异内容、缺失索引、摘要冲突、证书缺块/重复/乱序和 ABORT 与 COMMIT 竞态做有限模型与 mutation tests。
3. 将全局 B=2 的定义落到故障注入点/抓包点，并实测当前 Windows/服务器路径 PMTU、端点吞吐和 WCET；若任一前提测不到或不满足，先调整 profile，再重算所有 deadline/资源账本。
4. 冻结唯一 package、manifest、plan、host command、尝试 ordinal 和空数据目录门禁；由用户显式安排 Windows 与服务器同时在线。
5. 仅在先决门全通过后进行一次新资格运行。任何输出不可解释、PCAP 校验失败或终态不一致都停止并保留证据，不自动重跑。
