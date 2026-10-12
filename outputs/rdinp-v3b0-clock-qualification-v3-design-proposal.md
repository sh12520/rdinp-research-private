# RDINP V3-B0.1 跨主机时钟资格验证：设计修订提案

日期：2026-09-23  
状态：设计提案；尚未实现、预注册或运行

## 1. 当前阶段与证据状态

V2 的三个预登记 attempt ordinal 已耗尽，当前资格验证没有通过。

| 运行 | 观测 | 判定 |
|---|---|---|
| Attempt 1 | Windows 客户端报告成功；服务器与 Windows 随后重启，服务器完成证据不完整 | 中断，不能联合验收 |
| Attempt 2 | `V3B0Q-B2_COMPOSED_WORST-C3` 的序号 9 实际多发送一次；客户端总发送 34 次，冻结计划为 33 次，服务器拒绝 trial finish | 按 V2 精确计数门禁失败 |
| Attempt 3 | 客户端、服务器、中继均报告有效；服务器和中继 run ID 一致；服务器接受 3 个 trial；PCAP 收到 204/204 个过滤命中包、内核丢包 0 | 抓包门禁失败：PCAP 中有 IPv4 首分片，未能验证完整 UDP 数据报 |

Attempt 3 归档：`rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz`  
SHA-256：`1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`

对已下载归档中的 `data/capture/qualification.pcap` 做只读解析（在内存中直接读 tar member，未解包或修改归档）得到：PCAP 143,458 bytes、204 条 packet record、DLT_LINUX_SLL；6 条 IPv4 record 带 MF=1，均为 offset=0 的首分片，未捕获任何非首片。对应 UDP length 字段为：client `62478→46071` 三条 14,413、14,429、14,433 bytes；server `46071→62478` 三条 2,948、2,972、2,978 bytes。反向首片 JSON 前缀明确含 `candidateCertificate`，与 V2 将完整候选证书内嵌响应的实现一致；客户端大请求的 V2 源码/协议将 25 个样本置于单一 finalize request。首片足以证明这些 UDP 数据报超过路径 MTU并触发IPv4分片；但因抓包使用UDP端口过滤器，PCAP未捕获非首片不能证明非首片在网络中丢失。tcpdump 的 `204 received` 仅表示过滤器命中的204条均被捕获（captured=204,dropped=0），不能证明大UDP数据报完整。

V2 解析器有意拒绝 IPv4 分片；因此 `capture-summary.json` 的 `valid:false` 是正确结果。不能把该摘要改成成功，也不能用 V2 再运行 Attempt 4。

## 2. 修订后的研究问题

在跨主机 UDP 环境中，如何以有界消息大小、有限重传次数和截止时间，提交并验证完整的时钟样本证据，同时保证证据内容、顺序、身份和生命周期判定可逐层核验？

本阶段只检验跨主机实现资格与证据完整性，不声称 UTC 正确、身份认证完成、无线链路确定性已证明，或 V3-B 资源协议已完成组合验证。有限重试可提供的终态一致性仅在预注册的 B/RTO 通信假设成立时主张；若实际通信超出该假设且终止消息未确认，各端只保证本地截止退出，不得把本地 timeout 伪称为跨端共识。

## 3. 由 V2 失败得到的三个可检验问题

### 3.1 大型 finalize 消息的 IP 分片

V2 的 `B0_FINALIZE_REQUEST` 将 25 个样本放在单一 JSON/UDP 数据报内，服务器随后又把完整候选证书放在一个响应中；两方向都可能触发 IPv4 分片。服务器端抓包使用 `udp port 46071`，当前解析器只接受未分片的 IPv4/UDP。

新实现需检验：应用层分块是否能让每个外发 UDP 负载低于预登记上限，并使 PCAP 中每个数据报完整、可解析、可与 relay ledger 对应。

### 3.2 非注入重传的计数语义

Attempt 2 归档只读复核确认，`V3B0Q-B2_COMPOSED_WORST-C3` 实际发送 34 个 probe 请求：序列 9 在 attempt 2 成功，目标序列 13 在 attempt 9 成功；V2 冻结计划预期 33 次（24 个非目标序列各一次，加目标序列九次）。额外一次发生在非目标序列，V2 的精确总发送次数门禁因此拒绝 trial。该判定符合 V2 冻结规则，但它没有区分“中继按计划注入的丢包”和“跨主机路径上额外出现的有界重传”。

