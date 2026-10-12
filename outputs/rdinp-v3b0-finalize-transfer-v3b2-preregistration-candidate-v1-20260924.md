# SUPERSEDED — RDINP V3-B0 v3b2 资格实验预注册候选 v1

Superseded by `rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v2-20260924.md`. This v1 plan predates the exact v3b2 wire-vector ledger and must not be frozen or used for a run.

状态：本地候选，不是冻结计划；没有授权服务器或 Windows 运行。机器可读版本由 [JSON 计划](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v1-20260924.json) 生成。计划 hash 只绑定该候选计划；实现、Schema、宿主机门和最终 package hash 仍需完成后再形成冻结 manifest。

## 固定矩阵

五类条件各做三次重复，共 15 个 trial：

| 条件 | 探测阶段故障 | finalize 阶段故障 | 预期终态 |
|---|---|---|---|
| `NO_LOSS` | 无 | 无 | `COMMITTED` |
| `PROBE_RESPONSE_B2` | sequence 13 的前两份响应丢失 | 无 | `COMMITTED`，目标第 3 次成功 |
| `FINALIZE_GLOBAL_B2` | 无 | 每个请求与 ACK 逻辑组都丢 ordinal 1、2，交付 ordinal 3 | `COMMITTED` |
| `COMPOSED_B2` | 保留原 attempt9 轨迹：请求丢 1,2,4,5,7,8；响应丢 3,6 | 所有 finalize 逻辑消息按 B2 丢前两份 | `COMMITTED`，探测目标第 9 次成功 |
| `ABORT_B2` | 无 | BEGIN 后在首个 SAMPLE 前触发预注册本地资源拒绝；只对 ABORT 请求与 ACK 的 ordinal 1、2 注入丢包 | `ABORTED`，不得产生候选证书 |

每个成功 trial 有 34 个 finalize 逻辑操作（BEGIN、25 SAMPLE、COMMIT、7 GET）；三副本请求和三副本 ACK 共 204 个数据报。负向 ABORT trial 有 BEGIN、ABORT 两个逻辑操作，共 12 个数据报。试验顺序、trialId、目标序列、丢包副本序号和预期总量都写入 JSON 计划。

## 预计聚合计数

- 15 trials、375 个探测序列、12 张候选证书、3 个共享 ABORT 终态、48 个证书生命周期观察。
- 探测：请求入口 387、响应入口 387；响应故障丢 12，响应转发 375。
- Finalize：请求/响应各入口 1,242；请求和响应各丢 414、各转发 828；总计 2,484 个 finalize 数据报。
- relay 总入口 3,258、计划丢弃 840、转发 2,418。
- 在指定端口抓包语义下，预期 PCAP 2,832 条：客户端请求入口 1,629 + 服务端响应转发出口 1,203；`tcpdump captured=received=2832, dropped=0`。

捕获必须含目标 UDP 端口和 IPv4 非首片，以防再出现 v2 的“首片被捕获、后续分片被端口过滤器漏掉”。任何 IPv4 分片都判失败，不以重新组片方式将其算作合格。以上计数是候选网络拓扑的预注册算术；实现完成后仍须用 relay 行为与一条本地向量仿真逐项复算，再冻结。

## 截止与失败规则

四个成功传输 phase 各 800 ms；每 trial 工作截止 18.2 s，共享终态最迟 19 s；15 个 trial 矩阵截止 300 s，host session 截止 360 s。任一 phase 超时、证书不一致、ABORT 未确认、计数/PCAP 不符、分片、drop counter 不符或 host/build identity 不匹配：立即停止并保存失败证据。本候选只允许一次 fresh matrix attempt；失败后不得在同 package 上静默重跑。

安全边界：该实验检验用户态 relay/UDP 应用层，不代表内核网络丢包资格、通用互联网可靠性、UTC 准确性或硬实时 6G SLA。B=2、路径时延、服务率、PMTU 和 endpoint WCET 是必须独立验证的条件，不能由模型测试代替。
