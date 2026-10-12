# 协议候选：规范—接口—证据—未闭合义务索引 v3

2026-10-06。最终目标仍为 [最终目标与执行边界](../rdinp-final-goal-v1-20260924.md)。
本索引增量替代 v2 导航，不覆盖 v1/v2，不构成统一获批协议版本或正式发布。
总状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`，D1–D11 尚未批准。

## 四阶段与现有操作接口

| 顺序 | 请求 → 响应 | HTTP 候选操作 / 阶段 |
| --- | --- | --- |
| 1 | `INTENT_REQUEST → INTENT_DECISION` | `exchangeIntentDecision` / `INTENT_INITIAL` |
| 2 | 同一逻辑 INTENT → 原语义决定 | `exchangeIntentDecision` / `INTENT_REPLAY` |
| 3 | `COMMIT_REQUEST → COMMIT_RECEIPT` | `exchangeCommitReceipt` / `COMMIT_INITIAL` |
| 4 | 同一逻辑 COMMIT → 原语义回执 | `exchangeCommitReceipt` / `COMMIT_REPLAY` |

拒绝分支只执行前两阶段；第一决定/回执不能单独宣布已知终态。既有
[总规范](RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md)、
[线缆与接口合同](NEGOTIATION-WIRE-INTERFACE.md)、
[操作错误矩阵](NEGOTIATION-OPERATION-ERROR-MATRIX.md)及
[OpenAPI](negotiation.openapi.yaml)保留原字节。
`getBoundPhasePlan` 仍无可信计划服务；`getLocalTerminalEvidence` 仅本机诊断，
HTTP `4xx/5xx`、连接失败、超时均不是权威资源拒绝或 COMMIT 未生效证明。

## 当前可调用的本地入口

| 范围 | 版本化入口 | 通过意味着什么，不意味着什么 |
| --- | --- | --- |
| 完整消息 Schema、计划和已解码路由 | `negotiation_message.audit_http_request_route_bytes` | 结构门禁；无验签或效果准入 |
| 本地请求身份及 Unicode/integer JWS | `signed_http_request_v2.audit_signed_http_request_bytes` | 路由、调用方身份、公钥签名匹配；**仅 JWS**，不是生产身份、nonce 门禁或已运行端点 |
| Python 全消息签名 + 新建 SQLite 重放 | `signed_local_evidence_bundle_v2.audit_signed_local_evidence_bundle_bytes` | JWS/COSE 全归档消息验签及本地重放；无归档来源/真实效果资格 |
| 独立 Node 全消息签名 + 资源/时序/Schema 审计 | `signed_local_evidence_bundle_node_v1.auditSignedBundle` | JWS/COSE/混合格式；不是 Python SQLite 重放或全输入等价 |
| 联合本地签名一致性入口 | `cross_runtime_signed_evidence_v1.audit_cross_runtime_signed_evidence_bytes` | 两个候选同时通过并比较明确证据；无任一运行时成功降级、无资格升级 |

联合入口及返回值详见
[联合本地入口合同](UNIFIED-LOCAL-CONFORMANCE-ENTRYPOINT-v1-20261006.md)。
不能因为离线归档支持 COSE，就认为 COSE 请求入口、Node 路由审计器、恢复接口
或在线资源准入已经实现；这些是不同的覆盖义务。

## 最终目标逐项证据与缺口

| 最终要求 | 当前候选证据入口 | 本地覆盖 / 未闭合 |
| --- | --- | --- |
| 版本化四阶段消息、状态机、错误语义 | 总规范、闭合消息 Schema、状态机、OpenAPI、错误矩阵 | 当前双边候选；统一获批版本、线上映射、同 attempt 冲突回复仍待决 |
| 双向丢包与有界消息/截止 | V0.4 勘误、Profile/phase-plan、四阶段条件证明、流作用域勘误 | `A=(Bq+1)(Br+1)`、`G=(A−1)R+C` 仅作用于每操作/阶段/方向实际合法发送流及一到达请求一及时响应；`deadline>G`，转换/终态发布/lease 另计；真实 D/Rmax/C/V、无复制政策与时钟桥缺证 |
| 资源可行性、epoch/fencing、至多一次、lease | 账本合同、参考账本、因果序 v2、原子快照 v3、Node 资源审计 | 本地有限账本一致性；真实控制器、持久化/清理硬界和失效 INTENT 重放选择未闭合 |
| 已知终态与未知提交 | terminal trace、转录、完整证据审计 | 已知提交/拒绝归档；UNKNOWN/RECOVERY_REQUIRED 不升级为拒绝；签名在线恢复请求与窗口尚未定义 |
| 身份、幂等、签名与跨实现接口 | Python 签名归档 v2、Node 签名归档 v1、联合入口 v1 | 全消息及丢弃/非选中消息检查、精确五字段公钥绑定；信任根、归属、轮换/撤销、持久 nonce、真实入口仍缺证 |
| 自足证据、跨运行时本地一致性 | 归档 v1、Python 重放、Node v4+签名、联合检查 | 相同归档/manifest/逐消息摘要和有限丢包结论；全输入形式等价、可信捕获、真实时钟/资源效果及无线资格尚未证明 |
| D7 registry→plan→evaluation 七字段无损链 | D7 v3 Python/Node 与历史 v7 报告 | `claimId/operationClassId/stratumId/runtimeStratumId/faultStratumId/claimMetric/independentBlockId` 本地身份检查；真实 builder/ledger/aggregator、独立 block、统计参数、负责人批准未闭合；v2/v3 都未冻结 |
| 两个或多个智能体的同一意图 | V0.5 双边范围声明、V0.6 固定 N/单权威隔离候选 | 独立双边并发不等于多方共同终态；选定拓扑、参与方故障/lease 与统一版本待负责人决议 |
| 预注册真实网络及跨主机原始证据 | 最终目标、冻结决策表、正式实验门禁 | 未满足；禁止把 Day60 单方向初始丢包或本地临时密钥/SQLite 测试冒称资格 |
| 可审阅/可发布最终规范 | 全部要求汇入同一获批版本并逐项评审 | 当前可审阅候选，不是发布完成；本索引不替代批准或真实证据 |

签名验真现在已有版本化归档入口，故旧索引中“密码学验签尚未接入归档”的缺口
已由局部实现推进；这不关闭生产认证或在线互操作义务。Node 的
`offlineReplayVerified=false`、`fullPythonAuditEquivalent=false` 保留其真实范围。
Unicode/integer JCS 不是通用浮点 RFC 8785；Base64url pad-bit 别名仍按历史策略接受，
artifact 解码相同不等于原始 wire 字节相同，其线上 tightening 仍需决议。
`INTENT_REQUEST.body.timingContractDigest` 仍只有形状/签名绑定，不能冒称可信时间合同。

## 待决分支与下一步

权威 [负责人决策输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍为
`approved=false / protocolDecisionFrozen=false / formalHostRunAllowed=false`。
expired-INTENT、timing-contract 前像、线上签名别名/错误、信任/nonce、多方拓扑及
D1–D11 参数/语义分支不能由实现默认值代替负责人选择。真实 D/Rmax 与正式跨主机
资格不能靠更多合成通过项填补。上述分支继续停止，旧失败与实验档案保留。

本轮精确命令、源码 pin、专项及目录回归范围记录于
[联合本地验证报告](cross-runtime-signed-evidence-test-report-v1-20261006.json)。
上一轮 [Node 签名归档报告](signed-local-evidence-node-test-report-v1-20261006.json)
为历史 364 项目录回归；计数不相加成独立试验或统计样本。
下一项安全本地推进是补版本化的双格式请求入口与独立 Node 路由检查，保持
`safeToApplyResourceEffect=false`；不能将此下一步替代真实资格或缩小最终目标。
