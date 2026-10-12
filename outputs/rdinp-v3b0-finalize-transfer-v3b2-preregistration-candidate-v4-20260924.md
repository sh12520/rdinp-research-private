# SUPERSEDED — RDINP V3-B0 v3b2 资格实验预注册候选 v4

Superseded by candidate v5, which constrains SAMPLE_ACK acceptance/reason pairs and binds each ABORT_ACK reason to exactly one terminal state. Preserve as historical candidate; do not freeze or use it for a run.

状态：本地研究候选；未冻结、未部署、未通过服务器/Windows 跨运行时验证，也未授权任何正式运行。机器可读的 15-trial 计划见 [JSON 计划](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v4-20260924.json)，消息最大向量见 [wire-vector ledger](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json)。v4 修正了证书分块响应成功/错误的封闭形状，并由计划绑定 Schema、wire ledger 与计划摘要。

计划 SHA-256：`8ca4380b8ce5d0f0b388ae2427488888a937f0d1bf4a8bc791cbb114788a77ec`  
Schema SHA-256：`f22d7b9c1f67cedf0623cedea633a34b25231c7629d6232b849d8e4c43e08333`  
Wire-vector ledger SHA-256：`b5db0476c1ffbbcd45977a66b01280e39721e3a46243e1f6e84111affc4c6544`

## 接口修正

状态机的 `state` 等内部编排字段不直接放进 wire object；发送端通过 allowlist 组装响应 envelope，携带身份、响应 `copyOrdinal` 与 `causedByRequestCopyOrdinal` 后再按 Schema 验证。

- COMMIT 成功响应包含 `certificateId = "sha256:" + certificateSha256`，消除未定义的另一套证书标识。
- `B0_CERTIFICATE_CHUNK` 成功体包含摘要、索引、块数和 Base64 数据；失败体回显摘要/索引并带 `errorCode`，不得混入块数据或块数。
- Schema 及参考状态机回包适配均由本地用例验证；尚未在实际 UDP client/server 中接入或执行。

Canonical JSON 使用 UTF-8、键排序、紧凑分隔符、`ensure_ascii=false`。身份字段只允许 ASCII `[A-Za-z0-9._:-]`：studyRunId ≤40 字符，trialId/probeId ≤32 字符。所有消息最大合法向量为：

| 消息类型 | 最大字节 |
|---|---:|
| `B0_FINALIZE_BEGIN` / `_ACK` | 688 / 430 |
| `B0_FINALIZE_SAMPLE` / `_ACK` | 916 / 422 |
| `B0_FINALIZE_COMMIT` / `_ACK` | 430 / 743 |
| `B0_CERTIFICATE_GET` / `B0_CERTIFICATE_CHUNK` | 417 / **1,000** |
| `B0_FINALIZE_ABORT` / `_ACK` | 475 / 507 |

`B0_CERTIFICATE_CHUNK` 最大合法向量恰好达到 1,000B；实现必须在每次发包前检查最终序列化字节数。候选有效 PMTU 门限为 1,048B（IPv6+UDP 48B 头）。运行中任何超长包、IPv4 分片或截断都失败关闭。

## 候选实验设计

五场景各三次，共 15 个 trial：

| 场景 | 探测故障 | Finalize 故障 | 终态 |
|---|---|---|---|
| `NO_LOSS` | 无 | 无 | `COMMITTED` |
| `PROBE_RESPONSE_B2` | sequence 13 前两份响应丢失 | 无 | `COMMITTED` |
| `FINALIZE_GLOBAL_B2` | 无 | 各请求/ACK 组三副本中的前两份丢失 | `COMMITTED` |
| `COMPOSED_B2` | 保留 attempt-9 探测轨迹 | 所有 Finalize 逻辑组前两份丢失 | `COMMITTED` |
| `ABORT_B2` | 无 | BEGIN 后、本首个 SAMPLE 前发生预注册本地资源拒绝；ABORT 请求及 ACK 前两份丢失 | `ABORTED`，不产生候选证书 |

预期 12 个 `COMMITTED`、3 个 `ABORTED`、48 个证书生命周期观察。每个成功传输有 34 个逻辑操作、204 个 UDP 数据报；按 schema 最大向量计，应用数据请求 80,811B、响应 56,169B、合计 136,980B。全计划 Finalize 字节上界为请求 980,199B、响应 682,461B、合计 1,662,660B。

## 条件时限与验收门

条件模型依赖每方向单程延时 ≤100ms、server batch WCET ≤100ms、client 调度/验证/账本 WCET ≤100ms、上行 ≥25Mbit/s、下行 ≥10Mbit/s。四个 phase 的最大向量上界为 BEGIN 401.854ms、SAMPLE_BATCH 451.336ms、COMMIT 402.357ms、CERTIFICATE_GET 420.731ms；各 deadline 800ms。trial 工作截止 18.2s，双方终态截止 19s；15×19s=285s，矩阵截止 300s，server session 截止 360s。

这只是前提成立时的计算，不是实测、WCET 证明、时钟精度或无线 SLA。执行前还要在目标 Windows/服务器 JSON runtime 做一致性向量测试，测路径延迟、吞吐、PMTU、端点 WCET，并验证实际 relay/capture 序号和 B=2 全局方向定义。预期 2,832 条 PCAP 记录、零 IPv4 分片、`captured=received=2832`、`dropped=0`。

任何身份、摘要、资源、deadline、终态、计数、PCAP、哈希或 runtime 一致性失败时立即停止并保存证据；不自动重跑。该研究只检验 V3-B0 时钟资格数据的跨主机有界传输，不构成时钟正确性或 6G 意图协商最终协议证明。
