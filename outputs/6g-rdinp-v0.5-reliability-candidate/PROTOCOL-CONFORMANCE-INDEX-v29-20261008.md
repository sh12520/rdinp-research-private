# 协议候选导航 v29：事件索引 loss 的独立跨运行时验证

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。[最终目标](../rdinp-final-goal-v1-20260924.md)、[v28](PROTOCOL-CONFORMANCE-INDEX-v28-20261008.md)与历史证据保留。

[新独立 Node 候选](../rdinp-v05-indexed-loss-node-candidate-v1/README.md)复用固定独立 Node 组合审计，独立计算请求发送索引、arrival、响应发送顺序、loss 位、所选具体响应和最大丢包段。不调用 Python；Python SHA 与 original* 输出名仅为共用合同引用，内容在 Node 自行产生。

[实际验证](../rdinp-v05-indexed-loss-node-candidate-v1/local-run-v1-20261008.json)：7 unit / 19.984829 s / exit 0；86 次实际 Node 调用，266 来源 pins 前后相同。16 成功输入完整嵌套输出与 Python 一致，35 拒绝决定一致；19 私有依赖读入、10 CLI、6 API 负例全部拒绝。补齐不同响应 bytes 在两/四阶段的重排与丢包位绑定，及 9 次同 attempt 实际发送/连续丢包重置/36–72 数据报边界。

本次仅完成新 loss 连接的有限跨运行时证据；没有 trace 时限、资源 ledger 或真实端点连接。19 资格字段保持 false。下一本地步骤是具体所选事件与 trace 身份/时间戳的组合合同，再与资源效果连接；不能声称真实时钟、硬界或 lease 尾部资格。

D7 新操作域桥接分支仍待负责人；D1–D11、真实 D/Rmax/C 与正式跨主机资格尚未取得。D7 候选不称获批冻结，V0.4 勘误不变。没有生产 Schema/枚举改动、远端、正式实验、部署、sudo/namespace 或旧实验重跑；完整目标未完成。
