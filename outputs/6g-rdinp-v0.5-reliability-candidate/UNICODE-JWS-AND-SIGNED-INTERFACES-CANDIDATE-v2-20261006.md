# Unicode JWS 与签名接口候选 v2

日期：2026-10-06。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
这是本地版本化实现增量，不修改旧 ASCII 验证器、签名归档 v1、生产消息 Schema、枚举或 D1–D11。
旧结果保留；不能将新接口的接受范围追写到旧报告。

## 闭合的实现缺口

现有消息 Schema 允许 Unicode 标识，签名合同要求对完整未签名逻辑消息进行 JCS 编码，
而旧 `security/verify_jws_es256.py` 仅接受 ASCII/整数且原始消息恰为规范化 JCS 的字节。
本轮添加 `security/verify_jws_es256_v2.py` 与独立 Node `security/verify_jws_es256_node_v1.js`：
二者在严格 JSON 解析后使用现有安全整数/Unicode 标量 JCS 合同，按 UTF-16 码元顺序排列对象键。
不做 Unicode 归一化；`é` 和 `e` 加组合重音是不同的签名载荷。
原始 JSON 可以换行、重排键、使用等价转义，但不能有重复键、无效 UTF-8、孤立代理项、
非有限数、浮点/指数字面量或不安全整数。这不是任意 JSON 浮点域的 RFC 8785 实现。

载荷是完整逻辑消息去掉 `signature` 后的 JCS 字节；protected header 仍要求已有固定字段、
完整 critical 列表、kid/nonce/scope/算法/规范化约定的精确匹配及规范化 header 字节。
只支持原候选 ES256/P-256 和 detached JWS。本轮不改变算法、线上密钥映射或签名作用域。
消息或计划的 2 MiB 解析限制、128 层 JSON 深度限制是本地工具保护，不是 MTU、真实处理硬界或网络资格。

Python 原语：`verify_es256_jws_v2(raw, public_key_pem, expected_kid) -> bool`。
Node 原语：`verifyEs256Jws(rawBuffer, publicKeyPem, expectedKid) -> boolean`。
Node 不调用 Python，也不复用历史 Node 验签函数；复用固定摘要的既有严格解析/JCS 模块，
由 Node crypto 验证 ES256。测试签名器仍复用旧 Node 本地 ES256 基线并使用内存临时密钥，
不输出或写盘私钥。密码学原语单独通过不证明消息 Schema、稳定业务摘要、授权或资源状态相容。

## 可执行接口

完整签名归档接口为隔离的 `signed_local_evidence_bundle_v2.py`：

```python
from signed_local_evidence_bundle_v2 import audit_signed_local_evidence_bundle_bytes

result = audit_signed_local_evidence_bundle_bytes(
    bundle_raw, bindings_raw,
    expected_bundle_sha256=None,
    expected_bindings_wire_sha256=None,
)
```

沿用闭合、未受信的 caller key-bindings v1 输入合同；按发送者、角色、kid、算法和格式完整元组匹配，
拒绝重复、缺少和未使用绑定。逐条验证所有引用的唯一消息，包括丢弃请求和未选中生成响应。
先要求完整 Python 本地重放成功，再验签；Schema 使用同一份已校验摘要的原始字节，不二次读取。
COSE 分支仍复用旧 Unicode/整数验证器，未改其行为。JSON 排版变化使原始 wire/归档摘要变化，
但已签名逻辑对象摘要、请求–响应关联和业务稳定摘要必须保持一致。

本地 HTTP 入口审计为 `signed_http_request_v2.py` 的 `audit_signed_http_request_bytes`，
参数次序与旧接口相同：计划字节、请求字节、route family、negotiationId、phaseId、
调用方断言 principal、recipient、kid、公钥。先做有界严格字节解析，继而要求既有 route/Schema
和 phase plan 绑定，再匹配调用方身份和验签。它不启动 HTTP 端点，也不是在线准入授权。
与“线上适配器已部署/跨端互操作/可安全执行效果”不能混同。

成功标志限定为消息密码学检查和调用方绑定匹配，归档 `signatureScope` 固定为
`ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY`。旧嵌套审计的 false 标志不升级。
信任根、真实主体密钥归属、轮换/撤销、nonce 持久化、时间/捕获/损失来源、真实资源效果、
未来硬界、跨主机和全协议资格仍为 false；所有入口均 `safeToApplyResourceEffect=false`。
消息签名不认证整个计划、trace、账本或归档捕获来源；调用方提供摘要也不是可信来源证明。

## 本地覆盖与范围差异

新增 16 项测试通过，其中 60 个签名原语向量在独立 Python/Node 间逐项比对。
覆盖 Unicode 标量/补充平面字符、UTF-16 键顺序、控制字符转义、Unicode kid/nonce/所有标识字段、
JSON 排版/转义、精确载荷和 header 绑定、错误公钥/曲线、重复键、非法数值和字节、工具深度/大小门禁。
还覆盖四阶段 Unicode 提交与两阶段拒绝归档、COSE 兼容、全部归档消息排版变化、
丢弃请求/未选中响应签名篡改、调用方/外部摘要控制、固定依赖字节和 Schema 同次读取。
四个阶段的本地 HTTP 路由和身份错配均有负例。

Unicode JWS 归档按旧签名归档 v1 的明确 ASCII 范围拒绝，新 v2 接受；旧报告未改。
原始 JSON 排版变化无需重签，但归档精确 wire 引用和自摘要必须重算；测试检查逻辑请求关联未失真。
验签通过不让不相容账本通过，也不提升 provenance/真实 deadline 门禁。
具体回归命令、时长和源码摘要见 `unicode-jws-and-signed-interfaces-test-report-v2-20261006.json`。
有限向量比对不是全输入形式化等价证明，Node 原语也不等于完整 Node 签名归档复算已经实现。

## 已观察但不擅自改变的线上字节策略

测试发现并明确保留旧验签策略：64 字节签名的 Base64url 尾部未使用位存在不同文本拼写，
解码仍为相同签名字节，旧 Python、新 Python 和新 Node 原语均可验真。
该观察不宣称不同 wire 字节相同；幂等 attempt 合同仍须按其已定义的签名对象/字节身份审阅。
本轮没有替负责人收紧或冻结新的线上接受规则。

推荐后续发布版本要求发送端规范编码、接收端拒绝非规范 artifact 拼写，并明确与 D10 安全配置、
D11 attempt 身份/缓存合同的关系；此推荐会改变线上接受集合，须负责人决定后才能纳入统一规范，
不得悄悄修改旧 Schema、旧验签器或历史证据。临时密钥、kid、大小和测试样例值都不是获批参数。

## 下一项本地工作与停止分支

将独立 Node JWS 原语与完整归档消息/调用方绑定检查组合，建立逐范围的跨实现对照；
COSE/紧凑承载需按其自身已验证范围另外审阅，不能通过 JWS 的结果外推。
线上 Base64url 策略、可信密钥/轮换/撤销/nonce 准入、D1–D11、真实 D/Rmax 和远端运行分支仍停止待决。
D7 七字段链只保持原候选资格，未获批准冻结。未运行远端、部署、sudo 或正式实验。
