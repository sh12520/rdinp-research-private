# V0.5 候选摘要与签名覆盖约定

本目录只实现**版本化候选的本地密码学向量测试**，不提供生产身份、信任根、撤销或跨主机签名时延资格。现阶段声明的组合仅为 ES256 + JCS-RFC8785 + detached JWS/COSE。采用现有 V0.4 ES256 实现作本地基线；旧实现的 COSE Ed25519 编号错误，不能当作 V0.5 Ed25519 互操作证据。

## 稳定摘要的确切字节定义

`decisionDigest = lowerhex(SHA-256(ASCII("RDINP-DECISION-V0.5-CANDIDATE") || 0x00 || JCS(P_decision)))`。

`receiptDigest = lowerhex(SHA-256(ASCII("RDINP-RECEIPT-V0.5-CANDIDATE") || 0x00 || JCS(P_receipt)))`。

两个 `P` 都是 JSON 对象，恰含 `protocol`、`version`、`messageType`、`negotiationId`、`intentId`、`requestId`、`operationId`、`compositionProfileDigest`、`phasePlanSha256`、`sender`、`recipient`、`body`。`P_decision.body` 是 `INTENT_DECISION.body` 去掉 `decisionDigest` 后的完整稳定资源决定；`P_receipt.body` 是 `COMMIT_RECEIPT.body` 去掉 `receiptDigest` 后的完整稳定提交回执，并保留其中的 `decisionDigest`。摘要计算不能从已哈希字段反递归引用。

不进入稳定摘要的字段：`phaseId`、`responseToAttempt`、`requestPayloadSha256`、`messageId`、`createdAt`、`signature`。这些字段每次响应可能不同，但**仍须被每一条响应的实际数字签名覆盖**。此区分让 INITIAL 与 REPLAY 的稳定资源决定具有相同摘要，同时能对每次发送独立认证。签名前的逻辑消息为完整消息去掉 `signature` 属性；JCS 后按现有 detached JWS/COSE 机制与签名域 `RDINP-COMPOSITION-V0.5-CANDIDATE` 签署。接收方先严格解析、校验 Schema 与算法/信任配置，再计算摘要和验签；两者都通过后才可能推进资源状态机。

单次请求/响应关联的 `requestPayloadSha256` 另有定义：它是 **JCS(完整已签名请求逻辑对象)** 的 SHA-256，包括请求的 `signature` 属性。这与上述稳定决定/回执摘要是不同的哈希用途。HTTP 排版和紧凑 CBOR 承载不会改变它；实际线缆字节的哈希必须作为独立证据保存。Python `jcs_integer_profile.py` 对 V0.5 仅含安全整数的消息数值域实现 UTF-16 键排序并拒绝浮点、超范围整数和孤立代理项，已与 Node JCS 在 Unicode 向量上交叉比较；这不代表任意 JSON 浮点值的 JCS 实现。

所有数字字段必须是 `0..2^53-1` 内的 Schema 允许整数；拒绝重复 JSON 键、非有限数、孤立 Unicode 代理项与未知字段。摘要与签名使用 [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html) 的 JCS 对象排序和编码；JWS detached 形式参考 [RFC 7515](https://www.rfc-editor.org/rfc/rfc7515.html)，COSE 算法编号参考 [RFC 9053](https://www.rfc-editor.org/rfc/rfc9053.html)。

`test_digest_and_signature.js` 使用内存中临时 P-256 密钥验证两种承载的摘要稳定性、签名有效性，以及篡改 attempt、请求哈希、资源字段、作用域和公钥后的拒绝；不写入私钥。它未证明消息 Schema、密钥归属、nonce 持久化、资源线性化、真实报文大小或无线最坏时延。运行：

```powershell
node --test security/test_digest_and_signature.js
```

## 紧凑二进制承载候选与大小门禁

完整签名 JSON 在本地合成轨迹中长达 1685 字节；把 COSE 签名仍放在 JSON 中也长达 1516 字节，超过旧 constrained-UDP Profile 的 1400 字节**应用层数据报**比较阈值。不能因为 V0.4 的大小门禁通过就推断 V0.5 仍通过。

`compact_cbor_binding.js` 为同一已签名逻辑对象提供一个**实验性可逆 CBOR 映射**：`FIELD_NAMES` 中第 `i` 个属性映射为整数键 `i`；已注册 SHA-256 hex 字段映射为 32 字节 CBOR bstr；`signature.value` 从 base64url COSE artifact 映射为原始 bstr；其余值保留语义。消息的 `protocol`、`version`、四类业务体和签名对象仍都在映射中，没有隐式省略。接收方必须先拒绝未知字段、重复 CBOR map 键和非规范字节，重建原始逻辑消息，再按完整 JCS 消息与 detached COSE 验签；因此压缩后的编码没有缩小签名覆盖面。独立 Python `compact_cbor_reader.py` 已对 Node 编码的 12 条合成消息重建相同逻辑对象，并检查截断/尾随数据；`verify_cose_es256.py` 独立解析 protected headers、构造 COSE Sig_structure、验证全部合成消息 ES256 签名与负例。映射尚未冻结，也未进行真实双端密钥/网络资格测试。

`COMMIT_NOT_APPLIED` 候选新增布尔 `commitApplied=false`，在实验字段表末尾追加代码 43，保留既有 0–42 编码不变；独立 Python 解码器新增 CBOR 布尔值读取与跨语言往返测试。该测试刻意将已签名样例的业务体改写后验证映射可逆，**不**把改写消息误认作有效签名。在线恢复端点和恢复期限仍未定义。

另有独立的临时 P-256 测试密钥签署的 `COMMIT_NOT_APPLIED` 合成向量：Python 分别核验 Node 生成的 JWS、COSE 签名、稳定摘要、Schema 与请求关联，并对 COSE 向量先独立解码紧凑 CBOR。它证明候选回执的跨运行时**密码学结构**可互认；向量没有真实到期过程、可信资源控制器或恢复时限证据，不能被当成按时终态或无线资格。

本地 12 条 ES256/COSE 合成消息经压缩后为 676–812 字节，均低于上述 1400 字节**比较阈值**，且重建后签名再次验真；合法长度但过长的标识组合能超过 1400 字节，`encodeCompactWithin` 必须在发送前 fail closed。该数字不包含 IP/UDP、隧道、链路层开销，也不是 6G 空口 MTU 证明。真实 Profile 必须注册承载 MTU、每字段最大编码长度、IP 分片策略及最坏包长；否则不得声明单报文确定性。

已增加跨承载关联检查：同一已签名请求经 JSON 与紧凑 CBOR 两种编码后，响应中的 `requestPayloadSha256` 仍匹配重建的签名逻辑消息；它刻意**不等于**紧凑 CBOR 线缆字节的 SHA-256。

```powershell
node --test security/test_compact_cbor_binding.js
D:\Anaconda3\python.exe -m unittest -v tests.test_independent_compact_cbor
```
