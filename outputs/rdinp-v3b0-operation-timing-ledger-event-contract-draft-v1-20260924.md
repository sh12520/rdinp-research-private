# RDINP V3-B0 操作时序原始事件账本契约（候选草案）

状态：非生产证据接口草案。该对象在带外 JSONL 账本中使用，不是 6G-RDINP UDP wire message，也不是已经实现的主机采集格式。闭合单事件 Schema：`rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json`；本地形状测试：`test_rdinp_v3b0_operation_timing_ledger_event_schema.py`。

## 1. 采样点必须和定理变量一致

每个端点事件都声明 endpoint-local monotonic clock domain。对一个逻辑操作：

1. 在调用 `sendto()` 前记录 `sendtoCallStartMonoNs`；
2. `sendto()` 成功返回后立即读取一次同一单调时钟，记录为 `sendtoReturnMonoNs`。`eventMonoNs` 应等于该已采样值；实现不能先做 wall-clock 读取、JSON序列化、payload复制或写盘，再回头伪造“send return”时间；
3. timeout timer 必须用上一步**同一个** `sendtoReturnMonoNs + RTO` 作为 deadline 锚点；retry 转移到下一次成功 send 的有效迟延定义为 `D_i = nextSendtoReturnMonoNs - priorSendtoReturnMonoNs - RTO`。此 D 包括从 deadline 后进程获调度、准备重发和 sendto 成功返回所需的全部本机延迟，和被用于时限证明的 `D` 定义相容；
4. `sendto()` 抛出异常时记 `DATAGRAM_SEND_FAILED`，只写 call-start 与有界错误码，不捏造 send-return 时间。依策略将逻辑操作 fail closed；不得把本地提交失败归类为无线丢包；
5. `recvfrom()` 返回后立即记录 `recvfromReturnMonoNs`；完成解析、身份关联和语义检查后记录 `semanticDecisionMonoNs` 及 accepted/rejected。当前时序 claim 候选将 `R_i` 终点放在发起端语义接受点，不是 PCAP 时间戳、对端墙钟或“数据包到达”本身；这不预断 D11 对协议 deadline/Rmax 终点的选择。
6. 单一逻辑操作胜出后另记录且只记录一个 `OPERATION_TERMINAL`。候选要求该事件的 `eventMonoNs` 在终态原子锁存的同一临界区采样，作为 `terminalLatchMonoNs`；不得用锁存后排队/写盘的通用 logger 时间替代。该操作的 accepted `DATAGRAM_RECEIVE_PROCESSED.semanticDecisionMonoNs` 与 `OPERATION_TERMINAL.eventMonoNs` 必须分别保留；语义 decision 与 latch 不同时不得折叠。若多个验证 worker 并发，唯一 latch 与本地事件序号必须在同一 per-operation 串行化机制下分配；JSONL `recordIndex` 只有在采集实现证明其与线性化事件顺序一致时才可用于同时间戳裁决。

第一发送失败、timer callback 超过 deadline、receive 语义拒绝和终态失败都必须进入账本。eventSchema 本身不验证上述“立即采样”的程序位置，也不检验 timer 实际使用了相同 anchor；需要代码审查与原始记录语义验证器。

每个重试 attempt 必须有独立 `RTO_EXPIRED` 行：`messageAttempt` 指向刚刚发送的前一 attempt，`timeoutDeadlineMonoNs` 必须等于该 attempt 的 `sendtoReturnMonoNs + registered RTO`，`timeoutCallbackMonoNs` 是 timer callback 实际获调度的本机采样点，且不得早于 deadline。后继 retry 的 `sendtoCallStartMonoNs` 不得早于 callback；`D_i` 仍以其成功 `sendtoReturnMonoNs - deadline` 计算。现有单账本 parser 只检查 callback 不早于事件中声明的 deadline；profile-aware reducer 才检查 deadline 锚定前一 send，并将 timeout 与后继 send 关联。若 timer 取消或本地调度未触发，不得事后补造 `RTO_EXPIRED`。

## 2. 记录身份、哈希链和 join 键

每行以 RDINP-CJSON-1 canonical bytes 计算 SHA-256：对象包含 `previousRecordSha256`，计算 preimage 时剔除自身 `recordSha256`。同一 endpoint ledger 的 `recordIndex` 从0连续递增，首条 previous hash 为64个零，后续必须等于上一行的 hash。建议跨文件引用的 event ID 使用 `recordIndex:recordSha256`，仅使用时间戳、JSONL行号或可复用的 `logicalOperationId` 不足以唯一定位行。

