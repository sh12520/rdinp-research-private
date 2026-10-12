# 本地归档跨运行时字节与身份检查候选 v1

日期：2026-10-06。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
保留归档 v1、联合对账 v1、账本 v1–v3 和原始实验材料；新增独立 Node 子集检查，
不修改生产 Schema、线上枚举、语义批准或正式实验门禁。

## 接口及验证范围

`local_evidence_bundle_node_v1.js` 使用 Node 标准库，独立解析、规范化、散列和
校验归档，不导入 Python、不调用 Python 进程、不打开源账本或重建 SQLite。
模块导出 `auditBundle(raw, externalDigest=null)`、`canonicalize(value)`、
`parseUniqueIntegerJson(raw)`。命令行从 stdin 读取归档，首个可选参数为外部
内容摘要；成功退出 0，拒绝退出 1，stdout 为 JSON 结果。

```text
node local_evidence_bundle_node_v1.js <外部保存的 bundleJcsSha256>
```

此命令须由调用方将本地归档字节送入标准输入；不接受归档中的任意路径或 SQL。
输出 `acceptanceScope=BUNDLE_STRUCTURE_WIRE_IDENTITY_MANIFEST_SUBSET`。
`valid=true` 只能在该子集范围解释，不可与 Python 全重放的 `valid` 混同。

独立检查包括：

1. 精确 UTF-8、重复 JSON 键、整数词法/安全范围、Unicode scalar、integer-profile
   JCS 字节。按 UTF-16 码元排序对象键，拒绝孤立代理项；16 MiB 本地输入限制。
2. 原归档 Schema 的精确固定 SHA-256；只解释该已钉住 Schema 使用的关键字，
   包括 `$ref/anyOf/prefixItems/propertyNames/additionalProperties` 和长度/数量界。
   这不是通用 Draft 2020-12 验证器，更不把候选 Schema 称为负责人获批冻结。
3. 归档自摘要、可选外部 pin、20 个既有 Python 审计文件/Schema 的本地版本摘要、
   canonical base64、所有 wire 字节摘要以及引用全集，不允许多余或缺失 wire。
4. 已知拒绝两阶段/提交四阶段的阶段次序、协商/意图/Profile/plan/角色身份，
   选中请求实际发送、请求历史基数与 trace 声明、连续首次 attempt 身份、
   同 attempt 字节重发、消息 ID/nonce 不跨对象复用。
5. 到达请求与报告送达请求的精确多重集；每次生成响应的请求 JCS 关联摘要、
   responseToAttempt、反向主体、message family、稳定业务摘要和持久化 body/context；
   选中响应必须出现在报告为送达的响应中。
6. 该协商全部去重到达 attempt 与账本记录精确对应，基本持久化主键/唯一性；
   从 JSON 表独立重建与 Python 相同列序和排序的协商投影，复算相同 manifest 摘要。

输出的 `archiveStructureVerified`、`wireIdentityBindingVerified`、`manifestRecomputed`
逐项表达这些有限检查。Schema/代码摘要和 manifest 摘要均不是来源认证。

## 明确未覆盖项与范围哨兵

Node 不验证完整 wire 消息 Schema、完整 phase-plan/trace 算术和终态语义，
不复算有限丢包 run、不执行账本全局容量/租约/事件顺序/持久回执不变量。
因此以下标志始终 false：`wireMessageSchemaValidated`、`protocolTimingReplayed`、
`finiteLossBoundsReplayed`、`resourceEventOrderReplayed`、
`ledgerGlobalInvariantsReplayed`、`fullPythonAuditEquivalent`。

范围哨兵 `test_subset_acceptance_does_not_claim_resource_event_order_parity`
让 COMMIT 资源日志时间早于预约日志，协调重算投影、manifest 和归档摘要：
Node 在**没有可信外部原摘要 pin**时接受字节/身份/摘要子集；Python 全审计拒绝时间倒退。
该用例是故意保留的覆盖差异证据，不是完整跨实现一致性 PASS。
若提供原本可信保存的外部摘要，协调改写也会被摘要 gate 拒绝，但仍不补齐资源证明。

最终本地判断须同时读取 Python 全重放结果及 Node 的子集结果，不得仅据 Node 通过
放行协议或真实主机。下一步如补 Node 完整语义重放，需另行版本化并以该哨兵变成
共同拒绝作为覆盖扩展证据，不静默扩大本版本的 claim。

## 验证

11 项本地测试包含两种终态的相同 manifest、已持久化的非选中重试、
中文/补充平面/私用区协商 ID、UTF-16 JCS 键序和控制字符编码、原始字节
与版本 pin 漂移、缺失到达记录、合法重摘要的替代非选中业务响应，
闭合 Schema/strict bool/safe integer、重复键/浮点词法/非法 UTF-8/孤立代理项，
外部摘要错误，以及上述 Node 接受而 Python 拒绝的范围哨兵。

测试全部是本地合成 fixture，dummy signatures 不因跨运行时而变成已验签。
`archiveSourceAuthenticated`、`signatureVerified`、`resourceEffectsIndependentlyVerified`、
`futureLossBoundQualified`、`hostEvidenceQualified`、`fullProtocolQualified` 均 false。
真实 D/Rmax、信任根、效果时刻、来源和正式跨主机资格仍未取得。
