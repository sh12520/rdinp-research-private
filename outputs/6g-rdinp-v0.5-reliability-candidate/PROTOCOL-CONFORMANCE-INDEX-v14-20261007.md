# 协议候选导航 v14：三分支自动证据入口

2026-10-07。状态仍为 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)和[旧索引](PROTOCOL-CONFORMANCE-INDEX-v13-20261007.md)保留。

新增[自动联合入口 v2](UNIFIED-SIGNED-TRACE-RESOURCE-ENTRYPOINT-v2-20261007.md)：
十二个必需输入保持不变，以原始 trace 终态选择 known resource、recovery
或 INTENT timeout 分支。已知资源必须提供不可变归档，恢复与超时必须显式
None；各路径缺门禁/失败均关闭，不允许单运行时 fallback，也不修改线上终态。

双方一致仍不足以接受：外层重建实际私有输入 graph 的 manifest、digest
和有限 loss 投影，拒绝双方共同指向别的输入或共同错误计数。已知结果完整
投影一次性发布，缺字段不留下部分 candidate。30 项资格保持 false，远端
资源 UNKNOWN，时间来源、实际超时原因和全输入形式化等价未得到证明。

最终定向验证实际 **39 项 / 235.227 秒 / exit 0 / OK**，session 50269。
其中新 V2 11 项、旧 V1 13 项、Python timeout 7 项、独立对照 8 项。
V2 288 次断言：9 known、8 recovery、28 timeout 接受及 243 拒绝；
包含一个 mocked Node 接受的环境序列化探针，不是独立运行时科学证据。
实际 closed timeout runner 的 11 类负例进程均 exit 1、valid false。
[本轮报告](cross-runtime-signed-trace-resource-test-report-v3-20261007.json)
保留开发 11 项失败和测试范围修复，不将其删去或改写为通过。

此前 [502 项全量结果](signed-intent-timeout-cross-runtime-test-report-v2-20261007.json)
已核实实际终态和完整日志，但启动时未包含新 V2、runner 和 11 项测试。
当前目录静态发现 513 项，新全量仅启动一个本地进程：session 66259，
PID 95076，创建 UTC 2026-10-07 10:19:52.732809。
[新 NoClobber 日志](cross-runtime-signed-trace-resource-full-suite-v2-20261007.log)
尚待完整终态；不以 header、无输出、进程消失或之前 502 项宣布通过。
下一次观察续接同一进程，禁止仍存活时重复启动；本轮源码不再修改。

116 个来源/历史证据 hash 已核对，旧 90 项、前置 50 项和 D7 七项
均无漂移。D7 22 项是保留的历史结果，没有重跑、不称获批冻结。
[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)
仍未批准/冻结/授权正式主机实验。后续需处理晚回复时间合同、失效 INTENT、
资源清理/恢复、多方与实际 D7 身份链；涉及新科学/线上语义选择的分支提交
推荐选项后等待决定。真实 D/Rmax 和跨主机资格未取得，全目标尚未完成。
没有远端、端点/relay、正式实验、部署、sudo、namespace 或私钥持久化。
