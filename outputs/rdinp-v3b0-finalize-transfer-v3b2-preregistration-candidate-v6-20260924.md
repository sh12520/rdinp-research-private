# RDINP V3-B0 v3b2 资格实验预注册候选 v6

状态：本地研究候选；未冻结、未部署、未通过服务器/Windows 跨运行时验证，也未授权任何正式运行。机器可读计划见 [JSON 计划](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v6-20260924.json)，消息向量见 [wire-vector ledger](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json)。v6 明确多操作 phase 的批处理流水语义，因为时限模型按每 phase 一次路径往返计算。

计划 SHA-256：`3ab3d743bd52252702eaffbe6b6bb4ad7f103eeb08d8038bd1f1d66a8fc2c4ac`。

## 矩阵与通信规则

五场景各三次，共 15 trials：`NO_LOSS`、`PROBE_RESPONSE_B2`、`FINALIZE_GLOBAL_B2`、`COMPOSED_B2`、`ABORT_B2`。预期 12 个 `COMMITTED`、3 个 `ABORTED`、48 个生命周期观察；375 个探测序列、2,484 个 Finalize 数据报、2,832 条外部口 PCAP 记录。

多消息 phase 采用 bounded pipelined batch，不得逐项 stop-and-wait：

- `SAMPLE_BATCH` 按 sampleIndex 1..25 顺序发出逻辑请求；每个请求的 copies 1/2/3 连续，组间不交错；同一 phase 收齐所有唯一 ACK。
- 收到 COMMIT_ACK 后，`CERTIFICATE_GET` 按 chunkIndex 升序批量发出，副本组同样连续；同一 phase 收齐所有唯一块。
- Server 对首次接受的逻辑请求只产生一组三副本 ACK；按 transfer 身份和索引去重。Phase 使用固定绝对 deadline，不因部分进展续期。

此语义是 deadline 计算的必要前提：每 phase 只计一个有界 request/response 路径遍历。如果实现等待每个样本/块各自完成 RTT，800ms phase 模型不成立，应停止并重算。

## Wire 与时限上界

Canonical JSON 为 UTF-8、键排序、紧凑分隔符、`ensure_ascii=false`。身份 ID 仅 ASCII `[A-Za-z0-9._:-]`；studyRunId ≤40 字符、trialId/probeId ≤32 字符。最大 schema 合法向量：BEGIN/ACK 688/430B、SAMPLE/ACK 916/422B、COMMIT/ACK 430/743B、CERTIFICATE_GET/CHUNK 417/1,000B、ABORT/ACK 475/507B。Chunk 恰好 1,000B，需逐包 size gate；有效 PMTU ≥1,048B，运行 PCAP 必须无分片。

成功 transfer 204 个 datagram，最大请求/响应/合计应用字节为 80,811/56,169/136,980B；15 个 trial 的 Finalize 字节上界为请求 980,199B、响应 682,461B、合计 1,662,660B。额外 ABORT request+ACK 最多 2,946B。

在单程时延≤100ms、server batch WCET≤100ms、client dispatch/validation/ledger WCET≤100ms、上行≥25Mbit/s、下行≥10Mbit/s 的前提下，BEGIN/SAMPLE_BATCH/COMMIT/CERTIFICATE_GET 条件上界分别为 401.854/451.336/402.357/420.731ms，phase deadline 均 800ms。Work/terminal/matrix/session 截止分别 18.2s/19s/300s/360s。这些是条件模型而非实测或 WCET 证明。

任何 Schema、序号、摘要、资源、deadline、终态、计数、PCAP、运行时一致性门失败都停止并留证，不自动重跑。Linux Python 3.12.4 runtime、Windows 实际 runner、路径延时/吞吐/PMTU/WCET 和 relay fault-placement 仍需用户协调的后续资格检查。本候选不等同于最终 6G 意图协商协议。
