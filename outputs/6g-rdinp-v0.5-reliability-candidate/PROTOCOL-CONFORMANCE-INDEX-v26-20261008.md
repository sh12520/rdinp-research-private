# 协议候选导航 v26：两/四阶段消息语义与三流记录组合

2026-10-08，`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、[索引 v25](PROTOCOL-CONFORMANCE-INDEX-v25-20261008.md)与原证据保留。

[新组合接口及闭合候选证据 Schema](../rdinp-v05-negotiation-flow-candidate-v1/README.md)连接两个拒绝阶段或四个提交阶段的请求 egress、arrival-response mapping、独立响应 egress；所选消息对明确指向提供的到达与响应发送条目。实际完整 transcript helper 校验跨阶段 replay/身份、OFFER/COMMIT/receipt 语义，不把 INTENT/COMMIT operationId 合并。

[实际结果](../rdinp-v05-negotiation-flow-candidate-v1/local-run-v1-20261008.json)：7 unit / 1.272621 s / exit 0，无 failure/error/skip；48 完整字节记录，8 自洽、40 拒绝（含 7 私有依赖读入漂移）；实际单阶段/完整 transcript 函数调用 59/14，202 来源 pins 前后相同。两个未选定业务响应冲突反例逐对/单阶段仍有效，但组合一致性被拒绝。只报告 Python 组合，未宣称新组合已有独立 Node 对照。

17 项资格门禁恒 false；结构 transcript terminal 不是真实终态知识，plan 的时限/lease 数字不是实测硬界。此结构接口不取代旧 recovery/loss/resource/trace 证据接口。下一本地步骤是新组合跨运行时检查及证据连接；生产 Schema/枚举未改，不冻结线上 conflict 终态或 D11 选择。

[D7 新操作域选择](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)仍待负责人，正向登记分支停止。D1–D11、真实运行域和跨主机资格未取得，[V0.4 单方向勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)保留。无远端、正式实验、部署、sudo/namespace 或历史实验重跑；完整目标未完成。