新预注册需事先规定两类事件的判定：中继注入次数仍按冻结计划精确核对；probe 层额外重传按逐 sequence 预算、有限状态模型及截止时间验收。不得只对总数设宽松上限，也不得在看到新运行结果后再放宽计数规则。

### 3.3 抓包进程的关闭与完成标记

Attempt 3 的现场进程记录显示 `run-host-once.sh` 仍在运行，其子进程是 `sudo -n tcpdump ...`，再下有真正的 `tcpdump` 子进程。V2 脚本把 `$!`（sudo 启动器 PID）保存为 `CAPTURE_PID`，随后向该 PID 发 SIGINT 并等待它退出；用户观测到关闭后 wrapper 仍挂起。结合脚本和进程树，这是明确的进程监管风险，极可能使服务器停留在 READY、未写 HOST-SUCCESS，尽管 Windows 客户端已完成、服务端/relay 数据已写出。仅凭现有证据不能断言信号转发是唯一原因，因此 V3 必须把关闭阶段变成有界且可诊断，而不是依赖人工 kill。

新 wrapper 应分别记录 sudo launcher PID 与实际 tcpdump PID，向经身份核验的 tcpdump 进程发停止信号，设置 drain 和 wait deadline，并在超时后留下明确的失败 marker、进程状态及完整日志；不得把残留进程清理后伪装成正常完成。只有 tcpdump、server、relay 都有退出状态，PCAP 验收结束且 HOST-SUCCESS 写入后，host wrapper 才输出 COMPLETE。

## 4. 推荐协议修改：双向有界 finalize

保留样本字段、签发算法与生命周期模型，但不再内嵌大型数组或候选证书：

1. `B0_FINALIZE_BEGIN` 绑定完整运行/试验身份、nonce、client boot ID、25 样本数、aggregate digest 和有界证据尺寸。
2. `B0_FINALIZE_SAMPLE` 每个 UDP 数据报只携带一个完整样本记录与 sample digest。失败归档中真实最大单样本 JSON 为554字节；当前闭合 sample-record 与紧凑消息 envelope 草案按最大字段构造为842 bytes，低于候选1000-byte应用负载门限。此为本地 sizing，不是双语言序列化验证；运行时仍须逐包测量。
3. `B0_FINALIZE_COMMIT` 触发服务器按 sequence 排序，核验 25 个样本多重集、aggregate evidence digest、时间戳与身份，再创建仅标记为 candidate 的候选证书。
4. `B0_FINALIZE_RESULT` 只返回无有效期 candidate blueprint 的 transfer 描述符。客户端 `B0_CANDIDATE_GET` 后，服务器以 stop-and-wait `B0_TRANSFER_CHUNK` 传送候选材料；客户端按序重组并核验规范字节摘要及闭合 Schema，发送 `B0_CANDIDATE_RECEIVED` 后进入 `CANDIDATE_PREPARED`。之后由 `B0_CANDIDATE_ACTIVATE` 绑定客户端 monotonic/wall 锚点，服务器在首次接收时记录本地对应锚点并返回幂等 ACK，双端据完全相同的材料与锚点构造候选证书。这样分块耗时不会先消耗证书的 10 秒有效期。激活专用 RTO、发行锚点与剩余有效期须另经有限状态模型验证；250 ms RTO 的 9 次预算为 2.25 秒，已超过既有 V3-B 的 2 秒新鲜度余量，不能直接沿用。

Stop-and-wait 是为保证每个 logical operation 都可独立应用 B=2 丢失证明；并行 selective-repeat 在全方向连续丢失界下可能让同一 chunk 被反复丢弃、同时被其他成功数据报隔开而发生饥饿，不能直接套用每条往返 9 次证明。

候选参数：payload <=1000 字节；候选材料最多8192字节；紧凑材料块512原始字节、最多16块（最大合法完整 CHUNK 候选为972字节，保留28字节门限余量）；聚合样本向量最多32768字节；当前 SAMPLE envelope 草案最大值为842字节，尚须双语言序列化复核。RTO=250 ms 时 evidence transfer TTL 初算至少62秒、candidate transfer TTL 至少42秒（均含1秒 guard）；不再沿用12秒 TTL。一般请求/ACK按 `A=(B+1)^2=9`、RTO=250 ms 有界重传；激活阶段若采用独立 RTO，必须单独写入 manifest 并证明其最坏有效期年龄。

