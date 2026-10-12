# INTENT 超时签名证据候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。

本版本补的是离线证据接口，不选择新的线上策略。保留
[旧联合入口](UNIFIED-SIGNED-TRACE-RESOURCE-ENTRYPOINT-v1-20261007.md)、
[旧 trace 绑定](negotiation_trace_transcript.py)及所有旧 Schema/枚举。
旧入口仍不支持本分支；不能将新专项通过称为其覆盖已扩展。

## 接口和接受子集

[实现](signed_intent_timeout_evidence_v1.py)提供
`audit_signed_intent_timeout_evidence_bytes`，十一项必需输入依次为：
plan bytes、trace bytes、selected pairs、request histories、request drop labels、
arrival/response mappings、response drop labels、caller public-key bindings bytes、
expected negotiation ID、expected initiator ID、expected responder ID。
没有 ledger/资源归档参数，不能用后来快照提升超时为资源已知态。

仅接受 1 或 2 个 INTENT 阶段，最后 selected request 没有 response。
之前的阶段必须有匹配且报告送达的签名决策；之前 OFFER 或 REJECT 都不能
使未确认 replay 成为已知终态。最后请求必须是该阶段的最后一条提供发送记录。
最终阶段可全部请求丢失，也可存在生成后丢失的签名回复；本子集不接受提供
“已送达”但未选择的最终回复，因为没有收件发生时间来判断晚到/及时到达。
这类输入是本候选不支持，并非判定实际线上协议或抓包不合法。

输入容器先取有界原生 list/tuple 私有副本，后续子门禁和 manifest 都使用
同一副本；不是并发调用者的原子快照。32/16 MiB 等历史门禁容量属于本地
工具限制，不是网络参数。沿用 26 项源码依赖 pin；任何变化需新版本审阅。

## 本地联合检查

复用现有全部请求/到达回复签名、caller 五字段公钥绑定、稳定决策与有序
请求历史门禁，再独立绑定现有 `ASSUMPTION_BOUND_EXCEEDED` trace：

- 完成阶段的 phase、attempt、decision digest、OFFER/REJECT 与实际 selected
  pair 匹配；提供发送次数与 trace 次数相同。
- 未完成阶段与最后请求绑定；现有 trace 门禁核对阶段/整体截止时间、转移
  算术、资源 disposition `UNKNOWN` 和无提交。截止时间相等允许本机超时，
  不允许在阶段截止时间前宣布该 trace 终止。
- 每个阶段的 request loss 标签与精确 delivered request 多重集一一匹配；
  每个到达请求恰有一个提供的回复，每个回复恰有一个严格 boolean loss 标签。
- 每阶段 `2A` 和 INTENT 分支有限 datagram 开销不超预算；分别返回提供有限
  Q/S 丢包序列是否满足各自连续丢包界，界不成立不等于证据输入无效。
- 使用新 domain manifest 保留所有原始 bytes SHA256、expected IDs、全部
  提供发送/回复与 loss 标签；仅得到本次输入内的一致性摘要。

## 不可升级的结论

即便有限 Q/S 序列都满足界，也不能证明实际适用条件成立。短发送前缀可
尚未达到 A；空响应流的有限界检查是空真；回复及时产生、实测时钟、完整
捕获、未来丢包界和运行时调度仍没有资格。因此保留历史 terminal 标签，
但 `actualTimeoutCauseEstablished=false`：不推出真实 B、D、Rmax 或 C 已超界。

任何接受/拒绝路径都保持 30 项资格 false，资源结果 `UNKNOWN`，已知资源
candidate 为空且未派生，无资源 co-record/原子快照/执行许可。消息验签不
认证 trace、时间、丢包标签或注册公钥归属。这里不认证资源计数为真实效果，
也不证明自动释放、无保留、跨端一致拒绝或硬恢复窗口。

本版本仅 Python 超时 join；测试中的 Node 只提供内存临时签名，不算独立
Node 超时实现，也不算全输入等价证明。`nodeIndependentTimeoutJoinVerified`
明确 false。后续需要新版本独立 Node 同输入对照及自动联合入口接入，另行
报告覆盖范围；本版本不改旧入口。

## 验证与剩余义务

[专项测试](tests/test_signed_intent_timeout_evidence_v1.py)涵盖 JWS/COSE 四种
Q/S 组合、初始/重放阶段、请求丢失/生成回复丢失、之前 REJECT、非 selected
回复坏签名、已丢请求坏签名、loss/trace 错位、截止时间边界、终态/资源
错误升级、有限界 true/false、原生输入容量/类型、26 项 pin 漂移及调用者
可变容器不被子门禁后重捕获。

不将正在运行且启动早于本文件的全目录回归当作此新模块的证明。保留
[完整目标](../rdinp-final-goal-v1-20260924.md)，D1–D11、真实硬界、D7 实际
builder/ledger/aggregator 与正式跨主机资格仍未闭合；没有负责人批准/冻结。
本地验证没有启动端点、relay、远端/正式实验、部署、sudo 或 namespace。
