# 完整消息验签与本地证据重放绑定候选 v1

日期：2026-10-06。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
本文件定义隔离的本地审计接口，不改变生产 Schema、枚举、在线授权或 D1–D11。
旧归档、Node v1–v4、签名实现、测试和证据报告全部保留。

## 缺口与新增接口

此前已有 Node 签名向量和独立 Python JWS/COSE 验证器，但归档完整参考重放与 Node v4
只要求消息结构、关联、声明时间线、有限损失和账本相容，不要求每条归档消息的签名有效。
这不是来源认证。本轮将这些要求组成一个新的本地门禁，不把旧接口的 `valid` 偷换为验签通过。

Python 入口：

```python
from signed_local_evidence_bundle_v1 import audit_signed_local_evidence_bundle_bytes

result = audit_signed_local_evidence_bundle_bytes(
    bundle_raw,
    bindings_raw,
    expected_bundle_sha256=None,
    expected_bindings_wire_sha256=None,
)
```

`bundle_raw` 是既有归档 v1 的完整字节。`bindings_raw` 是独立调用方输入，使用新增闭合
`local-message-key-bindings-v1.schema.json` 和整数/标量 Unicode 的规范化 JCS 编码。
顶层恰含 `contract=RDINP-LOCAL-MESSAGE-KEY-BINDINGS-V1-CANDIDATE`、
`status=UNTRUSTED_CALLER_INPUT`、`bindings`。
每个绑定恰含 `agentId`、`role`、`kid`、`alg=ES256`、`format`、`publicKeySpkiPem`。
公钥解析后须为 P-256；输出公钥规范化 SPKI DER 摘要，而非宣称输入 PEM 排版经过来源认证。

按发送者 agentId、角色、kid、算法、格式的完整元组匹配，拒绝重复绑定、缺少绑定或未使用绑定。
键不能从消息或归档内自行提升为信任根。外部可选摘要只绑定调用方所指定的输入字节，
并不认证指定者身份、批准来源或在线密钥归属。16 条绑定/128 KiB 输入限制是本地工具保护，
不是获批多方拓扑、轮换策略或 MTU。

接口先验证固定本地依赖/Schema 摘要，要求既有 Python 完整归档重放通过，
随后对 `wires` 中除计划和 trace 外的所有唯一消息字节进行完整消息 Schema 和验签检查。
消息包括所有已发送请求（包括丢弃且未选中的请求）和所有已生成响应（包括丢弃且未选中的响应）。
同一字节多次发送/到达只验签一次；既有完整历史仍记录每次实际发送，不能由唯一消息数推导消息开销。
签名失败时，即使底层重放成功，顶层 `valid=false`，且全部消息验签汇总仍为 false。

## 复用实现的真实适用范围

JWS 调用已有 `security/verify_jws_es256.py`，保留其 ASCII/安全整数且原始消息为规范化 JCS
字节的限定范围。它不支持所有消息 Schema 所允许的 Unicode 文本。本轮明确测试并拒绝此范围外输入，
没有把受限实现误称为完整 RFC 8785/所有协议消息验签器。
COSE 调用已有 `security/verify_cose_es256.py`，验证 detached COSE_Sign1、固定 protected headers、
ES256 算法编号及标量 Unicode/整数 JCS 载荷；已测试 Unicode 意图标识。
两者不是新生产安全配置，不冻结临时密钥、kid 或线上承载。

Node 测试签名器 `tests/ephemeral_message_signer_v1.js` 为两个角色生成各自临时 P-256 密钥，
只在内存中签署合成单元样例，输出公钥和签名消息，不输出或写盘私钥、不连接网络。
它复用 V0.4 本地 ES256 基线，不能被宣称为新的独立 Node 密码学实现或远端资格。
独立 Python 验证器与 Node 生成的实际账本/历史/归档样例组合验证。

## 汇总标志的含义与范围哨兵

成功时 `messageSignaturesVerified=true`、`signatureVerified=true`、`callerKeyBindingsMatched=true`，
但固定 `signatureScope=ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY`。
嵌套 `localReplay` 和 `jointAudit` 的原标志保持原样，不能将其旧的 `signatureVerified=false` 覆盖成 true。
验签通过不证明授权，也不是执行资源效果的许可。

以下门禁始终保留 false：信任根资格、发送者密钥归属、密钥有效期与撤销、nonce 持久化、
捕获完整性/来源、损失观察来源、真实资源效果、真实截止时间、未来损失硬界、跨主机及全协议资格。
`safeToApplyResourceEffect=false`。D1–D11 和真实 D/Rmax 的负责人/证据门禁未变。

关键正反例：

- JWS 和 COSE 分别通过四阶段提交以及两阶段资源拒绝，覆盖所有唯一消息。
- 丢弃且未选中的请求签名字节被改动，再重算归档/manifest 摘要：Python 原完整重放和 Node v4
  按既有范围接受，新接口拒绝；未选中且丢弃的已生成响应有相同控制。
- 角色公钥对换、agentId/role/kid/format 错绑、错曲线、重复/额外/缺少绑定及伪批准输入均拒绝。
- 合法重复到达仍保留完整历史，只需一次相同消息字节验签，不宣称 nonce 持久化已证。
- 只改变声明 `auditNowServerNs` 并重算 manifest/归档后，消息签名仍可验证。这是预期范围哨兵：
  消息签名没有签署归档本身、trace、账本或服务器捕获时间，不能把通过升级为可信来源。
  部分计划/资源字段虽由消息摘要间接绑定，也不等于整个证据归档经过来源认证。
- 原账本容量/绑定不相容时，即使消息签名未改，新接口仍因完整重放失败而拒绝。

新增聚焦测试数量及完整目录、现有 Node 安全基线结果、摘要和初次失败记录见同版本报告。
首轮样例错误是 trace 原第 9 次尝试未同步到新第 1 次签名消息，旧审计器正确拒绝；
修正的是新样例字段，未放宽协议或检查约束。另修正测试导入写法，避免重复发现历史测试类。

新增一个原始字节范围负例还发现了本轮新接口中的真实缺陷：Schema 摘要校验后又读一次文件，
若第二次读取返回被放宽的 Schema，额外绑定字段会被接受。单独测试复现了错误接受。
现改为缓存并验证第一次已校验摘要的同一份 Schema 字节，不再次读取；负例必须拒绝。
该修复只改变本轮新接口，既有 Schema 和历史证据未改；源码摘要不是运行环境可信证明。

## 下一项真正未闭合工作

JWS 的受限 ASCII 验证器仍不足以覆盖完整候选消息域，需要隔离版本化的 Unicode/整数字节验签
接口和 Node 对照负例，保留旧受限实现及历史结果。随后才可审阅双运行时全域 conformance。
来源认证、可信密钥映射/轮换/撤销/在线 nonce 与效果准入需独立策略及负责人选择；本接口不代做决定。
计划/trace/账本的可信捕获与签署更不能从消息验签或自摘要推出。未运行远端或正式实验。
