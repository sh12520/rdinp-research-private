# 签名—有限 trace/loss—同归档资源投影联合候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[最终目标](../rdinp-final-goal-v1-20260924.md)、[完整缺口](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md)
不缩小；[前轮十二参数合同](SIGNED-TRACE-RESOURCE-EVIDENCE-CANDIDATE-v1-20261007.md)、
[测试设计](SIGNED-TRACE-RESOURCE-CROSS-RUNTIME-TEST-DESIGN-v1-20261007.md)和旧报告保留。
本文件不是获批规范、线上端点或科学资格结论。

## 入口与实际覆盖

Python `signed_trace_resource_archive_v1.audit_signed_trace_resource_archive_bytes` 必需五参数：
`bundle_raw, bindings_raw, expected_negotiation_id, expected_initiator, expected_responder`。
只接受既有闭合 v1 的已知提交/拒绝归档。先校验归档 Schema、canonical JCS、
内容哈希和代码 pin，再在临时文件中按四张允许表重建 SQLite；所有插入参数化，
不执行输入 SQL。把从同一不可变归档解出的原始 plan/trace、选中对、请求历史、
到达/回复及丢包标签交给已有十二参数签名联合入口；其资源 manifest 必须等于
该归档的预期 manifest。原始源账本不在这个重放入口中读取。

Node `signed_trace_resource_evidence_node_v1.auditSignedTraceResourceEvidence` 必需十二参数：
`planRaw, traceRaw, pairs, histories, qDrops, arrivals, sDrops, bindingsRaw,`
`expectedNegotiationId, expectedInitiator, expectedResponder, resourceBundleRaw`。
最后一个参数为同一归档的 Buffer，或恢复分支的 `null`，**不是 SQLite 对象**。
直接依赖 pin 检查后，复制有界数组和 Buffer 到私有图，再调用独立 Node 的签名
历史/全部到达回复门禁、闭合共享时钟候选 trace 算术和原始字节多重集/丢包检验。
已知态再调用旧 Node v4 资源投影门禁；归档的原始 plan/trace、每个选中消息、
每次请求/到达/回复、标签与外部所给输入必须完全相同。不能拿归档 A 的资源
成功和输入 B 的密码学成功拼出联合通过。

Python 不通过调用 Node 获得自己的结论；Node 不调用 Python，不创建 SQLite，
不冒称重现 Python 的事务语义。当前没有统一自动调用两个运行时的正式端点。

## 已知态与恢复态

已知提交/拒绝：比较 Python **同归档临时重放**与 Node **该归档投影**的联合
manifest、原始输入哈希、有限丢包布尔、选中候选终态等明确字段。不能把现场
SQLite 在时间 A 的审计通过和另一时刻 B 的归档通过称为相同快照证据。
源账本后来删掉 attempt 时，旧归档仍可内部一致，但现场审计和新导出应失败；
旧归档的来源、时效和真实效果仍未认证。

恢复分支不用 legacy 已知态归档。Python 旧十二参数入口的 `ledger=None` 与
Node 新入口的 `resourceBundleRaw=null` 使用同一组原始输入，覆盖既有两阶段
INTENT 权威陈述冲突，以及三/四阶段最后 COMMIT 请求未被选中响应确认。
实际所给到达可以生成签名回复并被标签标为丢失；它不能自动补成客户端选中对。
提供后来已知的资源归档到恢复分支会失败，不能偷偷提升 UNKNOWN。
不把四阶段完成但冲突的回执或过期 `COMMIT_NOT_APPLIED` 扩展成新的线上恢复
语义；`ASSUMPTION_BOUND_EXCEEDED` 的全消息联合也仍是开放分支。

## 返回值与比较边界

成功返回 `manifest` 和 `manifestJcsSha256`，合同域保持
`RDINP-SIGNED-TRACE-RESOURCE-JOIN-V1-CANDIDATE`，包括原始 plan/trace/调用方
公钥 roster 的 wire 哈希、调用方预期三身份、所给 trace 终态、每次发送/到达
及标签；已知态含旧资源 manifest 摘要，恢复态为 null。
重新计算摘要不等于签名或来源认证。

两端比较的共同字段是本地联合一致性、签名范围、有限 trace/loss 一致性、
候选终态、有限 burst 是否满足以及 manifest；不要求不同实现的诊断文本相同。
任何一个子层失败，外层不得保留已知候选或有效 manifest；不降级到单层成功。
所给有限 burst 超界时，只要内部证据一致，`valid` 可为 true，而相应
`requestLossBoundsHeldInGivenTrace` / `responseLossBoundsHeldInGivenTrace` 为 false。
这不是未来网络满足界的保证。

Node 的 `nodeResourceProjectionBindingVerified` 仅已知态成功为 true；
`atomicSnapshotBindingVerified=false`、`nodeResourceSnapshotReplayEquivalent=false`
始终保留，不模拟 Python SQLite 重放。Python 重放内部的原子只读视图通过也
不意味着原始控制器效果被独立验证。两端 `remoteResourceOutcome=UNKNOWN`；
29 项真实资格/准入布尔全部 false。Node 本地复制总大小 84 MiB 等上限和
测试耗时均是工具边界，不是协议 D/Rmax 硬界或全输入形式等价命题。

## 验证与待决项

[专项测试](tests/test_signed_trace_resource_cross_runtime_v1.py)包含四种签名格式
组合的提交/拒绝、各阶段非选中 attempt 持久化和重排序、重复发送的有限丢包
超界、两类恢复、坏签名/调用方身份/公钥 roster、精确归档输入替换、归档之后
源账本变化、重新计算内容摘要的坏资源行/审计事件，以及调用者 Buffer/标签
在验签后改变的私有输入图防替换控制。单元输入数不等于独立科学样本数。
[本轮报告](signed-trace-resource-cross-runtime-test-report-v1-20261007.json)记录
实际通过/失败、源码 pin 与目录回归范围；未结束的回归不能提前宣布通过。
前轮 Python 联合入口的最终 462 项通过记录于
[独立最终报告 v2](signed-trace-resource-evidence-test-report-v2-20261007.json)，
它在新增本轮测试之前启动，不冒称包含本轮新代码。

D1–D11、真实 D/Rmax、信任/nonce、时钟桥/时间合同前像、失效 INTENT、
线上 PROBE 冲突、恢复窗口/清理硬界、多方拓扑和正式跨主机资格保持开放。
D7 v2/v3 七字段候选无损身份检查不等于获批 registry；真实 builder/ledger/
aggregator 和独立 block 定义尚未闭合。本轮未改生产 Schema/枚举/原始证据，
没有远端访问、部署、sudo、network namespace、端点/relay 或正式实验。
