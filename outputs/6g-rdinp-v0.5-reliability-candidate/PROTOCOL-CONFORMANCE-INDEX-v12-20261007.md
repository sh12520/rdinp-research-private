# 协议候选导航 v12：INTENT 超时证据子集

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)不变，
[前轮索引](PROTOCOL-CONFORMANCE-INDEX-v11-20261007.md)及全部历史证据保留。

上一版自动双运行时联合入口的同一全量进程已经结束：487 项，823.009 秒，
exit 0、OK。实际 session 32932 终态输出已观察，88 项历史 pin 与 D7 七项
pin 再查无变化。见[新版本最终报告](cross-runtime-signed-trace-resource-test-report-v2-20261007.json)。
原始 PowerShell transcript 未覆盖全部 native unittest stdout；实际有数字
exit marker 与结束页脚，但没有 unittest summary。报告明确记录这一限制，
不把仅有 exit marker 的日志当作 487 项通过的独立证明。本次通过依据实际
live handle 终态输出，未重启同一进程、未覆盖日志或先前 checkpoint。

本轮新增[INTENT 超时签名证据候选](SIGNED-INTENT-TIMEOUT-EVIDENCE-v1-20261007.md)：
十一项输入，无资源快照/ledger 参数；检查初始或 replay 的 pending INTENT、
之前 selected 决策、全部提供请求/回复签名、精确发送/到达多重集、有限双向
loss 标签与现有截止时间算术。仅支持最后阶段无提供送达回复的子集。
独立[7 项专项报告](signed-intent-timeout-evidence-test-report-v1-20261007.json)
证明新增 Python 候选，不纳入更早启动的 487 项回归范围，不合并声称一次
494 项全目录通过。现有生产 Schema/枚举和旧联合入口没有改变。

超时仅是提供 trace 的本机分支标签；有限 loss 序列满足界也不证明实际
及时回复、完整捕获、未来硬界或超时真实原因。`actualTimeoutCauseEstablished`
与 `nodeIndependentTimeoutJoinVerified` 都 false；资源结果仍 UNKNOWN。
Node 在新专项中仅作内存签名器，不算独立超时实现。30 项资格 false。

下一项安全本地工作：独立 Node 实现同输入超时 join，覆盖四种签名组合、
初始/replay、错误身份/时序/丢包标签、非 selected 签名与 manifest 负例，
再用新版本自动联合接口接入。晚到但已送达的最终回复需要版本化收件时间
合同；不得靠现有无收件时间的输入推断及时性或选择新的线上终态。

负责人[记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍未批准/冻结/
允许正式主机运行，D1–D11 未关闭。D7 v2/v3 未获批冻结、实际身份链实现与
统计参数、真实 D/Rmax、可信时间合同、线上 PROBE 冲突、清理硬界、多方
协议和正式跨主机资格仍开放。V0.4 单方向初始丢包不升级为双向保证。
全目标未完成，继续本地工作；不启动远端、端点/relay、正式实验或部署。
