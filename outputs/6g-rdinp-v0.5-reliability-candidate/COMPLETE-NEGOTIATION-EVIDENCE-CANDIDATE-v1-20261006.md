# 完整协商本地证据联合对账候选 v1

日期：2026-10-06。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
本候选不修改生产 Schema、线上枚举、协议终态或 D1–D11 决策。

## 修订动机和可复现证据

既有双向丢包历史检查能校验每阶段发送、到达、生成响应及选中响应的关联；
账本 v3 能在单一只读快照校验选中消息和资源业务结果。
但分别通过不能证明两类证据在全部重试记录上的一致性。

新测试 `test_individual_auditors_accept_missing_nonselected_attempt_but_join_rejects`
生成合法的第二次 INTENT 请求和被丢弃的关联响应，却不把第二次请求写入账本。
既有两个检查分别通过；本联合检查拒绝。
另有可复现负例：非选中 INTENT 响应改为另一合法拒绝理由、非选中 COMMIT
响应改为另一资源 epoch，并重算业务摘要，单独收发检查仍通过，联合检查拒绝。
这些是本地合成一致性缺口，不是历史网络实验失败或远端缺陷报告。

## 候选接口

`complete_negotiation_evidence_v1.audit_complete_negotiation_evidence_bytes(`
`plan_raw, trace_raw, pairs, request_histories, request_drop_histories,`
`arrival_histories, response_drop_histories, ledger)`

输入含同一套精确 plan/trace 字节和选中请求–响应对；每阶段按调用方声明的
发送顺序给出请求字节与严格布尔丢包值、按响应发送顺序给出到达映射与响应丢包值。
沿用原候选的无网络复制约束：一次报告为送达的发送必须对应一次到达；
相同请求的多次重发可以分别到达。重排序不要求到达顺序等于请求发送顺序。

只支持完整的 `RESOURCE_COMMITTED` 四阶段和 `RESOURCE_REJECTED` 两阶段。
不能用后来已提交的账本升级客户端 `UNKNOWN / RECOVERY_REQUIRED`。
这是已知终态、可信接纳路径的离线对账接口，不覆盖 PROBE、非法请求或其他恢复分支。

## 联合检查语义

1. 同一输入先通过既有 trace/transcript、请求发送历史、双向到达/丢包关联检查。
2. 源账本必须为已提交、文件型 SQLite；活跃源事务拒绝且不由审计器提交或回滚。
3. 打开独立 `mode=ro` 连接，启用 `query_only`，在一个读事务中建立快照。
   源对象配置与快照 metadata 必须一致；调用账本 v2 检查、后续行读取、摘要投影
   均使用该事务。内部复用 v3 的只读账本视图，不改写 v1–v3。
4. 对选中 negotiation，将全部声明到达请求按 `(phaseId,messageAttempt)` 去重，
   与该快照的全部持久化 attempt 行精确比较：initiator、JCS 完整签名对象摘要、
   messageId、nonce 均一致。缺行、遗漏已有行、额外行均拒绝。
   被丢弃且未到达的请求不要求持久化；重复同 attempt 到达不要求多行或多次效果。
5. 包括报告为丢弃的非选中响应在内，每个生成响应的业务 body 和稳定上下文
   必须与持久化 decision 或 receipt 相同。完整 wire 响应未存于账本，
   因此该项只叫业务结果 co-record 一致，不叫响应实际发送的独立证实。

成功返回 `localEvidenceChainConsistent=true`、`atomicSnapshotBindingVerified=true`。
`valid` 是有限输入与同一快照的一致性结论，不是可靠性定理通过：
`requestLossBoundsHeldInGivenTrace` 和 `responseLossBoundsHeldInGivenTrace`
独立反映给定有限记录是否满足注册界；界失败可以与 `valid=true` 同时出现。
历史缺失、身份矛盾、未知终态、非严格布尔观察、快照不可读均 fail closed。
部分检查标志只说明该子检查完成，最终结论必须读取 `valid` 和 `errors`。

## 本地 manifest 摘要

返回的 manifest 绑定精确 plan/trace 字节 SHA-256、协商 ID、审计时钟读数、
每阶段选中请求/响应的 wire SHA-256、有序请求发送/丢包表、
有序到达请求/生成响应/响应丢包表以及同一快照的协商投影 JCS SHA-256。
整个 manifest 再做 JCS SHA-256，便于后续引用与漂移检测。

区别：wire 摘要保留输入序列化差异；账本的 signed-object 摘要和协议
`requestPayloadSha256` 使用完整对象的 JCS 规范化，不能误称原始传输字节摘要。
投影包含本候选列序的 metadata、该协商行、全部该协商 attempts 和 audit 行。
它不是完整数据库导出，不包含影响全局 invariant 的其他协商行，也不含原始消息。
manifest 哈希不提供真实性、独立复算、自足归档、签名认证或不可篡改保证。

## 验证和剩余证明义务

14 个本地测试覆盖两种已知终态、缺失/遗漏非选中 attempt、真实本地持久化
重试、丢弃请求、多次同 attempt 到达、替代决策/收据、有限丢包界失败、
摘要复现及序列化漂移、源数据不变、WAL 并发写后仍保持旧读快照、
未知终态不升级、metadata 错配、活跃事务和观察形状错误。
使用 dummy signatures、固定合成时钟和临时数据库，未运行网络实验。

快照可能是并发写入前的较早一致版本，不代表审计结束时最新状态。
到达顺序、响应实际发送、持久化动作时间和资源事件之间尚无独立时间桥；
尤其不能由本检查推出额外重试发生在 COMMIT 之前、事件日志时刻是效果线性化点，
或实际资源控制器已实施分配。签名、来源认证、时钟资格、真实 D/Rmax/C/V 硬界、
资源独立观察、未来丢包界、host/full qualification 均保持 false。

下一步本地工作：定义版本化、自足且闭合的证据导出合同，保存原始消息、
完整快照及此 manifest，并加入独立重放和漂移负例；不得据此冻结科学参数。
D7 的 registry→plan→evaluation 无损身份链是另一个已存在的候选分支，
本修订不修改其批准状态。所有 D1–D11 和正式跨主机资格仍待负责人及证据门禁。