资格时限候选：per-certificate deadline 190000 ms、三 trial matrix deadline 630000 ms、host/server session timeout 660000 ms。更新草案已将候选激活往返纳入操作预算；但 lifecycle 的 `targetAgeMs` 不能代替实际年龄，且 10秒/8秒新鲜度合同须独立通过。transfer TTL、RTO和激活时间点的静态矛盾已被发现；这些时限仍是待离线状态模型和实现门禁复核的候选值，不应先写入冻结 plan。

## 5. V3 新门禁

### 包级与离线门禁

- 新消息类型具有闭合 JSON Schema；必填身份字段、最大字段长度和枚举值全部明确。
- 单元/仿真测试覆盖样本重复/冲突/缺失、候选块重复/冲突/缺失、总摘要错误、超长消息、错误 nonce、重启/过期、重复 COMMIT 与候选证书下载重放。
- 先以闭合 Schema 最大字段生成 sample 与 certificate chunk 消息，验证逐字节 payload 上限、摘要重组与最坏状态路径，再冻结正式计划。
- V2 原始证据、计划和失败摘要只读保留，不改写 V2 包或归档。

### 正式运行门禁

- 客户端和服务器使用同一新 manifest、协议版本、计划摘要和 attempt ordinal。
- 实际 JSON/UDP 负载逐包满足新预登记的字节上限。
- PCAP 每个记录都可解析成完整 UDP 数据报；禁止 `MF=1` 或 fragment offset 非零。
- PCAP 与 relay 外部 ingress/egress 的完整消息 identity/payload SHA-256 多重集一致。
- `captured=received`、`dropped=0` 仍保留，但不能代替 PCAP/relay 多重集一致性门禁。
- 计划注入必须识别所有 message type，按预注册计数核对 request/response 丢包；额外未注入 timeout 作为 residual observation 记录，不可改写 fault counters。超出逐操作 9 次 attempt 或截止时间、无法解释或跨层证据对不上时，运行资格失败。
- capture launcher PID 与 tcpdump PID 分开记录；关闭信号必须到达真实 tcpdump 进程；drain、等待和清理均有 deadline。SIGINT 超时、残留进程或缺少任何退出码时不得产生 HOST-SUCCESS。
- 客户端、服务器、中继必须共享相同 run ID、boot identity、plan SHA 和 attempt ordinal；全部终态及受限退出路径在新包自带的状态文件里留证。
- 新运行次数与确认性选择规则须在正式执行前冻结。不得把 V2 的失败运行改列为新版本的成功重复。

## 6. 新版本的确认性问题与假设

**H1（消息边界）**：对相同的 25 个样本 transcript，应用层分块实现产生的每个 UDP JSON 消息均不超过预登记字节上限；正确重组结果的 SHA-256 与客户端完整证据摘要相等。

**H2（容错与确定终止）**：在冻结的 B=2 双向丢失轨迹下，所有规定的样本与 finalize 分块在总 deadline 内成功提交；超过分块/重试/期限界限时，双方在 deadline 前确定性拒绝，不签发可组合证书。

**主要量化指标**：最大 wire datagram 字节数、分块总数、各块/控制消息发送与确认次数、重组字节数和 SHA-256、PCAP 可解析记录数、PCAP/relay 多重集差异数、实际额外重传次数、最大 trial 与 matrix 用时、超时/拒绝终态。

## 7. 执行顺序与停止点

1. **现在**：将此提案与 V2 失败归档一同保存；不在服务器重跑 V2。
2. **协议修订**：更新 wire protocol、schemas、状态机、幂等和错误语义、client/server/relay 实现、证据解析器与 manifest。
3. **本机/离线验证**：合成 25 样本证据，检查分块边界、重组、重复、冲突、缺块、超时及 fragment-free oracle。
4. **冻结新预注册**：固定消息/字节预算、注入计划、非注入额外重传语义、运行次数和选取规则，再生成带 SHA-256 的新部署包。
5. **服务器无特权预检**：只部署新包并运行预检。任何失败先修包，再重新打包；不启动正式运行。
6. **正式确认性运行**：两端同步运行同一 attempt；失败时原样归档并按新计划决定后续，不清理重跑。
7. **证据验收**：只在 `analysisValid=true`、PCAP 全部可解析、精确跨层多重集一致、全部语义门禁通过后生成资格报告与结果包。

## 8. 结论边界

V2 的 Attempt 3 支持“服务器、中继和客户端逻辑处理均完成”的实现观察；它不支持“跨层 wire evidence 完整”或“V3-B0 已资格化”的结论。V3 需同时修复消息大小与观测策略，并在新版本冻结后重新验证。应用层分块是推荐实现方案，正式门限和运行次数仍应在新预注册中确定。
