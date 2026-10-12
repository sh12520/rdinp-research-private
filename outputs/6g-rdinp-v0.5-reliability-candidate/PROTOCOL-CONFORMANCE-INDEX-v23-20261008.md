# 协议候选导航 v23：提交租约尾段反例与证明义务

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`；
[完整目标](../rdinp-final-goal-v1-20260924.md) 与 [索引 v22](PROTOCOL-CONFORMANCE-INDEX-v22-20261008.md) 保持原样。

[独立本地租约尾段审计](../rdinp-v05-commit-lease-tail-audit-candidate-v1/README.md)
将最终租约复查、状态写入、持久完成分开，复现“检查早于到期但尾段跨越到期”的有限反例。
[实际运行 v2](../rdinp-v05-commit-lease-tail-audit-candidate-v1/local-run-v2-20261008.json)
七项 unit / 0.754314 s / exit 0，无 failure/error/skip；192 来源 pins 前后相同。
8 条实际受控 SQLite 路径只有 5 种 timing witness；4 条边界/越界反例持久重开、回执重放与一次效果均可复核；完整 SQLite 字节快照、回执、事件和不变量结果留存。
假时钟推进不是实测硬界、网络实验或科学样本；未重跑历史套件。

必要证明义务 t_final_check+T_commit<server_lease_expiry 需要涵盖权威线性化/持久完成的可信完整尾段硬界。
一次观察或状态/摘要 valid 不证明此硬界；release 的 J+X<=G 也不能替代 COMMIT 尾段。
未新增线上守卫/拒绝码/撤销效果、未修改原模型/生产 Schema/枚举或冻结参数。

[前轮操作域待决卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)
仍停在负责人选择；D1–D11、真实 D/Rmax、外部资源权威/时钟/跨主机资格均保持 OPEN。
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json) false，
[V0.4 单方向勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)仍有效。
无远端/端点/正式实验/部署/sudo/namespace；完整目标 active，未完成。
