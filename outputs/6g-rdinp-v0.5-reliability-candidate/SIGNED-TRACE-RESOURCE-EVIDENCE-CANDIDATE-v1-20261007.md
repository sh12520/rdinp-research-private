# 签名消息、有限 trace/loss 与资源快照联合入口 v1

2026-10-07。SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED。增量合同，保留
[既有资源联合入口](COMPLETE-NEGOTIATION-EVIDENCE-CANDIDATE-v1-20261006.md)与
[签名逐次响应入口](SIGNED-CLIENT-EXCHANGES-CANDIDATE-v1-20261007.md)原字节。
不是线上端点、nonce 门禁、资源控制器或真实时钟服务。

## 十二参数接口

Python signed_trace_resource_evidence_v1.audit_signed_trace_resource_evidence_bytes：

```text
plan raw bytes, trace raw bytes, selected phase pairs,
request histories, request drop lists, arrival/response histories,
response drop lists, caller key-roster raw bytes,
expected negotiation id, initiator id, responder id, ledger
```

参数与同一组原始消息复用到各入口，不接受调用方预先算好的 valid=true、
签名检查结果、trace 审计或资源审计对象。全部所给请求（含标记 dropped 的请求）
和所给逐次响应重新经过签名入口，再与同组 trace、drop 标签和快照核对。
二十九项真实资格恒 false，remoteResourceOutcome 恒 UNKNOWN。

组合先把所给容器复制为有界的私有嵌套 tuple 图；各层与 manifest 仅使用这份
图及不可变原 bytes。容器要求确切内置 list/tuple，不执行子类覆盖的迭代方法。
调用方在验签后改写原响应或 drop 列表，不能替换组合后续核对/记录的证据。
这不是对调用方线程、输入复制期间或输入来源的原子快照认证；复制完成的图
仍须完整通过所有关联门禁。SQLite 快照则在资源层另行获取并标记其版本。

输入 trace 需 bytes、至多 2 MiB、严格 JSON 和 scalar Unicode/safe-integer
JCS 可表示性；trace 排版不要求 canonical，其原字节摘要仍不同。每阶段 drop
列表须与对应 request/arrival occurrence 等长、至多 289 个严格 bool；
整数 0/1 不替代 bool。继承的消息、历史和 roster 限额/Schema/身份检查继续生效。
这些是本地工具限额，不是无线/时延/处理硬界。二十五项直接依赖 pin 覆盖新增
组合中的历史消息、签名、trace、丢包、账本和快照候选来源；不证明进程或构建。

## 同一证据段，而非分离的成功位

1. 签名交换入口重新检查所有所给消息、期望双方身份、每次到达恰一条响应、
   精确 occurrence 多重集上限和选中对原字节、稳定业务体及跨消息身份。
2. 既有 trace/loss 入口检查选中消息摘要、阶段/计数/自填时间算术、每条 request
   drop 与确切到达多重集、每条 response drop 与选中响应可交付列表。客户端
   选中回执若被全标记 dropped，签名本身成功也不能让组合成功。
3. 已知提交/拒绝再调用原资源联合入口，在其一个只读 SQLite 快照内比较所有
   到达逻辑 attempt、选中和非选中响应业务体/上下文、资源行与事件顺序。
   重复相同请求/回复 occurrence 均计入输入成本，持久化 attempt 按逻辑身份
   仅需一行；至多一次资源事件由本地账本一致性检查，不由回复数量推导。

失效的非选中响应签名即使业务体/快照一致，也使组合失败；有效签名且输入
映射正确的非选中 attempt 若缺持久行，也使组合失败。丢弃请求不要求服务端
记录，但仍必须验签。任何层失败，外层不输出候选、manifest 或快照成功位。
内层诊断可以显示较窄范围成功，不能绕过外层失败。

## 已知候选与未知恢复

RESOURCE_COMMITTED/RESOURCE_REJECTED trace 须与签名客户端前缀候选一致，
并提供 ResourceLedger 实例，由旧入口要求已提交、文件型、配置一致的快照。
源连接不能处于活动事务；组合不执行资源 handler、清理、提交或重放写入。
读快照可能是并发写入之前的一版；可重复 manifest 不保证审计后状态不变。

RECOVERY_REQUIRED 只接纳旧 trace/transcript 已支持的恢复形状，明确要求
ledger=None。此时只联合签名消息与有限 trace/loss，不读取资源快照，
localResourceCoRecordConsistent/atomicSnapshotBindingVerified 均 false。
缺 COMMIT 响应时客户端候选仍为 null；trace 的自填 recovery 标签/时间不能
触发客户端超时或形成真实终态。若调用方同时提供后来已提交的服务器 ledger，
组合明确拒绝，不能静默把 UNKNOWN 升级为提交或资源拒绝。

这不是新的线上恢复窗口或拒绝策略。ASSUMPTION_BOUND_EXCEEDED 的完整签名
时钟/事件连接、过期回执、恢复请求 API 与负责人选择仍待闭合；已有签名前缀
候选继续保留更广前缀覆盖，不能拿本入口受支持的证据形状替代最终目标。

## 结果、manifest 与边界

valid=true 只称 localSignedEvidenceChainConsistent 和所给消息验签、trace/loss/
时间数值内部关联通过；已知分支可称本地快照 co-record 一致。有限输入的
requestLossBoundsHeldInGivenTrace/responseLossBoundsHeldInGivenTrace 单独输出；
某方向有限 burst 超界并不自动使真实来源资格变 true，也不必使内部输入无效。
自填时序通过不证明真实 D/Rmax、及时回复、deadline、lease 或效果线性化。

manifest 绑定原 plan/trace/roster bytes、调用方期望身份、各阶段所选与所给
原 wire 摘要、逐条 drop bool，以及已知分支原资源快照 manifest JCS 摘要。
其哈希不是签名认证，也不独立签署 plan/trace/SQLite/drop 标签，不能证明
真实捕获完整性、实际报文次数、发送顺序、资源控制器效果或未来丢包界。

本新增组合仅 Python；既有独立 Node 签名交换入口/归档审计仍分别保留。
nodeResourceSnapshotReplayEquivalent=false；不称本层跨实现形式等价或 Node
运行了 Python SQLite 快照审计。临时单元密钥只驻内存，旧实验/证据不重跑。

专项负例、pin 哨兵、专项/目录回归和历史保持记录见
[本轮报告](signed-trace-resource-evidence-test-report-v1-20261007.json)；
[索引 v9](PROTOCOL-CONFORMANCE-INDEX-v9-20261007.md)为增量导航。
最终范围仍由[目标文件](../rdinp-final-goal-v1-20260924.md)规定，负责人和真实
跨主机资格未替换为本地通过。下一项可测工作为独立运行时的同输入 trace/drop
组合与资源投影核对，随后才能逐项评审外部时间/资源/来源证据门禁。
