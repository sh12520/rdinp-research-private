# 协议候选导航 v24：单操作阶段的发送→到达→响应发送字节连接

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、[索引 v23](PROTOCOL-CONFORMANCE-INDEX-v23-20261008.md)和旧证据保留。

[新隔离接口](../rdinp-v05-phase-flow-link-candidate-v1/README.md)
显式连接同一操作同一阶段的调用方三流记录：每个到达指向实际提供的发送 bytes，每个到达对应一条提供的响应 egress，索引及 wire bytes 精确匹配。
原逐消息对/同阶段 helper 可接受不同操作的两对合法消息，不能独立当作单操作完整来源链；新向量复现并拒绝该组合。

[最终本地记录](../rdinp-v05-phase-flow-link-candidate-v1/local-run-v2-20261008.json)
10 项 unit / 0.305645 s / exit 0，无 failure/error/skip；192 来源 pins 前后相同。
32 flow 向量 7 自洽/25 拒绝，含 5 项受控来源读入漂移；实际原 Python helper 调用 20+16，未换假结果，未宣称独立实现对照。全套历史测试不重跑、不合并计数。

字节记录逐项计费，重复到达不按 distinct attempt 折叠，缺响应 egress/复用索引/跨操作/错误原始 bytes 均拒绝。
输出仍明确 false：真实捕获/完整性/收发/验签/时限/资源/执行认证/资格/冻结/实验许可。wire SHA 不等于 signed request JCS SHA。
这是 V0.5 内部候选组合审计，未推进未批准的 D7 新登记桥接；不改原协议/生产 Schema/枚举。

[操作域待决卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)
仍待选择；[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json) false。
真实 D/Rmax/C、跨主机、资源权威与 D1–D11 门禁未关闭，
[V0.4 单方向勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)有效。
无远端/端点/正式实验/部署/sudo/namespace；完整目标 active，未完成。
