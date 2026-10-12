# 协议候选导航 v13：独立 Node INTENT 超时 join

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、
[之前索引](PROTOCOL-CONFORMANCE-INDEX-v12-20261007.md)与原始证据保留。

新增[独立 Node 超时审计及同输入对照](SIGNED-INTENT-TIMEOUT-CROSS-RUNTIME-v1-20261007.md)。
最终专项实际 15 项，70.039 秒，exit 0、OK；包含 Python 7 项和跨运行时
8 项。实际 59 组比较：27 接受、32 拒绝，其中有限 Q 界和 S 界各一例不
成立但证据仍接受。另含 Node 全部 13 依赖漂移、8 原生输入控制、原始
Buffer/标签私有副本探针；这些不是额外独立科学样本。参见
[本轮报告](signed-intent-timeout-cross-runtime-test-report-v1-20261007.json)。

双方对相同 caller 原始字节、身份、全部请求/回复及 loss 标签审计并比较
manifest；Node 不调用 Python/SQLite。最后 pending INTENT 无提供送达的
回复子集保持与之前 Python 一致。不同 raw trace 布局保留不同 manifest，
严格拒绝重复键、非法 UTF-8、浮点数、unsafe integer 和孤立 surrogate。
资源结果仍 UNKNOWN、known candidate 空、30 项资格 false，不证明实际
超时原因、时间/资源/捕获/未来链路界或已完成清理。

新目录回归只启动一个进程（session 1334，PID 95492，创建 UTC 09:55:47），
当前尚未观察终态，不宣布通过。使用新 NoClobber transcript，并将 native
stdout/stderr 经 host 输出记录，以修复上一日志未保留 unittest summary 的
可观测性缺口；实际记录完整性须结束后再核实，不以 header 或空日志判通过。
之前 487 项回归不覆盖新增超时模块，新专项不替代新目录回归。

后续先等待同一实际进程结束并保存新版本报告，再用新自动联合入口接入
INTENT 超时分支，同时复验已知资源/恢复分支；旧入口版本不修改。晚到但
提供送达的最终回复仍需要版本化收件时间合同或负责人选择，不能无依据
推断及时性、真实硬界、清理结果或新线上拒绝终态。

负责人[记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)未批准/冻结/
允许正式主机运行。D1–D11、D7 实际身份链执行器、D/Rmax 硬界、多方及
清理合同、正式主机资格仍开放。D7 v2/v3 不称获批冻结；V0.4 的单方向
初始丢包原始证据不升格。没有改生产 Schema/枚举、远端访问、端点/relay、
正式实验/部署/sudo/namespace，没有私钥持久化或输出，全目标未完成。
