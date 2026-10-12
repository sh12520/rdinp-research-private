# V3-B0 Attempt 3 抓包失败根因（只读复核）

日期：2026-09-24  
范围：仅分析已下载并保留的 attempt3 失败归档；没有连接服务器、重跑试验或改动归档。

## 结论

attempt3 的首要失败原因是应用控制报文超过路径 MTU，产生 IPv4 分片；抓包过滤器随后没有保留非首片，严格 PCAP 解码器在首个分片处拒绝整份抓包。这不是“tcpdump 没启动/没来得及 flush”：tcpdump 报告捕获 204、过滤器收到 204、内核丢弃 0，PCAP 本身也包含 204 条记录。

这次运行仍不构成主机资格通过：`capture-summary.json` 是 `valid:false`，报告 `capturedPcapRecords:0`（这是严格解析器接受的业务记录数，不是 PCAP 文件中的原始记录数），且归档中没有 `HOST-SUCCESS` 标记。客户端输出成功不能替代主机侧资格门。

## 证据链

| 项目 | 归档中的证据 |
|---|---|
| 失败归档 SHA-256 | `1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`，与登记值相同 |
| PCAP | 143,458 字节，classic PCAP 2.4，Linux cooked link type 113，204 条记录，无截断记录 |
| tcpdump 计数 | 204 captured / 204 received by filter / 0 dropped by kernel |
| 实际分片记录 | 6 个首片：PCAP index 52、53、118、119、190、191；均 IPv4 `MF=1`、offset=0、总长 1500 |
| 后续分片 | 过滤后的 PCAP 中 0 个非首片；按观测到的 UDP 长度和假设 MTU 1500，六个报文预计合计 38 个 IP 分片，至少 32 个后续分片不在这份 PCAP 中 |
| 抓包过滤器 | `udp port 46071`；非首片没有 UDP 端口字段，因而端口过滤无法匹配它们。这与“仅首片被保留”的结果一致 |
| 解码器 | `common/pcap_evidence.py` 遇到 IPv4 分片即报 `fragmented-ipv4`；摘要在 PCAP packet 52 失败并将有效记录计为 0 |

首片 UDP 长度字段与中继入口日志的方向、应用数据长度一一对应。它们支持报文长度判断，但首片抓包不含完整应用负载，不能由 PCAP 独立重算整包哈希。

| Trial | 请求应用负载 | 返回应用负载 | 假设 MTU 1500 下的 IP 分片数（请求/返回） |
|---|---:|---:|---:|
| `V3B0Q-NO_LOSS-C1` | 14,405 B | 2,940 B | 10 / 2 |
| `V3B0Q-RESPONSE_DROP_2-C2` | 14,421 B | 2,964 B | 10 / 3 |
| `V3B0Q-B2_COMPOSED_WORST-C3` | 14,425 B | 2,970 B | 10 / 3 |

三条请求均为把 25 个样本作为一个 JSON 数组放进 `B0_FINALIZE_REQUEST`；三条返回则在 `B0_FINALIZE_ACK` 中直接携带完整候选证书。使用样本和证书重建 canonical JSON 后，request 长度精确为 14,405 / 14,421 / 14,425 字节，ACK 长度精确为 2,940 / 2,964 / 2,970 字节，与客户端 ledger 的 `payloadBytes` 完全一致。

## 修复方向与边界

1. 新协议版本将 finalize 拆成 Begin、单样本 Sample、Commit，并将候选证书改为有界分块获取；每个 canonical JSON UDP 应用负载在序列化后、发送前强制不超过 1,000 字节，接收端也在 JSON 解析前施加同一上限。
2. 1,000 字节不是对任意路径 MTU 的无条件保证。正式运行仍须冻结并检查双向有效 PMTU 下界至少为 1,048 字节（IPv6 基本头 40 B + UDP 头 8 B + 1,000 B 应用负载）；隧道/扩展头开销应计入有效 PMTU。未知或低于门限时 fail closed。
3. 新捕获器不得仅用 UDP 端口 BPF 丢弃 IP 非首片；诊断捕获要能观察所有 IPv4 UDP 分片。协议资格仍要求零分片，不通过“容忍/拼回分片”把超 MTU 消息算成成功。
4. 失败的 v2 attempt3 证据保持无效且只读。不能通过改摘要、改旧脚本、覆盖旧目录或把 attempt3 重新包装为成功来修复。
5. v3b1 是接口/实现候选，不等于已冻结协议、跨主机资格或确定性时延证明。下一次主机运行需要独立的新包、新 manifest/计划、线长门、回归测试和用户显式启动。

