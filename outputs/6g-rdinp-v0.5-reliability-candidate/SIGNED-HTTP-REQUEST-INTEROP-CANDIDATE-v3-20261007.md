# 双格式签名请求与独立 Node 已解码路由入口候选 v3

2026-10-07。状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
这是新增本地适配器，不替换既有 v1/v2，不修改生产 Schema、消息枚举、
OpenAPI、错误矩阵或负责人选择，也不启动 HTTP 服务。

## 可调用接口与成功范围

Python `signed_http_request_v3.audit_signed_http_request_bytes` 与 Node
`signed_http_request_node_v1.auditSignedHttpRequest` 都接收九个位置参数：

```text
plan bytes, request bytes, decoded route family,
decoded negotiation id, decoded phase id,
caller-asserted sender id, caller-asserted recipient id,
caller-asserted kid, caller-supplied public SPKI PEM
```

Python 前两项必须是 `bytes`，Node 必须是 `Buffer`。各自上限 2 MiB 是本地
工具限制，不是协议 MTU、时延、计算资源或无线资格。严格 JSON/integer JCS
限制仍适用：重复键、非整数数值、非安全整数、非法 UTF-8、孤立代理项和
过深输入拒绝；这不是通用浮点 RFC 8785 实现。

只接受 `ES256`、P-256 公钥以及既有两种格式
`JWS-COMPACT-DETACHED` / `COSE-SIGN1-DETACHED`。调用方提供的公钥并非可信目录，
匹配 `agentId/kid` 不证明密钥归属、当前有效性、撤销状态或授权。
临时测试签名器的私钥仅在本地进程内存中存在，不写入或输出到报告。

| 已解码 family | 合法阶段 | 仅接受请求方向 |
| --- | --- | --- |
| `intents` | `INTENT_INITIAL`, `INTENT_REPLAY` | `INTENT_REQUEST` |
| `commits` | `COMMIT_INITIAL`, `COMMIT_REPLAY` | `COMMIT_REQUEST` |

路由 identity 与签名消息 identity 按 Unicode 标量序列精确匹配。
适配器不做 URL 解码、路径分段、百分号解码或 Unicode 规范化。
例如字面 `%2F`、`/`、预组字符和组合字符不是隐式等价输入；真正 HTTP
router 的无歧义解码和 admission 合同仍须独立验证。

`valid=true` 只表示单次输入通过以下局部门禁：闭合消息结构、四阶段计划
算术、请求类型、已解码路由、双方不同身份、精确计划字节摘要、对应阶段
attempt 上限、调用方身份/kid、公钥类型和签名。不是服务器已接受交易。
阶段的 `maxAttempts` 优先于消息 Schema 的全局上限；样例阶段 A=9 时 10/289
均拒绝，即使全局 Schema 允许 289。A=9 是夹具而非冻结参数。

## 独立实现与源码边界

Python 在精确验证七个直接依赖 SHA-256 后，对同一次读取得到的两份
Schema 用 Draft 2020-12 和 FormatChecker 验证，再调用既有计划算术函数；
不依赖历史 `negotiation_message.py` 的缓存验证器。消息/计划 Schema 的
已检字节不会被二次读取替换。

Node 使用七个精确 pin、独立 strict JSON/JCS、闭合消息 Schema 检查器、
BigInt 四阶段计划算术以及独立 JWS/COSE 验签器。消息 Schema 传递同一次
已检 Buffer；计划 Schema 被 pin，但计划验证使用固定闭合模板与算术
`auditPlan`，**不是通用 JSON Schema 引擎**。Node 不调用 Python 验签或
历史 Node 签名器来验签；历史签名器只用于生成测试输入。

这些 pin 是本地依赖漂移哨兵，不是进程度量、可信构建或运行时证明。
本地第三方 cryptography/jsonschema/Node crypto 的信任也未取得运行域资格。
同一测试输入的两侧通过与摘要一致，不等于所有可能输入的形式等价证明。

## 摘要与重试边界

返回 `planWireSha256` 绑定原始计划 bytes，不能用语义相同的 pretty JSON
代替原计划。若改变计划 JSON 拼写，须重新绑定新 bytes 并重新签名请求。
返回 `requestWireSha256` 绑定实际请求 bytes；`requestJcsSha256` 绑定含
`signature` 对象的完整请求 JCS。这两个摘要不是去签名后的业务摘要。

JSON 空白、键顺序、合法 Unicode 转义可改变 wire 摘要而不改变完整请求
JCS 摘要。历史验签策略仍接受部分未用 pad-bit 的 Base64url artifact 别名：
解码相同、签名有效、`requestBinding` 相同，但 signature 字符串不同，故
**wire 摘要和完整请求 JCS 摘要都会不同**。响应的请求关联不能只比较
agent/kid/attempt，也不能因为两次验签均成功就宣布合法同 attempt 重传。
本适配器无历史状态；`requestAttemptHistoryVerified=false` 明示此限制。
线上 alias tightening、同 attempt 不同内容的回复/终态政策继续待决。

成功 `requestBinding` 对照 neg/phase/request/operation/attempt、双方 agent、
kid、alg、format 和公钥 SPKI DER 摘要；不替代完整业务语义或响应关联检查。
固定 `signatureScope` 为
`SINGLE_REQUEST_UNSIGNED_LOGICAL_MESSAGE_AND_PROTECTED_HEADERS_ONLY`。

## 不得由成功结果推导的效果与资格

以下字段无论有效或无效都保持 false：

```text
trustRootQualified, senderKeyOwnershipAuthenticated,
keyValidityAndRevocationVerified, noncePersistenceVerified,
planSourceAuthenticated, timingContractDigestVerified,
compositionProfileQualified, responseBindingVerified,
operationPrerequisitesVerified, requestAttemptHistoryVerified,
resourceEffectsIndependentlyVerified, deadlineIndependentlyVerified,
futureLossBoundQualified, safeToApplyResourceEffect,
hostEvidenceQualified, fullProtocolQualified
```

尤其有效 `COMMIT_REQUEST` 不能证明两次 OFFER 已确认、lease 未过期、epoch/
fencing 仍有效、容量足够或资源效果至多一次。这里没有持久 nonce/重试历史、
收发时间 admission、时钟桥、响应验签、事务、控制器、HTTP 错误映射或恢复端点。
有效首个请求也不能证明四阶段终态或双向丢包假设；既有条件式
`A=(Bq+1)(Br+1)` / `G=(A−1)R+C` / `deadline>G` 仅在各合法流及响应规则成立时适用。
真实 D/Rmax、转换/发布/lease 清理硬界均未由此验证。

## 证据、旧版本与下一步

[专项及完整回归报告](signed-http-request-interop-test-report-v3-20261007.json)
记录最终命令、源码 pin、两侧输入数及首轮失败。覆盖四阶段、两阶段拒绝、
Unicode、闭合字段/数值/计划、签名/路由/公钥负例、摘要差异、输入限制和
依赖漂移。生成请求来自临时本地账本夹具，不是真实跨主机实验样本。
历史 v2 的 JWS-only 结果仍被测试固定；不能把新候选能力回写旧证据。

当前导航见 [索引 v4](PROTOCOL-CONFORMANCE-INDEX-v4-20261007.md)。下一安全本地
推进可组合请求入口与既有响应配对/验签合同，形成无效果的有签名请求—响应
绑定审计器；不能擅自选择在线拒绝枚举、终态或信任政策。
完整最终目标、D7 七字段链、负责人批准和真实资格要求仍保留。
