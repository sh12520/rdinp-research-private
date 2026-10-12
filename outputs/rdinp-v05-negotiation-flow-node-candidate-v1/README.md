# V0.5 两/四阶段三流组合：独立 Node 检查 v1

2026-10-08。隔离本地候选，`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
不修改原协议、生产 Schema/枚举、B0 inventory、D7 registry 或旧证据。

## 接口和独立性的范围

[auditNegotiationFlowBytes](negotiation_flow_node_v1.js)接收四个必填参数：plan Buffer、record Buffer、外部 plan SHA、外部 record SHA；与 [Python 组合接口](../rdinp-v05-negotiation-flow-candidate-v1/README.md)使用相同固定 plan 和候选证据 Schema。CLI 为闭合的 `planBase64/recordBase64/expectedPlanSha256/expectedRecordSha256` 对象。

Node 自行实现跨阶段参与者/negotiation/profile、INTENT 与 COMMIT 的请求重放、选定 messageId/nonce 唯一性、INTENT/COMMIT 的不同 requestId/operationId、OFFER→COMMIT→receipt 资源字段关联、全部提供 arrival 响应业务 body 一致性，以及所选 arrival/响应 egress/原 bytes 的组合关系。它复用已固定的 Node 单阶段 flow、解析/JCS、消息 Schema、plan 算术工具；不调用 Python，不冒称所有代码从零独立实现。

新 record Schema checker 检查该**准确固定代际**出现的所有关键词，拒绝未知关键词，不是通用 Draft 2020-12 引擎。来源/依赖在 require 前及每次审计时核对 12 项 pins，Schema 验证使用刚核验的 bytes；Python reference pins 只作为共同保留合同检查，不是执行那些 Python 文件。

共用输出中的 `phaseFlowAuditorSha256/originalMessageAuditorSha256` 以及 `originalCompleteTranscriptAudit` 名字源于原合同。**Node 的 originalCompleteTranscriptAudit 对象由其独立规则生成，不是调用原 Python 函数**。实际执行的 Node 来源另由本次文件、运行 journal 和报告绑定；`executionAuthenticated=false`，文件 hash 不能认证执行过程。

## 实际本地对照

[实际运行](local-run-v1-20261008.json)：6 unit / 15.392032 s / exit 0，failure/error/skip 均 0；210 项来源 pins 前后相同。保存 87 次真实 Node 调用的完整 stdin/stdout/stderr bytes、Base64/SHA、命令、cwd、exit；79 次 exit 0、8 次封装拒绝 exit 2。

- 41 个旧普通 record：8 个结构自洽、33 个拒绝；完整原 bytes 与 Python 输出保持不变。旧 7 个 Python 文件读入漂移控制不是普通 Node 字节输入，保留且不混入该分母。
- 新 4 个正例：两个分支的 parent pretty JSON、嵌套 phase-flow pretty JSON。总计 12 个成功结果完整排序 JSON bytes 一致，包含所有 nested phase audit、所选事件索引与 wire SHA、logical operation、数据报预算、候选时域/资源字段和资格门禁。
- 总计 51 个拒绝决定一致：覆盖旧冲突/重放/资源绑定/成员脱离反例，增加缺字段、错误类型/const/enum、phase 数量、Base64 长度与 hash pattern、索引类型/上下限、跨阶段选定 messageId/nonce 重用、COMMIT 身份不独立、receipt accepted epoch 不匹配。拒绝同时比较三个组合一致性字段、固定版本/状态和 17 个 false 门禁；**不比较报错文字**。
- 12 项私有 Node 依赖读入漂移控制全部拒绝，未修改真实文件。另 8 个 CLI 封装错误 exit 2，4 个直接 API 类型/缺参错误返回明确 false JSON。

测试使用 placeholder 签名，无密码学验证、真实资源调度或网络观察。87 个进程不是 87 个科学独立样本。测试没有遍历全部 Schema 大小边界；Node 的安全整数拼写、标量 Unicode、嵌套限制更严格，不能从有限向量一致推断所有 JSON 输入语言等价。

[报告](test-report-v1-20261008.json)绑定源码与实际结果。[只读保存证据复核器](validate_saved_negotiation_node_v1.py)验证全部进程字节、成功完整输出、拒绝字段和来源 pins；不重跑历史 unit 或启动 Node。runner `--evidence-output` 和 verifier `--validation-output` 必须给新的版本化文件名，独占创建、禁止覆盖旧记录。

## 不可提升的主张

结构 transcript terminal 不是实际双端终态知识。重复到达按不同提供事件计数，每个事件有独立提供的 response egress；相同 bytes 的重复条目可被连接，但没有认证真实发送、接收、顺序或完整性。

尤其旧双向 loss 候选另有“无网络复制、交付请求 multiset 精确匹配”合同。本接口允许提供的重复 arrival 自洽，不意味着它满足那个 loss profile；9 次 arrival 正例只检查计数/关联。若连接 loss/trace/resource 接口，必须另验 multiset、loss 观察、trace 时间及 SQLite 来源，不得把不同接口的 true 简单相与后升级资格。

候选 36/72 数据报、1000/2000 ms、lease 2100 ms 都来自固定未批准 plan；17 个门禁恒 false，包括时限、终态知识、资源账本连接、未来网络丢失界、全部未选定响应 freshness、运行资格、冻结和正式运行许可。没有实测 C/D/Rmax 或 release WCET。

[D7 操作域待决卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)未选择，新 registry→plan→evaluation 登记分支停止；不新增 online conflict 终态或替选 D11。D1–D11、真实跨主机/资源/时域资格未关闭，[V0.4 单方向勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)有效。下一项安全本地工作是将这些 flow 的成员关系与旧 loss/trace/resource 证据明确对齐；完整目标尚未完成。
