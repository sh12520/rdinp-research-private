# SUPERSEDED — RDINP V3-B0 v3b2 资格实验预注册候选 v5

Superseded by candidate v6, which freezes the bounded batched-pipelined phase semantics required by the one-RTT-per-phase timing model. Do not use v5 to implement or run the matrix.

状态：本地研究候选；未冻结、未部署、未通过服务器/Windows 跨运行时验证，也未授权任何正式运行。机器可读计划见 [JSON 计划](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v5-20260924.json)，最大消息向量见 [wire-vector ledger](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json)。v5 收紧 sample ACK 的接受/拒绝码组合，并把 abort 拒绝码绑定到唯一 terminalState。

计划 SHA-256：`0805a5d7fac201e070ddda9f91db85222444f6729659db38f6616d8769118ea1`  
Schema SHA-256：`54610ea17d0d82ec97ebd8b497e247a8c8cba51289a856d0acc6723022be513f`  
Wire-vector ledger SHA-256：`6ca3fde1e6ab190e939f43164682d11816ebe7b9f9e23dbe37d3a5f7a426471b`

## 接口与字节边界

状态机内部的 `state`、`accepted` 等编排字段不直接上网；通过 allowlist 生成闭合 wire response envelope。成功 COMMIT_ACK 的证书标识是 `sha256:` + 小写 `certificateSha256`。`B0_CERTIFICATE_CHUNK` 成功体包含摘要、索引、块数和数据；错误体包含请求绑定的摘要、索引和 `errorCode`，两种形状互斥。SAMPLE_ACK 中 `accepted=true` 只允许 `ACCEPTED`/`IDENTICAL_REPLAY`；ABORT_ACK 拒绝码与终态一一绑定，例如 `COMMITTED_TOO_LATE -> COMMITTED`。

Canonical JSON 为 UTF-8、键排序、紧凑分隔符、`ensure_ascii=false`。身份字段仅 ASCII `[A-Za-z0-9._:-]`：`studyRunId` ≤40 字符，`trialId`/`probeId` ≤32 字符。10 种消息最大合法向量均经 Draft 2020-12 Schema 校验：

| 消息对/类型 | 最大字节（请求 / 响应） |
|---|---:|
| BEGIN / BEGIN_ACK | 688 / 430 |
| SAMPLE / SAMPLE_ACK | 916 / 422 |
| COMMIT / COMMIT_ACK | 430 / 743 |
| CERTIFICATE_GET / CERTIFICATE_CHUNK | 417 / **1,000** |
| ABORT / ABORT_ACK | 475 / 507 |

分块最大向量恰好达到 1,000B，必须做逐包实际字节门禁；候选有效 PMTU ≥1,048B（IPv6+UDP 48B 头），运行 PCAP 必须证明 IPv4 分片为零。

## 预注册矩阵与条件模型

五场景各三次，共 15 trials：`NO_LOSS`、`PROBE_RESPONSE_B2`、`FINALIZE_GLOBAL_B2`、`COMPOSED_B2`、`ABORT_B2`。预期 12 个 `COMMITTED`、3 个 `ABORTED`、48 个 lifecycle observations；375 个 probe sequences、2,484 个 finalize datagrams、2,832 条外部口 PCAP 记录，`captured=received=2832`、`dropped=0`、IPv4 fragments=0。

按 schema 最大向量，每次成功 transfer 的请求/响应/合计应用字节上界为 80,811/56,169/136,980B；15-trial finalize 累计请求/响应/合计 980,199/682,461/1,662,660B。额外 abort 请求与 ACK最多 2,946B。

条件 phase 上界：BEGIN 401.854ms、SAMPLE_BATCH 451.336ms、COMMIT 402.357ms、CERTIFICATE_GET 420.731ms；每个 deadline 800ms。它们假设单程延时≤100ms、server batch WCET≤100ms、client dispatch/validation/ledger WCET≤100ms、上行≥25Mbit/s、下行≥10Mbit/s。试验工作截止18.2s，shared terminal 19s，矩阵300s，server session 360s。以上是条件模型，非宿主测量、WCET证明、时钟精度或6G SLA。

正式跨主机运行前仍要验证 Linux Python 3.12.4 与 Windows 实现的 Schema/JSON runtime 一致性，测量路径延时、吞吐、PMTU和端点处理上界，并证明故障注入点对登记的全局方向数据报流实现 B=2。任何协议、计数、PCAP、身份、deadline、摘要或终态门失败都停止并保存证据，不自动重跑。该候选不等同于 6G 意图协商最终规范。
