# 协议候选导航 v11：双运行时同输入联合入口

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、[逐项义务与缺口 v3](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)
保持原范围；[前轮索引 v10](PROTOCOL-CONFORMANCE-INDEX-v10-20261007.md)和所有旧证据保留。

新增[联合本地入口](UNIFIED-SIGNED-TRACE-RESOURCE-ENTRYPOINT-v1-20261007.md)，
必需十二参数；最后参数为相同资源归档 bytes 或恢复分支的显式 None。
自动执行同输入 Python 审计与独立 Node 子进程，再比较 manifest、签名/全部
到达回复、历史/前缀门禁、时序/有限丢包和已知态资源投影。任一失败、无 Node、
不完整/矛盾结果或资格抬高均拒绝；外层再从私有实际输入重算 manifest，
不把两个相同但指向别的调用者的子结果当作联合证据。

已知提交/拒绝使用同一不可变归档；恢复不用后来已知快照升级 UNKNOWN。
Node 不执行 SQLite，原子快照/全输入等价/真实来源、时间、资源和未来丢包
资格均不升级；外层 30 项资格明确 false。此接口是本地参考验证，不是线上
请求准入或正式资源执行 API，不增加任何生产消息枚举。

[本轮报告](cross-runtime-signed-trace-resource-test-report-v1-20261007.json)记录
25 项最终专项（13 项新入口、12 项前置入口）、联合断言/比较、探针错误和
过程证据缺失处置，以及正在运行的目录回归。用不可覆盖的原始 transcript
保存长回归输出；未结束不宣布通过。前置接口的
[最终 474 项报告](signed-trace-resource-cross-runtime-test-report-v2-20261007.json)
没有覆盖本次新增自动联合入口，不混淆版本或统计样本。

D7 registry→plan→evaluation 七字段候选检查和历史 pin 保留；v2/v3 不称
获批冻结，实际 builder/ledger/aggregator、独立 block 与负责人统计参数尚未
闭合。权威[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)
仍未批准/冻结/允许正式主机运行。D1–D11、真实 D/Rmax/C、可信时间合同
前像/时钟桥、线上 PROBE 同 attempt 冲突、失效 INTENT、恢复/清理硬界和
多方拓扑等待决定/证据；V0.4 单方向初始丢包证据不升为一般双向保证。

下一步先从当前全量回归实际进程/日志确认终态并重查源码，保存新版本最终
报告，再补 `ASSUMPTION_BOUND_EXCEEDED` 的全部消息/有限发送联合证据，
不把单层 trace 超时通过误当作已实现整个确定性协议。上述安全本地工作可
继续；依赖科学主张/线上语义选择的分支继续停止。全目标未完成。

本轮无生产 Schema/枚举/旧规范/原始证据覆盖，无远端、端点/relay、正式
实验、部署、sudo 或 namespace。本地测试复验不算正式实验授权。
