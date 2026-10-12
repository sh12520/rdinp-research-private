# SUPERSEDED — RDINP V3-B0 v3b2 资格实验预注册候选 v3

Superseded by candidate v4, which updates the closed certificate-chunk success/error response contract and binds the revised schema hash. Preserve this file as the prior candidate record; do not freeze it or use it for a run.

状态：本地候选，未冻结、未部署、未通过跨主机实测，且未授权服务器或 Windows 正式运行。机器可读计划见 [JSON 计划](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v3-20260924.json)，精确 canonical 消息向量见 [wire-vector ledger](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json)。v3 绑定修正后的最长 ABORT_ACK 向量；此前 v1/v2 的关系见各文件顶部说明。

## 协议边界与精确消息上限

采用 UTF-8、键排序、紧凑分隔符、`ensure_ascii=false` 的 canonical JSON。身份字段只允许 ASCII `[A-Za-z0-9._:-]`：`studyRunId` 最大 40 字符，`trialId` 和 `probeId` 最大 32 字符。所有 10 种 message type 的最大合法向量均经 Draft 2020-12 Schema 校验，长度如下：

| 消息类型 | 最大字节 |
|---|---:|
| `B0_FINALIZE_BEGIN` / `_ACK` | 688 / 430 |
| `B0_FINALIZE_SAMPLE` / `_ACK` | 916 / 422 |
| `B0_FINALIZE_COMMIT` / `_ACK` | 430 / 743 |
| `B0_CERTIFICATE_GET` / `B0_CERTIFICATE_CHUNK` | 417 / **1,000** |
| `B0_FINALIZE_ABORT` / `_ACK` | 475 / 507 |

最大向量恰好达到 1,000B。故最终发包字节数门禁为强制条件；不能依赖 PMTU 或接收端 IP 重组兜底。候选要求有效 PMTU 至少 1,048B（IPv6+UDP 基础头 48B）。运行中任何 IPv4 分片、截断或超长向量均判失败。

成功 transfer 的 34 个逻辑操作共 204 个数据报，最大向量应用字节上界为请求 80,811B、响应 56,169B、合计 136,980B。失败流程单独增加的三副本 ABORT 与 ACK 最多 2,946B。15-trial 计划按场景计的 Finalize 请求/响应字节上界分别是 980,199B 和 682,461B，合计 1,662,660B。Schema、wire ledger、plan 均由 SHA-256/plan digest 绑定；仍需在 Windows 与服务器实现上做运行时一致性验证。

## 预注册矩阵

五类条件各重复 3 次，共 15 个 trial：

| 场景 | 探测阶段故障 | Finalize 阶段故障 | 预期终态 |
|---|---|---|---|
| `NO_LOSS` | 无 | 无 | `COMMITTED` |
| `PROBE_RESPONSE_B2` | sequence 13 前两份响应丢失 | 无 | `COMMITTED` |
| `FINALIZE_GLOBAL_B2` | 无 | 每个逻辑请求与 ACK 组的 ordinal 1、2 丢失 | `COMMITTED` |
| `COMPOSED_B2` | 保留 attempt-9 探测轨迹 | 所有 Finalize 逻辑组前两副本丢失 | `COMMITTED` |
| `ABORT_B2` | 无 | BEGIN 后、本首个 SAMPLE 前触发预注册本地资源拒绝；ABORT 请求与 ACK 前两副本丢失 | `ABORTED`，不签发候选证书 |

预期 12 个 `COMMITTED`、3 个 `ABORTED`、48 个生命周期观察。登记方向数据报流上的最大连续丢包长度 B=2；只有每个逻辑消息的三副本连续且不交错时，B+1 副本论证才成立。此条件不是一般 UDP 可靠性保证。

## 条件时限模型

仅在每方向单程延时 ≤100ms、服务端批处理 WCET ≤100ms、客户端调度/验证/账本 WCET ≤100ms、上行服务率 ≥25Mbit/s、下行 ≥10Mbit/s 时，最大向量模型得到 BEGIN 401.854ms、SAMPLE_BATCH 451.336ms、COMMIT 402.357ms、CERTIFICATE_GET 420.731ms 的条件完成上界。每 phase 截止 800ms；trial 工作截止 18.2s、共享终态截止 19s；15×19s=285s，矩阵截止 300s，host session 截止 360s。

这些是前提条件下的离线模型，不是目标机器实测、WCET 证明、UTC 精度或 6G SLA。正式试验前仍须完成两端 JSON runtime 一致性、PMTU/路径时延/吞吐与端点处理时间测量，以及状态机/注入器/抓包端到端测试。

## 聚合与停止门

- 375 个探测序列；Finalize 数据报尝试 2,484 个；预期外部端口 PCAP 2,832 条，IPv4 分片 0，`captured=received=2832`、`dropped=0`。
- 任一身份、摘要、序号、资源上限、phase deadline、shared terminal、注入计数、PCAP 多重集、哈希或 runtime 一致性门失败，立即停止并保存失败证据；不得自动重跑。
- 本候选只研究 V3-B0 的跨主机时钟资格结果传输，不构成 6G 意图协商最终协议，也不证明时钟正确性、无线承载或硬实时能力。

计划 SHA-256：`7b7e10cd32564aead853d057b6b7c11f6baab55c9e3c2f9da4ba61ab4b089444`。
