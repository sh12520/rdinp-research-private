# 双运行时同输入签名—trace/loss—资源联合入口 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[最终目标](../rdinp-final-goal-v1-20260924.md)不缩小；本地可调用候选不是线上
授权、正式互操作/跨主机资格或获批规范。生产 Schema、枚举和旧快照保留。
前置接口见[同归档两端合同](SIGNED-TRACE-RESOURCE-CROSS-RUNTIME-CANDIDATE-v1-20261007.md)。

## 十二个必需输入

`cross_runtime_signed_trace_resource_v1.audit_cross_runtime_signed_trace_resource_bytes(`
`plan_raw, trace_raw, pairs, request_histories, request_drop_histories,`
`arrival_histories, response_drop_histories, bindings_raw,`
`expected_negotiation_id, expected_initiator, expected_responder, resource_bundle_raw)`。

前两个参数和 roster 为不可变原始 bytes；消息不能改成调用方已解析字典或
已通过审计对象。三项预期身份来自调用者，而非从消息自己推导期望值。
请求/到达/响应按[原始十二参数合同](SIGNED-TRACE-RESOURCE-EVIDENCE-CANDIDATE-v1-20261007.md)
给出；所有丢弃/非选中消息都必须通过既有签名和身份合同。

最后参数的分支必须明确：

- 已知提交/拒绝：相同 legacy v1 资源归档的原始 bytes，不接受活的 SQLite
  对象。Python 从该归档重建临时 SQLite 并验签/联合；嵌入的七组原始
  plan/trace/选中对/历史/标签/到达输入必须与此次调用者输入完全相同。
  Node 在独立本地进程中使用同一归档和同组原始输入，检查资源投影，不执行 SQLite。
- 既有恢复态：显式 `None`；Python/Node 两端不读取资源归档，不用后来服务器
  成功把客户端 UNKNOWN 升级。覆盖两阶段 INTENT 权威陈述冲突和三/四阶段
  最后 COMMIT 未获选中响应确认。生成但被所给标签标为丢失的回复不自动成为
  客户端确认。其他 trace 分支仍不假设已有本组合支持。

## 联合通过的条件

原始参数类型/工具字节与次数上限、42 个直接 pin 先检查；本机有界原生
容器先复制到私有 tuple 图。每个子审计、Node 传输和最终 manifest 都从这
同一私有输入图读取。它不是调用者多线程的原子捕获或真实来源证明。

Python 子门禁必须通过；其后才启动独立 Node 门禁。无 Node、进程失败、
超时、坏 UTF-8、重复 JSON key、非整数/非 scalar Unicode 结果、输出超限、
退出码与 `valid` 不一致，以及任一运行时拒绝都使外层失败；无单边成功回退。
进程使用固定的已 pin 本地 runner，`shell=False`，移除 `NODE_OPTIONS`，
Windows 不打开可见窗口；没有文件路径输入、端点、relay 或网络操作。

成功必须比较共同 manifest/digest、终态候选、有限丢包布尔、逐选中/到达
消息哈希、签名/历史/前缀子门禁、全部到达回复检查及消息次数。
既有 Node 资源投影的 Schema/全局账本/事件序/已知 trace/时序/有限丢包
层必须完整通过，并与联合资源 manifest/有限丢包摘要一致。
双方相同摘要本身还不够：外层重新从实际私有输入图构造 manifest，防止
两份相等的子结果共同指向另一个调用者或另一个输入。

所有新门禁都要求真实资格仍为 false：每个原始子结果的 29 项 mandatory
资格字段须明确 false；嵌套出现相同字段也不能为 true、1 或缺省地被提升。
已有 Python 归档及 Node 已知态资源投影暴露的 `archiveSourceAuthenticated`
必须为 false；其他子层不凭空要求不存在的 legacy 字段，但出现时同样不能
抬高。外层始终显式输出 30 项资格 false，包括归档来源认证。

Node 新入口的 `atomicSnapshotBindingVerified=false`、
`nodeResourceSnapshotReplayEquivalent=false` 必须保留；既有资源层
`fullPythonAuditEquivalent=false` 必须保留。legacy v4 没有
`offlineReplayVerified` 字段，不能擅自把缺失字段当成已有合同要求；如果出现
新字段并声称重放则拒绝。以上并不修改旧 Node 源码或协议终态。

## 返回值与限制

`valid=true`、`crossRuntimeAgreementVerified=true` 和
`sameInputEvidenceJoinVerified=true` 仅表示此份有界本地输入在两个候选门禁
交集内通过且明确证据一致。已知态同时有
`pythonSameArchiveReplayVerified=true` / `nodeResourceProjectionBindingVerified=true`；
恢复态二者 false。成功含 `manifest`、`manifestJcsSha256` 和
`agreedSignedExchangeEvidence`。它们不是跨端终态或资源控制器签名证书。

外层错误时这些通过标志均 false，`localTraceTerminal`、
`localPrefixCandidateTerminal` 为空，`localCandidateTerminalDerived=false`，
不输出有效 manifest 或 agreed evidence；子诊断可保留，但不能作为效果准入。
所有路径 `remoteResourceOutcome=UNKNOWN`，
`safeToApplyResourceEffect=false`、`fullProtocolQualified=false`。

有限 burst 超界而内部证据一致，可以 `valid=true` 且相应
`requestLossBoundsHeldInGivenTrace` / `responseLossBoundsHeldInGivenTrace=false`；
这不同于篡改或坏签名被拒绝。30 秒 Node 超时、16 MiB 捕获后输出上限、
116 MiB runner 输入上限与子层工具 caps 不是 D/Rmax 或协议截止时间，
输出捕获后检查也不是操作系统内存隔离。没有全输入形式等价证明。

## 验证与尚未完成

[联合入口单元测试](tests/test_cross_runtime_signed_trace_resource_v1.py)覆盖已知/
恢复、四签名组合、非选中/丢弃消息、有限超界、无 Node、运行时错误、
资格抬高/缺失/嵌套、资源层不完整、两端证据不一致、双方共同伪造调用者
manifest、验签之后原输入图替换，以及 pin/类型/cap 的 fail-closed 行为。
[报告](cross-runtime-signed-trace-resource-test-report-v1-20261007.json)保留真实
探针错误、合同修正和验证范围，不能把尚在运行或输出已不可取得的测试算作通过。
前置两端同归档入口的[最终 474 项报告](signed-trace-resource-cross-runtime-test-report-v2-20261007.json)
不包含本次新增自动联合入口，不混淆版本。

D1–D11、真实 D/Rmax/C/时钟桥、可信时间合同前像、线上 PROBE 同 attempt
冲突和过期 INTENT、恢复窗口/清理硬界、多方拓扑/lease、实际 D7 builder→
ledger→aggregator 与独立 block 仍开放。D7 v2/v3 为候选，不是获批冻结。
`ASSUMPTION_BOUND_EXCEEDED` 的原始全部签名/有限发送联合尚未实现；不能由
已知态/COMMIT 恢复通过外推。下一项安全本地工作应补此真实义务而不替代
负责人决策或真实实验。全目标尚未完成。
