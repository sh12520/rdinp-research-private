# 协议候选导航 v28：事件索引绑定双向 loss

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。[最终目标](../rdinp-final-goal-v1-20260924.md)与[索引 v27](PROTOCOL-CONFORMANCE-INDEX-v27-20261008.md)及原始证据保留。

[新候选合同与接口](../rdinp-v05-indexed-flow-loss-candidate-v1/README.md)连接两/四阶段三流、每条实际发送形状的 loss 位、selected arrival/response egress。相同 bytes 不再替代具体发送索引；响应 loss 依 responderEgress 顺序连接。严格沿用旧无网络复制 profile，没有擅自冻结复制/放大模型。

[本地运行](../rdinp-v05-indexed-flow-loss-candidate-v1/local-run-v1-20261008.json)：8 unit、41 bytes 记录（8 接受/33 拒绝）、24 原组合和 31 原 loss helper 调用，exit 0；257 来源 pins 前后相同。请求/所选响应的同 bytes 别名负例明确拒绝；B=2 下连续三丢包作为自洽但超界的有限观测保存。19 资格字段全部 false。

没有新适配器 Node 独立对照、不同响应 bytes 重排对照、trace 时间戳或资源 ledger 连接；下一项可验证本地步骤是这些组合边界，不能升级真实网络资格。D7 操作域决定仍待负责人，桥接分支停止；D1–D11 与真实 D/Rmax/C、正式跨主机资格尚未获得。V0.4 Day60 只支持单方向初始丢包，[原勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)不变。

仅新候选本地单位验证与保存证据复核：没有生产 Schema/枚举改动、远端、正式实验、部署、sudo/namespace 或旧实验重跑。完整目标尚未完成。
