# 所给逐次到达请求与签名响应关联 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。这是
[签名历史入口](SIGNED-CLIENT-HISTORY-CANDIDATE-v1-20261007.md)的八参数纯输入
扩展，不是 HTTP/无线端点、资源控制器、时钟或正式捕获处理器。
[既有线缆合同](NEGOTIATION-WIRE-INTERFACE.md)、生产 Schema/枚举与历史入口不变。

## 输入与依赖

Python `signed_client_exchanges_v1.audit_signed_client_exchanges_bytes`、独立 Node
`signed_client_exchanges_node_v1.auditSignedClientExchanges`：

```text
plan bytes, selected phase pairs, request histories, arrival/response histories,
caller key-roster bytes, expected negotiation id, initiator id, responder id
```

前缀、请求历史、roster 与身份必须完整通过既有签名历史入口，不接受预先给定
的成功审计对象。`arrivals` 恰好每个选中阶段一项，每项为有序列表：

```text
[(request raw bytes, [exactly one response raw bytes]), ...]
```

Python 为 list/tuple、bytes，Node 为 Array、Buffer。0–4 项阶段列表，每阶段
至多 289 项预限制；每份请求/响应上限 2 MiB，全到达消息按每个条目累计上限
32 MiB；原请求历史仍有 16 MiB 总上限和计划更小的 maxAttempts。它们是本地
工具输入限额，不能替代 MTU、分片、处理时限或可发表的真实运行域界。

Python 十三/Node 十二个直接依赖 pin，包含历史入口的确切源码；全所给请求
仍由历史入口逐条验签，每个到达请求—响应对重新经过
[签名消息对入口](SIGNED-HTTP-PAIR-CANDIDATE-v1-20261007.md)。Node 仍为精确
pinned Schema 的固定闭合模板，不是通用 Schema 引擎；pin 不证明加载模块/
进程/构建来源。roster 为未认证的调用方 public SPKI P-256 输入，不批准轮换。

## 逐次映射、身份和稳定决定

每个到达条目的请求原字节必须消耗同阶段历史中一份相同原字节 occurrence。
例如请求历史只有 `[q]` 时，两个 `[q,[s]]` 到达条目失败；历史有 `[q,q]` 时
才可能容纳它们。不存在于历史的请求、不同 JSON 排版替代、过量到达均失败。
使用原字节多重集，不强制到达顺序与请求发送序列相同；这与既有
[双向交换输入关联](bidirectional_exchange_loss_binding.py)的非 FIFO 处理一致。
本模型的每份请求 occurrence 至多对应一次到达；不宣称支持真实网络复制。

每个到达恰需一条响应：空列表、两条相同或不同响应都失败，不能将两条按
摘要去重后说只产生了一条。每条响应完成双方签名、Schema、方向、模型期望
路由/阶段、attempt、完整已签名请求 JCS 哈希、稳定摘要、COMMIT 绑定验证。
路径只是模型预期，不是独立捕获的实际 HTTP 路径。

同阶段响应 body 必须与选中响应 body 一致；选中响应不存在时，第一份所给
响应建立本阶段参考，后续 body 须一致。签名有效但 OFFER/reservation、拒绝
原因或提交回执 epoch 等稳定业务体改变，也使**外层输入审计**失败。不为此
定义线上错误消息、peer 终态或恢复阶段。

所有请求历史中的不同消息身份都参与全局响应冲突检查，不只查已到达请求。
响应不能复用请求的 messageId/nonce；不同响应原字节不能复用这些身份。
同一完整签名响应原字节可以作为多个 occurrence 出现，仍逐次核验并计费；
这不批准生产 nonce 门禁如何处理重发，也不将重复条目认定为真实两个报文。
因为请求历史同一 attempt 原字节不可变、响应关联该 attempt，相同响应不能
被挪用来响应另一个 attempt。首次/重放的不同阶段响应仍按前缀语义处理。

每个具有客户端选中响应的阶段，其**确切请求/响应原字节对**必须出现在所给
映射中；仅签名逻辑对象/JCS 相同而原字节不同不能替代这份证据。记录匹配
occurrence 个数，不声称已识别多个相同副本中哪一份被客户端实际接收。

## 不用服务器陈述推进客户端或推导丢包

没有客户端选中响应的末尾阶段允许空到达列表，也允许有签名服务器响应；
客户端仍保持等待/UNKNOWN。所给生成响应不证明该响应到达客户端，不能
把它自动选中、推进 COMMIT 或发布终态。缺失客户端响应但有 COMMIT_NOT_APPLIED
陈述，也不能推导真实未提交、租约到期事实或原计划准时完成。

跨 INTENT INITIAL/REPLAY 决定冲突、COMMIT_NOT_APPLIED 或提交回执重放冲突
仍继承前缀的 RECOVERY_REQUIRED 候选，不成为 RESOURCE_REJECTED。阶段内部
body 漂移会使此输入关联失败，外层不暴露提交/拒绝候选；已有内层诊断不能
替代外层成功。没有消息发送、资源事务、持久化 nonce、时钟或 deadline event。

本接口没有 drop 标签、入站捕获或实际响应发送证明。未关联请求 occurrence
只叫 `unmappedSuppliedRequestOccurrences`，**不是丢包**；不能从其数量或所给
列表顺序计算/注册 Bq、Br、C、D 或 Rmax。若接入旧 drop/trace/资源档案，须
独立校验它们及来源；调用方自填 drop 标签也不能自动升级为真实无线证据。

## 输出和资格边界

`historyAudit` 保留嵌套诊断，`exchangeChecks` 按阶段记录：所给请求/到达/响应
次数、未关联请求次数、选中原字节对匹配次数及每对的 wire SHA-256/attempt。
成功时才设置 `suppliedArrivalResponseMappingVerified`、所给阶段响应体一致性、
选中完整对定位；非空响应才称 `suppliedArrivalPairSignaturesVerified=true`。
仅全部层级通过时，从历史入口复制本地候选。失败时外层 candidate=null、
localCandidateTerminalDerived=false，已完成阶段的计数/摘要只是诊断快照。

`suppliedMessageOccurrences` 是所给请求次数加所给响应次数；
`distinctSignedResponseWiresChecked` 是不同响应原字节数。它们不是实际空口
数据报数量、独立试验或统计样本，不能由此宣称 `2ΣA_i` 线缆资格。

`remoteResourceOutcome` 恒 UNKNOWN；原 22 项真实资格及新增
`responseEgressVerified` 恒 false。所给映射关联成功不证明实际到达/响应发送/
完整性、及时回复、可信时间合同、签名者资源陈述、租约/资源效果或可发布终态。
空前缀仍须验证计划/roster，不声称已验签实际消息。生产身份/撤销/轮换/
在线 nonce、线上错误和恢复窗口未由本层选择。

[测试报告](signed-client-exchanges-test-report-v1-20261007.json)保存专项、
Python/Node 接受/拒绝对照、pin 哨兵、完整回归与历史保持；
[索引 v8](PROTOCOL-CONFORMANCE-INDEX-v8-20261007.md)为增量导航。
下一项可测工作是将本层与已有 drop/trace/资源档案联合校验，保持密码学的
所给消息真值、来源真值、资源效果与时序真值分离。所有负责人/真实证据分支
继续停止，最终协议目标未完成。
