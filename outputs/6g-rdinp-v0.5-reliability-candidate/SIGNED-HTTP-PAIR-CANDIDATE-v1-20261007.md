# 签名请求—响应关联入口候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
本入口只审计调用方给出的一个消息对，非 HTTP 服务或事务处理器；旧接口、
Schema、枚举、实验和报告不变。最终目标不缩小为本项。

## 十二参数接口

Python `signed_http_pair_v1.audit_signed_http_pair_bytes` 与独立 Node
`signed_http_pair_node_v1.auditSignedHttpPair` 位置参数相同：

```text
plan bytes, request bytes, response bytes,
decoded route family, decoded negotiation id, decoded phase id,
caller-asserted initiator id, caller-asserted responder id,
request kid, request public SPKI PEM, response kid, response public SPKI PEM
```

三个 bytes 参数在 Python 必须是 `bytes`，Node 必须是 `Buffer`，每项不超过
2 MiB。本地 caps、depth、进程测试耗时不是协议 MTU、CPU 预算或真实时延界。
双方分别支持 ES256/P-256 的 JWS 与 COSE，因此四种格式组合均可局部验证；
不要求双方使用相同 format/kid/key，也不自动从 kid 推断信任或密钥归属。

请求先通过 [请求入口 v3](SIGNED-HTTP-REQUEST-INTEROP-CANDIDATE-v3-20261007.md)；
响应使用精确 pinned Schema bytes 完成闭合结构、strict integer JSON/JCS 和
签名检查。Python 九个/Node 八个直接源码 pin 是漂移哨兵，不是进程度量。
请求组合入口与配对入口各自执行 pin/Schema 读取，消息 Schema 在整体调用中
读取两次，每一层都使用自己已检的 bytes 验证，不做第三次未检读取。
Node 使用独立消息 Schema 检查器、计划算术和密码学验证，不调用 Python。

成功意味着一个局部消息对同时满足：

- 已解码路径与请求身份/阶段精确相同，阶段 attempt 在绑定计划限额内。
- 请求与响应方向符合相应 INTENT/COMMIT 阶段，neg/intent/request/operation/
  Profile/plan 相同，双方 participant 对象精确反向。
- `responseToAttempt` 指向该 request，`requestPayloadSha256` 匹配完整签名
  请求 JCS 摘要；两消息的 messageId 和 nonce 不复用。
- 决定/回执稳定摘要按既有字段及 NUL 域分离复算；双方签名使用调用方
  声明的 kid 与 public SPKI PEM 验证。
- COMMIT 回执的 reservationId、fencingToken、decisionDigest 匹配该 COMMIT
  请求；成功回执的 acceptedResourceEpoch、未应用回执的 resourceEpoch
  分别匹配请求的 resourceEpoch。

最后一项落实既有线缆/账本绑定合同，不新增科学主张或在线拒绝枚举。旧
`negotiation_message.audit_pair_bytes` 在结构和稳定摘要层仍可接受重新签名且
摘要自洽、但 COMMIT 跨 body 字段错误的回执；新负例保留并展示此差异，
不回写旧快照。新的 `valid=false/errors` 是本地诊断，不规定对端收到什么
HTTP 状态或协议终态。

## 摘要、恢复和证据范围

成功返回原 plan/request/response wire SHA-256、完整签名 request/response
JCS SHA-256、稳定决定/回执摘要，以及双方 agent/kid/alg/format/SPKI DER
摘要绑定。`signatureScope=ONE_SUPPLIED_REQUEST_RESPONSE_PAIR_ONLY`。

JSON 排版改变 wire 摘要，不改变同一完整签名对象的 JCS 摘要。历史
Base64url artifact pad-bit 别名仍可验签，却改变 signature 字符串和完整
请求 JCS 摘要：沿用旧响应关联会失败，重签正确关联的响应才可配对。
重签后的稳定决定摘要仍可相同；这不能授权同 attempt 不同字节重传。

`COMMIT_NOT_APPLIED` 可以作为单对结构/签名/关联有效的输入，返回
`isRecoveryReceipt=true`；但不证明真实到期、从未提交、恢复请求已经发出或
恢复窗口合法，更不能延长原计划阶段或变为 RESOURCE_REJECTED/准时终态。
当前 Schema 可验真的 createdAt、currentResourceEpoch 也是签名者的陈述，
没有独立时间或真实容量证明；不从签名有效推导其真实正确性。

仅根层 `responseBindingVerified=true` 表示这一个消息对已关联；嵌套
`requestAudit.responseBindingVerified=false` 保留请求单独的真实范围。
下列门禁仍恒为 false：信任根、密钥归属/有效性/撤销、持久 nonce、可信计划/
时间合同/Profile、operationPrerequisites、attempt history、真实资源效果/
截止/未来丢包/host/full protocol，以及 `safeToApplyResourceEffect`、
`knownTerminalVerified`、`recoveryWindowVerified`、`responseArrivalVerified`。

单个 OFFER/REJECT/COMMITTED 回执不证明 INITIAL/REPLAY 两次相符，也不证明
预约仍有效、实际送达、资源已生效或没有第二次效果。双向尝试/消息/截止
公式及 D/Rmax/调度/时钟/lease 条件仍需完整流、状态机和运行域证据；这里
不能将真实资格从 false 升级。双边请求—响应能力不是多方共同终态。

## 本地验证与后续

[验证报告](signed-http-pair-test-report-v1-20261007.json) 固定源码、测试命令、
有效及负例输入、历史差异和范围。测试使用内存临时密钥与本地临时账本
夹具，不执行端点、远端或正式实验，也不写出私钥。
导航见 [索引 v5](PROTOCOL-CONFORMANCE-INDEX-v5-20261007.md)。
后续可将此边界用于无效果的客户端阶段转换参考模型，检查首次响应不能
直接发布已知终态、重放冲突必须保留未知状态；不默认选择待决线上政策。
