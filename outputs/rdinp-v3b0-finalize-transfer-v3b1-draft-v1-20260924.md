# SUPERSEDED — RDINP V3-B0 Finalize Transfer v3b1 — 接口候选

> 历史草案，勿用于新实现或预注册。其 per-message `maxAttempts=9` 没有证明在“每方向全局连续丢包 B=2”下每个逻辑消息都能送达。后续候选见 [v3b2 draft](rdinp-v3b0-finalize-transfer-v3b2-draft-v1-20260924.md)，采用连续 3 副本并显式要求全局 loss stream 条件；v3b2 仍未冻结、未实机认证。

状态：研究草案，未进入正式协议、未部署、未经过主机实验。该候选专门修正 v3b0 finalize JSON over UDP 的数据量，不声称完成 6G 意图协商协议。

## 固定传输约束

- canonicalization：沿用 `RDINP-CJSON-1`（UTF-8、键排序、无多余空白）；哈希仍是内容绑定，不是发送者认证。
- `MAX_UDP_APPLICATION_BYTES = 1000`：对完整 canonical JSON 负载计数；发送前和 JSON 解析前都检查，超限即 fail closed，禁止 IP 分片后仍声称合格。
- 正式主机门要求双向有效 PMTU ≥ 1,048 B；该数值为 1,000 B 应用数据 + IPv6 基本头 40 B + UDP 头 8 B。若实际使用 IPv4，此门仍使用保守的统一阈值。所有隧道封装开销都从有效 PMTU 中扣除；不能确认时不运行。
- 候选证书 canonical bytes 上限 65,536 B；按 384 个原始字节分块，base64 编码后每块最多 512 个字符，最多 171 块。发送端必须对最终 JSON 再量长，任何字段/ID 加长造成超过 1,000 B 时均不得发送。
- `transferId` 是客户端为一次 finalize 生成并持久化的 128-bit 随机标识；重传复用同一值。每个块用 `(studyRunId, trialId, probeId, transferId, sampleIndex)` 做幂等键。相同键、相同 canonical 内容为幂等重放；相同键、不同内容是冲突，进入 fail-closed。

## 消息枚举

| 请求 | 响应 | 语义 |
|---|---|---|
| `B0_FINALIZE_BEGIN` | `B0_FINALIZE_BEGIN_ACK` | 固定身份、challenge nonce、client boot、样本数 25、样本序列摘要及 client issuance anchors。服务端将 nonce 唯一绑定到 transfer 和 transcript digest。完全相同重放返回同一 ACK；同 nonce 不同 transfer/digest 拒绝。 |
| `B0_FINALIZE_SAMPLE` | `B0_FINALIZE_SAMPLE_ACK` | 每条消息只承载一个样本，含 1-based `sampleIndex`。服务端校验 index、序号、attempt 和已缓存 probe 对应关系；同 index 同内容幂等，改内容拒绝。 |
| `B0_FINALIZE_COMMIT` | `B0_FINALIZE_COMMIT_ACK` | 客户端声明样本总数和 Begin 中相同的 digest。只有 25 个 index 齐全、严格有序重建后的 `SHA256(canonical_bytes(samples))` 相等且全部样本语义检查通过，才生成候选证书。Commit 重放返回同一证书元数据；不完整时返回精确 `missingSampleIndexes`，不得发证。 |
| `B0_CERTIFICATE_GET` | `B0_CERTIFICATE_CHUNK` | 每次请求一个 0-based 块。响应携带证书哈希、chunk index/count 与 base64 chunk bytes。客户端必须收齐无重复全体块、按 index 拼接、校验 byte length 与 SHA-256、解析 JSON 并确认重序列化后仍为 canonical bytes，最后再校验现有证书 Schema。 |

所有请求/响应使用 `protocol`, `version=clock-implementation-qualification-v3b1`, `studyRunId`, `trialId`, `probeId`, `transferId`, `controlAttempt` 公共字段；所有 JSON 对象为闭合对象。具体字段约束见 `outputs/rdinp-v3b0-finalize-transfer-v3b1/schemas/`。

## 有界性与状态机

```text
NONE --BEGIN(valid)--> OPEN
OPEN --SAMPLE(new or identical replay)--> OPEN
OPEN --COMMIT(missing indexes)--> OPEN + bounded missing list
OPEN --COMMIT(all 25 + exact digest + semantic checks)--> COMMITTED(certificate bytes + digest)
COMMITTED --COMMIT replay--> COMMITTED(same metadata)
COMMITTED --GET(index)--> COMMITTED(same requested chunk)
any state --identity/hash collision or oversized datagram--> REJECTED / fail-closed
```

