# 协议候选导航 v17：D7 原始行身份合同

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[目标](../rdinp-final-goal-v1-20260924.md)不变，
[索引 v16](PROTOCOL-CONFORMANCE-INDEX-v16-20261007.md)与所有旧快照保留。

## 新增原始 bytes 合同

[D7 原始账本身份候选](../rdinp-v3b0-d7-ledger-identity-candidate-v1/README.md)
提供 42 字段 closed event Schema 和 12 参数字节 audit。
每条原始行携带完整七字段、schedule/registry/plan 与完整 claim hash，
身份和来源均进入自身哈希链 preimage；缺字段不补默认，不投影为旧格式。
校验 client/server 的声明上下文和各自本地时间顺序，不比较跨时钟差值。

[报告](../rdinp-v3b0-d7-ledger-identity-candidate-v1/test-report-v1-20261007.json)
最终 **11 项 / 11.945 秒 / exit 0 / OK**。
[首轮失败](../rdinp-v3b0-d7-ledger-identity-candidate-v1/development-failure-v1-20261007.json)
保留原测试源码和 1 failure：辅助 sentinel 误将 None 改成实际 hash，
修复仅在 helper 采用私有 object，runtime 和原断言未改。
新 raw 格式是 Python-only scoped unit 验证，不冒称 Node 或真实主机通过。

## 当前链的缺口

[execution-row 候选](../rdinp-v3b0-d7-executor-candidate-v1/README.md)的 10 项独立结果
仍基于旧 raw builder；本轮新原始行尚未接入 raw→block→execution-row→evaluation。
下一步是保留完整身份和来源的隔离 builder/block，以及独立运行时复算；
不能删字段重新哈希后伪装旧记录，也不能直接将 syntax valid 当作 scientific PASS。

valid 仅表示原始声明/来源字节/链和内部次序一致。
fault 执行、采样位置、payload join、执行认证、独立性、统计、主机及生产迁移
资格均未成立。旧 latency 终点仍是 semantic decision，
[R2+L2](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)分支待负责人决定。

[513 项全回归](cross-runtime-signed-trace-resource-test-report-v4-20261007.json)、
历史 D7 22 项、execution 10 项和新 raw 11 项不是一次加总套件；
本轮未重跑旧测试，132/7/34 个历史报告 pins 复核未变。
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍全 false；
D7 v2/v3 未获批冻结，D1–D11 和真实 D/Rmax/clock/trust/capture/resource、
正式跨主机资格仍开放。
[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)保持有效。
无生产 Schema/线上枚举修改，无远端/部署/端点/relay/正式实验/sudo/namespace；
全目标仍 active，未以局部绿灯代替完成。