双端 join 至少要匹配：

```text
studyRunId + attemptOrdinal + independentBlockId + runtimeStratumId
+ operationClassId + initiator + logicalOperationId
+ messageType + messageAttempt/responseToAttempt + requestPayloadSha256
```

发起端的成功 send 与接收端收到的 request 必须 payload 摘要一致；对端响应 send 与发起端接收/语义接受必须 response 摘要一致，并回链同一 request digest 和 `responseToAttempt`。响应和请求两端使用不同单调时钟；join 只检查身份、内容和各自本机顺序，**绝不跨主机相减 monotonic 时间戳**。若某类控制消息没有足够身份字段，须先由 operation adapter 明确定义其逻辑 operation key，不能用启发式按“最近时间”关联。

当前候选 schema 没有定义 relay / packet-capture event，也没有覆盖 IP 分片重组、wire multiset 或 Wi-Fi MAC/PHY 观测。若资格主张需证明注入与捕获，应增加独立来源账本和 PCAP 分析门禁，不可把 endpoint-only event schema 说成跨层完整证据。

## 3. fail-closed 规则

- JSON 必须 UTF-8、无重复 key、canonicalization 标识正确；每一行符合闭合 Schema 与哈希链。
- 单一 endpoint ledger 的事件序列和记录索引必须连续；该端 monotonic 采样不得倒退；每个操作的 event 顺序、send start/return、receive/semantic decision 必须自洽。
- send-return 和响应终态以 operation identity、attempt、request/response digest 精确 join；同一身份重复但内容不一、同一 digest 被错误身份复用、存在无法解释的额外/缺失事件，均不可评估并计违反。
- derived timing block 必须与原始账本重算完全相等。报告聚合仍以预注册 key set 为准，缺失 block 不因没有 JSON 文件而消失。
- 每个逻辑操作恰有一个 `OPERATION_TERMINAL`；COMPLETED 必须回链唯一被接受的响应，且 terminal latch 不得早于其 semantic decision。candidate reducer 并列输出 `semanticResponseLatencyNs`、`terminalLatchMonoNs`、终态响应耗时及其相对固定 deadline 的 BEFORE/AT/AFTER 关系；在 D11 冻结前，后两项是描述性候选证据，不自动转成协议拒绝或既有 Rmax claim violation。
- manifest 对字节和相对路径的校验仅证明文件完整性；它不证明事件真实采样时间、进程确实调用了相应 API，也不证明 host/network bound。

## 4. 与 V2 attempt3 的区别

V2 attempt3 的客户端把 `clientSendMonotonicNs` 作为 sendto 前的逻辑锚点；通用 ledger `monotonicNs` 在 sendto 后生成，但没有专门记录 syscall 成功返回时间。timer deadline 又是在日志记录后从另一个 `time.monotonic()` 采样形成。因此旧文件不能精确重建本契约的统一 timeout 锚点和 `D_i`，也不能靠离线分析补上缺失的 syscall-return 采样。旧运行只能用于诊断，不能回填为 V3-B0 的资格样本。

截至2026-09-24，事件闭合 Schema v2 的形状夹具为10/10；严格 JSONL parser 为11/11。新增单端 operation reducer 的纯合成测试为12项，验证事件内容、RTO deadline 锚定、callback→retry 顺序、D 和语义接受时延，并将超过 profile cap 的结果标成违反。双端 identity/content join 的纯合成测试为12/12；缺失 counterpart 保持 cause-unknown，不归因于网络丢包。raw-ledger-to-block builder 已把 manifest、reducer、join 与单块 verifier 串成一个 synthetic-only 流程，6/6测试通过。所有这些不验证代码真实采样位置、PCAP/relay 或主机资格；claim 仍未绑定到 preregistration，缺包仍由计划级聚合器留在分母。

## 5. 当前仅完成到哪里

截至2026-09-24，单事件 Schema v2 形状测试为10/10，严格 JSONL/hash-chain parser 为11/11，单端 operation reducer 为14/14（v2 同时派生语义 response latency 与 terminal-latch candidate latency/截止关系），双端 identity/content join 为12/12，raw-ledger-to-block builder 为6/6，均使用合成夹具。parser 快照的 `ledgerHashChainVerified=true` 只表示合成字节通过；timestamp sampling placement、网络因果归属和 host qualification 仍明确为 false。builder 已对完整配对的合成端点账本生成并重算 block；缺失 counterpart 暂时 fail closed、不造 block，并留待计划级分母聚合。工具链尚无 PCAP/relay join，也不从 preregistration 解析 claim。
