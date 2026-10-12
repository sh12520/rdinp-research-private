# 协议候选导航 v15：完整回归、截止决策与 D7 接入缺口

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)与
[旧索引](PROTOCOL-CONFORMANCE-INDEX-v14-20261007.md)保持原样。

## 当前完整本地回归

[最终报告 v4](cross-runtime-signed-trace-resource-test-report-v4-20261007.json)
保存原 session 66259/PID 95076 的实际终态：**513 项 / 957.482 秒 / exit 0 / OK**，
无失败/错误/skip。原进程没有重启，启动时的测试源码未修改。
[NoClobber 完整日志](cross-runtime-signed-trace-resource-full-suite-v2-20261007.log)
核实唯一 anchored Ran/OK/numeric exit marker/transcript footer，原 PID 已不存在。
132 个本轮及历史来源 hash 核实无漂移；保留
[未结束时的 checkpoint v3](cross-runtime-signed-trace-resource-test-report-v3-20261007.json)
和之前 502/487 项的独立快照，不覆盖历史结果。

39 项联合定向结果仍独立保存；513 项包含新版三分支自动入口。
288/239/59/43 是断言或有限合成比较计数，不是独立科学样本；包含 mocks
合同控制和一个接受的环境序列化 mock，不能冒称全输入证明或真实资格。
[入口 v2](UNIFIED-SIGNED-TRACE-RESOURCE-ENTRYPOINT-v2-20261007.md)统一
known resource/recovery/INTENT timeout，仍不关闭时间/资源来源和生产合同。

## 晚回复：待负责人明确的 R2+L2

[截止待决卡 v2](LATE-REPLY-RECEIPT-TIME-OWNER-DECISION-v2-20261007.md)
区分 ingress、完整验签/关联/语义裁决和唯一原子 latch。
推荐 R2+L2 的下一版候选：验证/裁决后在阶段截止前唯一锁存；整体终态发布
仍需总截止和 V_R/V_C。这不自动选择 D11 的 RTO 生命周期 B 或服务器 S1。
[三事件有限反例](late-reply-receipt-time-boundary-probe-v2-20261007.json)
35 个 ordered toy cases 中，9 个在 semantic 与 latch 截止判定上不同，
Python/Node exit 0；不是实际 clock、锁、并发或主机证明。
此分支仍待负责人明确范围，不扩展当前 timeout 接受域或线上消息/终态。

## D7：旧执行器不能直接消费七字段身份

[兼容检查](../rdinp-v05-d7-executor-identity-compatibility-audit-v1-20261007.json)
实际调用旧聚合器的 wrapper gate：三字段 key 通过形状门禁，
七字段直接拒绝。空 evaluation 只为隔离 key 形状，不代表 block 已通过。
旧 closed block Schema 与 builder 不输出 stratumId/faultStratumId。
不能删字段做“兼容”，也不能用候选 chain 历史 22 项宣称实际执行器迁移完成。

[最小迁移清单](../rdinp-v05-d7-executor-identity-migration-candidate-v1-20261007.md)
列出 registry、plan、原始执行账本、builder/block、evaluation、aggregator
必须一致携带七字段的范围。下一步只做隔离本地 pass-through 候选及负例，
生产同步/科学 claim/source-stratum/M/N/独立性仍需要负责人决定。
不将 V0.5 INTENT 与 V3-B0 PROBE operationClass 未声明地映射。

晚回复和 D7 两组新诊断不算在 513 项 unittest 中。D7 v2/v3 均未获批冻结，
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍为 false。
D1–D11、真实 D/Rmax、clock/capture/trust、资源清理与多方合同、正式跨主机
资格仍开放；全目标未完成。没有远端访问、端点/relay/正式实验、部署、
sudo/namespace，也没有测试私钥落盘或输出。
