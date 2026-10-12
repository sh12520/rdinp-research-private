# 协议候选导航 v7：所有所给请求历史关联

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。最终目标保持
[完整目标](../rdinp-final-goal-v1-20260924.md)，需求缺口仍见
[索引 v3](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)。本导航增量替代
[索引 v6](PROTOCOL-CONFORMANCE-INDEX-v6-20261007.md)，不覆盖历史。

新增 Python `signed_client_history_v1.audit_signed_client_history_bytes` 与独立
Node `signed_client_history_node_v1.auditSignedClientHistory`，将选中签名前缀与
每阶段所给原字节请求历史联合检查。见[历史合同](SIGNED-CLIENT-HISTORY-CANDIDATE-v1-20261007.md)
与[本轮报告](signed-client-history-test-report-v1-20261007.json)。全部请求条目
重新验签；相同 attempt 原字节不可变、新 attempt 连续且身份唯一、每次重复
发送占预算、选中 wire 必须实际出现在**所给**序列中。外层失败不输出本地
提交/拒绝候选，不能拿嵌套 prefixAudit 成功替代完整关联门禁。

本层只扩大到所有所给请求，没有非选中响应/独立来源/时钟/真实客户端。
historyBinding 通过不等于实际 requestAttemptHistoryVerified；所有真实资格
仍 false，remoteResourceOutcome=UNKNOWN。下一项本地可测工作是把所有所给
到达请求和逐次响应签名接入关联边界，不预设传输完整性或一请求一响应事实。

D7 七字段 claimId/operationClassId/stratumId/runtimeStratumId/faultStratumId/
claimMetric/independentBlockId 的 registry→plan→evaluation 本地链保留，v2/v3
未获批冻结；真实 builder/ledger/aggregator 与独立统计 block 仍未关闭。
[负责人输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍未 approved/
frozen/formalHostRunAllowed。D1–D11、在线错误/过期 INTENT/时间合同前像、
可信 nonce、恢复窗口、拓扑及真实 D/Rmax 继续等待选择或证据，不用工具默认
上限或样本最大值代替。V0.4 Day60 的单向初始丢包不能证明一般双向保证。

本轮未修改生产 Schema/枚举、旧规范或原始证据，没有远程部署、端点/relay、
正式矩阵、sudo、network namespace 或实验重跑。目标仍 active。
