# 协议候选导航 v22：B0 与 V0.5 操作域兼容性门禁

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md) 与 [索引 v21](PROTOCOL-CONFORMANCE-INDEX-v21-20261008.md) 保留。

[只读兼容性接口与范围](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/README.md)
发现 B0 12 类/24 类型和 V0.5 四阶段零直接匹配。完整 Python/Node 输出相同，审计完成不代表兼容或资格。
[来源审计](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/domain-audit-v1-20261008.json)
的 sourceAuditValid=true、directJoinSupported=false。

[最终本地记录](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/local-run-v2-20261008.json)
10 tests / 6.083371 s / exit 0，无 failure/error/skip；193 来源 pins 前后相同。
23 次实际顶层 Node 调用保存完整字节：预检 17（1 完成不兼容/16 拒绝），旧 block 5（1 B0 对照/4 改名拒绝），parser pin 负控 1。
四阶段负例只有两组不同 raw 输入，不是四次独立协商执行；无本次签名/资源资格测试，也不合并历史计数。

旧 raw messageType nullable string 的结构接受不等于 reducer 的 family admission；新增 class/phase/digest 字段被 closed Schema 拒绝。raw→block→evaluation 现身份链不能外推到未登记的 V0.5 域。
wire SHA 与 JCS SHA、phase/negotiation/phase-plan 来源合同仍未闭合。

[待决卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)
推荐建立独立 V0.5 四阶段候选登记并保留 B0，备选继续并行但不桥接；不实施改名/别名。
正向来源连接分支待负责人决定；D1–D11/真实边界/正式跨主机资格仍未关闭。
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json) false，
[V0.4 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)有效。
无远端/端点/正式实验/部署/sudo/namespace；完整目标 active，不宣称完成。
