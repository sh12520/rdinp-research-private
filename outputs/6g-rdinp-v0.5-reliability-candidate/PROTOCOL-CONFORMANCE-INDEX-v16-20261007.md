# 协议候选导航 v16：D7 本地执行结果身份接入

2026-10-07。状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)和
[索引 v15](PROTOCOL-CONFORMANCE-INDEX-v15-20261007.md)保留，不改写旧结论。

## 本轮新增且独立验证

[D7 隔离执行结果候选](../rdinp-v3b0-d7-executor-candidate-v1/README.md)
实际调用旧本地 raw-ledger builder，传入完整 claim、不删除 stratumId/faultStratumId，
比较完整 claim digest，并在 closed execution row 中保留七字段身份和来源。
聚合至既有 v3 evaluation，缺失 block 保留 MISSING_EVIDENCE 及完整计划分母。
错误来源、重复/缺失身份、重编码后的非法 block、错误 verdict、资格提升均 fail closed；
不借用旧 FROZEN registry resolver，不修改生产 Schema 或枚举。

[本轮报告](../rdinp-v3b0-d7-executor-candidate-v1/test-report-v1-20261007.json)：
**10 项 / 10.779 秒 / exit 0 / OK**，包括实际 Node identity 审计的 1 个接受、
2 个拒绝进程；Node 不重算 raw-ledger 执行或 timing metrics。
原始账本仍缺少这两个身份字段，因此新增外层只证明已注册声明透传，
不证明故障分层实际执行、样本独立性、执行真实性或生产迁移完成。
child diagnostics 可以被调用者自洽重编码；hash/Schema 门禁不是执行签证。

原目录的 [513 项完整回归快照](cross-runtime-signed-trace-resource-test-report-v4-20261007.json)
未重跑、未修改；其 132 个 pins 与 D7 v3 历史 7 个 pins 复核未变。
不能把本轮独立 10 项加作一次“完整 523 项”；历史 D7 22 项也未重跑。

## 仍开放的边界

旧 latency 指标止于 semantic decision，不能冒称
[待决 R2+L2 截止语义](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)已实施或获批。
不自动选择 D11 RTO 生命周期 B、服务器 S1，也不把 V0.5 INTENT 映射为 V3-B0 PROBE。

[D7 迁移清单](../rdinp-v05-d7-executor-identity-migration-candidate-v1-20261007.md)
仍需原始采集字段、fault 执行绑定和统计设计的后续闭合。
D7 v2/v3 均为未获批候选；
[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)
approved/protocolDecisionFrozen/formalHostRunAllowed 均 false。
D1–D11、真实 D/Rmax/clock/trust/capture/resource、多方与正式跨主机资格仍未满足。
[V0.4 双向丢包勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)仍有效。

下一步仅推进本地原始账本身份候选或独立 execution-row 对照，不跨越科学主张、
批准、生产采集或远端权限门禁。本轮无远端、部署、端点/relay/正式实验、
sudo/namespace；全目标仍 active，不能以本地绿灯宣布完成。