- 样本缓冲固定最多 25 项；单项必须先满足 1,000 B 整包门。一个 transfer 最多 25 个唯一 sample index、9 次发送尝试/逻辑消息；证书最多 171 个块，每块最多 9 次请求。实现需把并发窗口、排队、重试、持久化、哈希和证书序列化的上界纳入被冻结的 operation deadline 预算，不能把“每个消息 9 次”误报成整个操作只耗 9 个尝试。
- 以当前 v2 的 `RTO=250 ms` 作线长参照而非新计划：Begin、Sample 集合、Commit、Certificate Get 各阶段若并行调度，每阶段 9 个 RTO 为 2.25 s，四阶段通信窗口合计 9 s；剩余期限还必须容纳 server/client work、总线/调度抖动及落盘。此算术是条件预算，不是实时/主机保证。串行逐样本 RTT 会超出 15 s 每证书期限，因此实现不能串行地对 25 个样本各等待完整 9 次超时。
- 冻结一组新计划后，对样本消息及证书块预注册精确最大消息数、重传数、最大总线字节、最大缓冲、deadline 的每项组成和本地终态。未知长度、缺块、重复冲突、截断、哈希不符和 deadline 到期都必须确定性拒绝/终止，且分别有证据行。
- 资源预算：一个最坏样本重试轮里，25 条 SAMPLE 请求最多 `25×922=23,050 B`，25 条 ACK 最多 `25×401=10,025 B`，合计 33,075 B 应用数据。按 250 ms RTO 且暂不扣发送/调度余量，最低有效吞吐分别约为上行 737.6 kbit/s、下行 320.8 kbit/s；若按共享半双工资源预算，合计至少 1.0584 Mbit/s。正式 admission 门需用 `RTO - dispatchSlack - serializationSlack` 作分母，并纳入 IP/UDP/L2/隧道和队列开销；未知或不足则拒绝启动。本数字是由候选线长推导的工作负载门，不是无线链路实测或 6G 保证。
- 字节预算参考 attempt3 的三 trial、`controlAttempts=9` 最坏上界：按当前实测线长，BEGIN/ACK、25 个 SAMPLE/ACK、COMMIT/ACK、7 个 GET/CHUNK 各按 9 次发送，约 408,159 应用层字节/trial（使用每类消息实测最大 canonical 长度保守组合）。这是传输候选上限估算；正式预算须由冻结的 vector generator 重新算出并逐项验证。

## 离线复核的尺寸向量

使用失败包内三个真实客户端 trial、实际 25 个 sample objects、各自真实候选证书和 ID，canonical JSON 实测：

| 类别 | attempt3 旧实现 | v3b1 候选最大值 |
|---|---:|---:|
| 一次性 finalize request | 14,405–14,425 B | 单 SAMPLE 900–922 B |
| 一次性 finalize ACK（嵌完整证书） | 2,940–2,970 B | COMMIT ACK 元数据 627–647 B |
| Begin request | — | 690–710 B |
| Commit request | — | 438–458 B |
| Certificate Get | — | 423–443 B |
| Certificate chunk（384 raw B → base64） | — | 973–993 B |
| 单证书块数 | — | 7 |

测试使用完全相同的 canonical serialization 重建三条旧请求/ACK，字节数与客户端 ledger 精确吻合。当前候选向量均 ≤1,000 B，但这是三个冻结 evidence vectors 上的离线事实，不代替 Schema 输入限制、发送侧最终长度门、PMTU 门和后续全计划边界测试。

## 下一阶段放行门

1. 对八类消息完成闭合 JSON Schema、尺寸上限、枚举和错误矩阵审查；补充 property/mutation tests。
2. 在本地 reference model 测试重放幂等、相同键异内容冲突、乱序/重复/缺失样本、Commit 摘要不一致、乱序/重复/缺失证书块、字节上限、deadline 到期。
3. 为 25 样本 × 3 trial 和最大身份/字符串长度生成最坏 wire-size / message-count / wire-byte 账本；所有边界 ≤1,000 B。
4. 冻结新 `v3b1` manifest、plan、build hashes、host role commands 和无特权/特权门；v2/attempt3 归档只读保留。
5. 仅在上述工作完成后，请用户显式确认新的跨主机运行。不得自动重跑旧脚本。

