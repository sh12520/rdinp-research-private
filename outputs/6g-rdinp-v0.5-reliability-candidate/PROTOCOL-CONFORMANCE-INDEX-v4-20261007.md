# 协议候选导航 v4：双格式请求入口增量

2026-10-07。最终目标仍为 [最终目标与执行边界](../rdinp-final-goal-v1-20260924.md)。
本索引增量替代 [索引 v3](PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md) 的当前入口
导航；v3 的逐项最终目标证据表保留，未在本轮缩小目标或覆盖历史。
状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`，不是获批冻结或发布完成。

## 本轮关闭的局部缺口

| 范围 | 当前候选入口 | 范围限制 |
| --- | --- | --- |
| Python 双格式单请求 | `signed_http_request_v3.audit_signed_http_request_bytes` | 闭合 Schema、计划算术、已解码路由、caller 公钥和 JWS/COSE；无响应/历史/效果准入 |
| 独立 Node 双格式单请求 | `signed_http_request_node_v1.auditSignedHttpRequest` | 同九参数、本地 pin 与独立验证；非真实 HTTP router、非全输入形式等价 |
| Python 完整签名归档 | `signed_local_evidence_bundle_v2.audit_signed_local_evidence_bundle_bytes` | 全引用消息验签及新建 SQLite 重放；无可信来源/真实效果资格 |
| Node 完整签名归档 | `signed_local_evidence_bundle_node_v1.auditSignedBundle` | Schema/资源/时序/签名；不冒称 Python SQLite 重放 |
| 联合签名归档 | `cross_runtime_signed_evidence_v1.audit_cross_runtime_signed_evidence_bytes` | 相同 bytes 双侧通过与明确摘要一致；不允许单侧成功降级 |

双格式请求及独立 Node 已解码路由缺口现在已有本地候选实现。
旧 `signed_http_request_v2` 仍仅 JWS，新能力不回溯升级旧快照。
详细 API、摘要与 false gates 见 [请求入口合同](SIGNED-HTTP-REQUEST-INTEROP-CANDIDATE-v3-20261007.md)。
归档联合入口范围仍见 [联合合同](UNIFIED-LOCAL-CONFORMANCE-ENTRYPOINT-v1-20261006.md)。

`requestJcsSha256` 包含 signature 对象；JSON 拼写差异与 artifact 字符串
别名的影响不同。同 attempt 的两份可验签请求不证明合法重试，入口保持
`requestAttemptHistoryVerified=false`。有效 COMMIT 不证明 OFFER/lease/epoch/
容量等前置条件，`operationPrerequisitesVerified=false`。所有信任、nonce、
响应、真实时间/效果/网络资格及 `safeToApplyResourceEffect` 均不提升。

## 最终目标仍未闭合的分支

- 四阶段可靠性只在显式合法发送流、请求/响应连续丢包硬界、处理和时钟假设
  下有条件成立；真实 D/Rmax、转换/发布/lease 清理硬界没有新证据。
- 在线拒绝/同 attempt 冲突、失效 INTENT 重放、时间合同前像、信任/nonce、
  UNKNOWN 恢复和多方拓扑仍待负责人选择；本轮不新增错误码或生产枚举。
- D7 `claimId/operationClassId/stratumId/runtimeStratumId/faultStratumId/
  claimMetric/independentBlockId` 的历史 v3/v7 本地链保留；v2/v3 均未获批
  冻结，真实 builder/ledger/aggregator、统计参数与独立 block 资格仍缺。
- [负责人输入](../rdinp-v3b0-owner-decision-intake-v2-20260924.json) 仍为
  `approved=false / protocolDecisionFrozen=false / formalHostRunAllowed=false`。
  D1–D11 不用测试夹具的 A=9 或更多通过项代替研究负责人选择。
- 未运行端点、relay、远端、正式矩阵或实验；未取得预注册真实跨主机资格。
  双边局部检查与归档签名能力也不等于同一意图的多方共同终态。

本轮结果见 [请求互操作报告](signed-http-request-interop-test-report-v3-20261007.json)。
上轮 [联合归档报告](cross-runtime-signed-evidence-test-report-v1-20261006.json)
及更旧报告保留；测试计数不相加为独立实验或统计样本。
下一安全本地项为无效果的双格式有签名请求—响应关联审计；需线上政策或
真实证据的分支继续停止。工作目标保持 active，不能以局部入口完成冒称最终完成。
