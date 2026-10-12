# 协议候选导航 v10：同归档签名—trace/loss—资源投影跨运行时

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[最终目标](../rdinp-final-goal-v1-20260924.md)、[全部义务与缺口](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)
不缩小；[前轮索引 v9](PROTOCOL-CONFORMANCE-INDEX-v9-20261007.md)保留。

本轮新增独立 Node 十二参数联合入口和 Python 五参数同归档重放入口，
详见[候选接口合同](SIGNED-TRACE-RESOURCE-CROSS-RUNTIME-CANDIDATE-v1-20261007.md)。
对已知提交/拒绝，两端必须用相同不可变归档的资源投影及同组消息、标签，
不能合并两个时刻各自成功的快照。对恢复态，两端比较同组原始输入而不读取
资源归档；后来服务器已知效果不能升级客户端 UNKNOWN。

Node 独立验签/trace 算术/有限丢包/资源投影，不调用 Python；它不执行 SQLite，
`atomicSnapshotBindingVerified=false` 和 `nodeResourceSnapshotReplayEquivalent=false`
不提升。所有真实来源、时钟、效果、未来丢包、准入及发布资格保持 false。

[本轮专项与回归记录](signed-trace-resource-cross-runtime-test-report-v1-20261007.json)
保存实际失败、夹具修正、最终专项结果和尚在运行的目录回归，未结束不宣布通过。
[前轮 Python 最终报告 v2](signed-trace-resource-evidence-test-report-v2-20261007.json)
为 462 项通过（888.644 秒），在本轮新增代码之前启动；不冒称包括新增项。
测试计数不能相加成独立科学样本或实际网络资格。

D7 v2/v3 七字段无损链候选不称获批冻结；历史 7 个 pin 再次核对不等于重跑
正式矩阵。权威[负责人输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)
仍未批准/冻结/允许正式主机运行。D1–D11、真实 D/Rmax、信任/nonce、时间
合同前像/时钟桥、线上 PROBE 冲突、失效 INTENT、恢复/清理硬界、多方拓扑、
实际 D7 builder/ledger/aggregator 和独立 block 定义继续开放。

本轮没有生产 Schema/枚举/旧快照/原始证据变更，没有远端、部署、sudo、
namespace、端点/relay 或正式实验。下一步先收取当前唯一全量回归句柄的实际
终态并重查源码 pin；其后可推进同输入双运行时 fail-closed 调用接口及尚未联合
的有限超时证据分支，但不能擅自决定线上政策或假设真实参数。完整目标未完成。
