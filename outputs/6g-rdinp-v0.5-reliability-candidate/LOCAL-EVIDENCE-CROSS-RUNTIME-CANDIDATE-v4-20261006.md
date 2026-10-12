# 本地证据归档：独立 Node 消息 Schema 检查候选 v4

日期：2026-10-06。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
这是独立本地审计的增量候选，不是生产协议冻结、D1–D11 批准或网络实验资格。
v1–v3 源码、报告、范围差异哨兵及原始证据全部保留。

## 本轮闭合的范围

`local_evidence_bundle_node_v4.js` 先要求 v3 的归档、资源、计划、声明时间线和有限实际发送检查通过，
再逐个验证归档 `wires` 中除计划和 trace 外的每一份唯一消息字节。
这包括选中的消息、丢弃且未选中的请求，以及所有已生成的响应，而不是只验证终态摘要。
既有 v1 引用完整性检查仍必须通过；重复引用同一字节不重复计数。

独立实现 `negotiation_message_schema_node_v1.js` 使用严格 UTF-8、无重复 JSON 键、
安全整数和 Unicode 标量的既有候选解析/JCS 合同，不调用 Python。
它验证固定 SHA-256 的 `negotiation-message.schema.json` 中全部出现的关键字，
包括本地 `$defs` 引用、闭合对象、类型、必需字段、常量/枚举、条件组合、长度、模式和格式。
未知关键字或 Schema 原始字节漂移均拒绝。它不是通用 Draft 2020-12 验证器。

固定 Schema 摘要为：
`bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd`。

上一轮范围哨兵是在丢弃且未选中的请求中加入未注册顶层字段，再重算归档摘要。
v3 按其公开范围接受；v4 和 Python 完整参考重放均拒绝。
历史接受结果未改写，也没有放宽检查器来消除差异。

## 接口与格式适用条件

纯消息接口：`auditMessageBytes(rawBuffer, suppliedSchemaRaw = null)`。
归档接口：`auditBundle(rawBuffer, externalDigest = null)`。
命令行：`node local_evidence_bundle_node_v4.js [externalDigest]`，从标准输入读取归档，输出 JSON；
接受返回 0，拒绝返回 1。外部摘要只是调用方提供的字节绑定，不认证来源。

格式策略明确为 `LOCAL_PYTHON_FORMATCHECKER_COMPAT_CANDIDATE`：本轮比对的是当前安装的
Python `jsonschema.FormatChecker` 与 `rfc3339_validator 0.1.4` 行为，而非擅自制定新的规范格式。
例如日期格式接受小写 t/z 转大写、拒绝年零和闰秒，但保留 Python 末尾单个 LF 的现有宽松边缘。
UUID 格式按现有 `uuid.UUID` 及固定连字符位置检查兼容，也保留其部分非规范拼写边缘。
这些兼容边缘不是推荐发送形式、获批线格式政策或所有输入等价性的证明。
若要收紧格式，必须单独提出版本化协议选择，不能偷偷修改旧 Schema 或历史判定。

JSON 数值字面量 `1.0` 虽可能被裸 Python Schema 当作整数接受，却不符合既有候选整数字节/JCS
合同；Node 字节检查器和 Python 候选消息接口均拒绝。不要把裸 Schema 的判定与完整字节接口混同。
字符串长度按 Unicode 码点计算；原始 wire 摘要和规范化对象摘要不是同一个概念。
2 MiB 消息解析上限和 16 MiB 归档读取上限是本地工具保护，不是获批 MTU、空口容量或网络硬界。

## 验证与未闭合门禁

新增 12 项单元/一致性测试全部通过；其中 7 批合计 436 个消息向量在 Node/Python 间比较，
覆盖消息族、全部必需字段删除、嵌套闭合、角色方向、签名结构、整数/布尔边界、
Unicode 长度、UUID、日历日期、组合规则、原始字节漂移及丢弃请求负例。
完整候选目录回归为 319 项、0 失败、0 错误；具体命令、时长与摘要见同版本报告。
这是有限输入集合的本地检查，不是跨主机实验矩阵，也不是全输入形式化等价证明。

成功结果可标记 `wireMessageSchemaValidated=true`，并报告唯一消息数量、固定 Schema 摘要和关键字集合。
但 `fullPythonAuditEquivalent=false` 仍保留；全协议互操作/等价尚未证明。
签名字段形状合格不证明密码学验签、授权、密钥有效期或可信主体；测试中的占位签名不因此变真。
Schema 检查单独返回 `safeToApplyResourceEffect=false`。
归档自摘要、调用方账本、有限丢包序列及声明时间线不证明真实资源效果、时钟桥、捕获完整性、
未来 D/Rmax 硬界、真实网络或跨主机终态一致性。所有相关 qualification 门禁继续为 false。

本轮未改生产 Schema/枚举、待决表或参数；未运行远端、部署、sudo、端点/relay、正式矩阵或实验。
D7 仍是七字段无损身份链候选，不是获批冻结；本轮只复核历史摘要，不重跑 D7 实验。

## 下一项本地推进

先审计已有 ES256/JWS/COSE 本地签名实现与消息/归档接口的绑定覆盖，复用现有安全向量，
区分结构验证、密码学验签、信任授权与真实证据来源。任何新接口都必须保留这些门禁，
不得把临时测试密钥当作在线信任根；涉及授权策略或线上消息语义的选择提交负责人决定。
