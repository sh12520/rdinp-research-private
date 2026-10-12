# 协议候选导航 v30：所选事件与 trace 时间线连接

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。[最终目标](../rdinp-final-goal-v1-20260924.md)、[v29](PROTOCOL-CONFORMANCE-INDEX-v29-20261008.md)与旧证据保留。

[新 Python 时间线合同/接口](../rdinp-v05-trace-event-time-candidate-v1/README.md)连接固定 plan、两/四阶段 flow、indexed loss、旧 trace/history，以及每个请求发送、arrival、响应发送/接收的提供时刻。所选具体 response receive 必须等于 phase completion，并严格早于阶段 deadline；未选中晚到记录保留，不推断其资源效果或 latch。

[实际本地证据](../rdinp-v05-trace-event-time-candidate-v1/local-run-v1-20261008.json)：7 unit / 4.034588 s / exit 0，51 记录（11 接受、40 拒绝），275 来源 pins 前后不变，35 原 indexed-loss + 36 原 trace/history 调用完整保存。旧 trace 有效而所选 receive 时刻脱离的反例已拒绝；C 超界、非 R 节奏、500 ms 未选中晚到作为有效但假设不成立的有限观测保存。

新 timeline 尚无独立 Node 对照或 SQLite 资源连接。21 资格字段 false；提供的共同 clockOrigin 标签和算术时限不等于真实 shared-clock、网络硬界或及时成功。下一本地步骤为独立时间线对照及资源身份连接，lease 尾部资格仍缺。

D7 新操作域桥接仍待负责人决定，D1–D11、真实 D/Rmax/C 与正式跨主机资格未取得。无生产 Schema/枚举改动、远端、正式实验、部署、sudo/namespace 或旧实验重跑；V0.4 勘误有效，D7 候选不称获批冻结，完整目标未完成。
