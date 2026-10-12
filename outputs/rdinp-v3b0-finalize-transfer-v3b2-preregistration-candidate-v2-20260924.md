# SUPERSEDED — RDINP V3-B0 v3b2 资格实验预注册候选 v2

Superseded by candidate v4. The v2 and v3 JSON plans share the prior `planSha256` (`7b7e10cd32564aead853d057b6b7c11f6baab55c9e3c2f9da4ba61ab4b089444`); both predate the closed certificate-chunk error response schema and do not bind the current Schema hash. Use only the v4-named candidate as the current handoff artifact.

状态：本地候选，未冻结、未部署、未通过跨主机实测，也未授权服务器或 Windows 正式运行。机器可读计划见 [JSON 计划](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v2-20260924.json)，精确 canonical 消息向量见 [wire-vector ledger](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json)。

此版本取代 v1 中沿用 v3b1 向量长度的字节估算。Schema 与 wire ledger 的 SHA-256 已绑定进计划，计划自身也有 canonical `planSha256`。这些哈希用于候选材料内部一致性，不代表宿主实现已经与它们一致。

## 矩阵

五类场景各三次，共 15 个 trial：

| 场景 | 探测故障 | Finalize 故障 | 预期终态 |
|---|---|---|---|
| `NO_LOSS` | 无 | 无 | `COMMITTED` |
| `PROBE_RESPONSE_B2` | sequence 13 前两份响应丢失 | 无 | `COMMITTED` |
| `FINALIZE_GLOBAL_B2` | 无 | 每个逻辑请求与 ACK 组的 ordinal 1、2 丢失 | `COMMITTED` |
| `COMPOSED_B2` | 保留 attempt-9 探测轨迹 | 全部 Finalize 逻辑组的前两副本丢失 | `COMMITTED` |
| `ABORT_B2` | 无 | BEGIN 后触发预注册本地资源拒绝；ABORT 请求与 ACK 前两副本丢失 | `ABORTED`，无候选证书 |

成功 transfer 为 34 个逻辑操作、204 个数据报。按当前 schema 最大合法 canonical 向量计算，每次成功 transfer 请求/响应上界分别是 **80,811 / 56,169 B**，合计 **136,980 B**。计划 ABORT 场景包含 BEGIN 与 ABORT，共 12 个数据报，最大 payload 合计 6,300 B。失败阶段额外的 ABORT 请求与 ACK 最多 6 个数据报、2,946 B。

## 精确消息字节数

采用 UTF-8、键排序、紧凑分隔符、`ensure_ascii=false` 的 canonical JSON。当前 Schema 的最大合法向量为：

| 消息类型 | 最大字节 |
|---|---:|
| `B0_FINALIZE_BEGIN` | 688 |
| `B0_FINALIZE_BEGIN_ACK` | 430 |
| `B0_FINALIZE_SAMPLE` | 916 |
| `B0_FINALIZE_SAMPLE_ACK` | 422 |
| `B0_FINALIZE_COMMIT` | 430 |
| `B0_FINALIZE_COMMIT_ACK` | 743 |
| `B0_CERTIFICATE_GET` | 417 |
| `B0_CERTIFICATE_CHUNK` | 1,000 |
| `B0_FINALIZE_ABORT` | 475 |
| `B0_FINALIZE_ABORT_ACK` | 507 |

最大包正好触及 1,000 B 上限，因此实际实现必须在每次发送前对最终序列化字节做硬门禁；任何额外字段、不同编码或长度越界均须拒发。传输预算要求有效 PMTU 至少 1,048 B（按 IPv6+UDP 48 B 头部计算）。零分片仍须由运行时 PCAP 验证。

## 条件时限模型

在每方向单程延时不超过 100 ms、服务端批处理 WCET 不超过 100 ms、客户端调度/验证/账本 WCET 不超过 100 ms、上行服务率至少 25 Mbit/s、下行服务率至少 10 Mbit/s 的前提下，以最大向量计算的四个 phase 条件上界为：BEGIN **401.854 ms**、SAMPLE_BATCH **451.336 ms**、COMMIT **402.357 ms**、CERTIFICATE_GET **420.731 ms**。每阶段候选截止为 800 ms；全试验工作截止 18.2 s，共享终态截止 19 s。15×19 s=285 s，矩阵截止 300 s，服务器 session 截止 360 s。

上述是假设条件下的模型，不是目标主机测量、WCET 证明、时钟精度或网络 SLA。实际运行前仍需两端交叉校验 canonical JSON、验证路径时延/吞吐/PMTU 与端点 WCET，并做状态机及分片故障测试。

## 聚合检查点

- 375 个探测序列；12 个候选证书、3 个共享 ABORT 终态、48 个证书生命周期观察。
- Finalize 总计 2,484 个数据报尝试；按计划最大向量累计请求 980,199 B、响应 682,461 B，合计 1,662,660 B。
- 预期外部端口 PCAP 为 2,832 条记录；`captured=received=2832`、`dropped=0`，IPv4 分片数必须为 0。
- 任一数据、摘要、终态、截止、计数、PCAP、哈希或 runtime identity 门禁失败时立即停止、保留并归档证据；不得自动重跑。

计划 SHA-256：`7b7e10cd32564aead853d057b6b7c11f6baab55c9e3c2f9da4ba61ab4b089444`。
