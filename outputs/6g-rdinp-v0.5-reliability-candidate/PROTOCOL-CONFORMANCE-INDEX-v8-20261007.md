# 协议候选导航 v8：所有所给到达请求与响应关联

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。目标仍为
[完整目标](../rdinp-final-goal-v1-20260924.md)，逐项缺口见
[索引 v3](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)。本导航增量替代
[索引 v7](PROTOCOL-CONFORMANCE-INDEX-v7-20261007.md)，历史文件均保留。

新增八参数 Python/独立 Node `signed_client_exchanges_v1` /
`signed_client_exchanges_node_v1` 纯输入入口，详见
[逐次响应合同](SIGNED-CLIENT-EXCHANGES-CANDIDATE-v1-20261007.md)和
[本轮报告](signed-client-exchanges-test-report-v1-20261007.json)。它重新核验全部
所给到达消息对，要求每个请求 occurrence 至多一次到达、每次到达恰一响应、
选中完整对确切原字节存在、每阶段回复稳定、不同消息身份不冲突。重复相同
原字节仍按 occurrence 计费，输入内部映射不是实际发送或丢包证明。

没有客户端选中响应时，服务器签名陈述也不推进客户端；内层成功不能绕过
外层失败。remoteResourceOutcome=UNKNOWN，knownTerminal/publication/effect/
真实发送/时间/丢包/资源/来源资格均 false。下一项本地工作可与已有 drop/
trace/资源档案联合验证，不能把自填时间、drop 标签或 SQLite 快照当来源证明。

D7 七字段 registry→plan→evaluation 本地身份链保留，v2/v3 未获批准冻结。
[负责人输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍未 approved/
frozen/formalHostRunAllowed；D1–D11、真实 D/Rmax、独立统计 block、线上冲突
错误/过期 INTENT/时间合同前像、信任/nonce、恢复窗口和多方拓扑分支继续等待
选择或证据。V0.4 Day60 的单向初始丢包不能外推一般双向连续丢包保证。

本轮未改生产 Schema/枚举、旧规范或原始证据，无远端/端点/relay/正式矩阵/
部署/sudo/network namespace/实验重跑。完整目标保持 active，不冒称协议发布。
