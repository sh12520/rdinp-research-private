# 协议候选导航 v25：三流关联的 Node 跨运行时检查

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、[索引 v24](PROTOCOL-CONFORMANCE-INDEX-v24-20261008.md)及全部历史证据保留。

[新增独立关联实现](../rdinp-v05-phase-flow-node-candidate-v1/README.md)不调用 Python，复用固定 Node 解析/JCS、消息 Schema、阶段预算工具，自行校验单操作阶段的请求历史、请求响应对和三流完整 bytes/索引。

[实际记录](../rdinp-v05-phase-flow-node-candidate-v1/local-run-v1-20261008.json)：6 项 unit / 10.389493 s / exit 0，failure/error/skip 均 0；69 次实际 Node 调用，203 来源 pins 前后相同。11 个成功完整输出与 Python 的排序 JSON bytes 一致，42 个拒绝决定及 false 门禁一致，8 个私有依赖读入漂移拒绝，8 个 CLI 封装错误 exit 2。保留全部子进程 stdin/stdout/stderr bytes，不宣称全部 JSON 语言等价；报错措辞不比较。

这是本地有限向量一致性，不是真实网络或四阶段协商完成证据；解析器/Schema/plan 工具被复用，不冒称所有代码独立从零实现。共用输出中的 Python 源 hash 是合同参考，不是 Node 执行认证。捕获/收发/验签/deadline/资源/硬时域/完整资格/冻结/运行授权均 false。

[操作域待决卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)仍未选，D7 新操作域登记分支保持停止。D1–D11、真实 D/Rmax/C、跨主机与资源权威未取得；[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)有效。

无历史实验重跑、远端/端点/部署/sudo/namespace；原生产 Schema/枚举未改，最终完整目标未完成。
