# 协议候选导航 v27：两/四阶段三流组合的 Node 独立对照

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、[索引 v26](PROTOCOL-CONFORMANCE-INDEX-v26-20261008.md)和所有原始证据保留。

[新 Node 组合实现](../rdinp-v05-negotiation-flow-node-candidate-v1/README.md)独立检查跨阶段重放、参与者/请求/operation、OFFER/COMMIT/receipt、所有提供的响应业务 body、所选 arrival/response egress/原 bytes；复用固定独立 Node 单阶段审计和解析/Schema/plan 工具，不调用 Python。

[实际运行](../rdinp-v05-negotiation-flow-node-candidate-v1/local-run-v1-20261008.json)：6 unit / 15.392032 s / exit 0，无 failure/error/skip；87 实际 Node 进程调用、210 来源 pins 前后相同。12 成功完整输出（含所有 nested phase audit）与 Python 排序 JSON bytes 一致，51 个拒绝决定和门禁一致；12 项私有依赖读入漂移、8 项 CLI 解析错误、4 项 API 错误全部明确拒绝。全部子进程 bytes 归档，错误文本不比较，不声称所有 JSON 语言等价。

共用 Python source pins 与 originalCompleteTranscriptAudit 字段仅为保留合同，后者由 Node 独立计算，不是执行 Python 的证明。17 项资格仍 false：没有真实捕获/完整性/收发/验签、时限/资源/终态知识/硬界/冻结/运行许可。

三流重复 arrival 自洽不等于满足旧无网络复制的双向 loss profile；下一项本地步骤是成员/multiset、loss、trace、resource 证据连接，不能把局部 true 直接升级。候选数据报、deadline/lease 数字仍非实测。

[D7 操作域选择卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)仍待负责人，登记桥接停止；D1–D11、真实 D/Rmax/C 与跨主机资格未取得，[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)有效。生产 Schema/枚举未改，无远端、正式实验、部署、sudo/namespace 或旧实验重跑；完整目标未完成。
