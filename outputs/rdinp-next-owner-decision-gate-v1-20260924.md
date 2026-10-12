# 下一道研究负责人决策门禁：先 D1，后 D7

状态：**评审提案，不是决定、冻结、审批或远程运行授权**。截至 2026-09-24，D1–D11 均为 OPEN；V3-B0 与 V0.5 候选仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

## 为什么先问 D1

现有 V0.5 仅在双方丢包/处理/时钟/资源租约都满足**显式上界**时给条件式协议命题；Day60 单主机矩阵与 V3-A2 跨主机应用网关资格都不能提供真实无线或主机的 D/Rmax 硬界。有限样本最大值也不能自动升格为确定性上界。原始[冻结前决策登记表](rdinp-v3b0-freeze-decision-register-v1-20260924.md) SHA-256 为 `62f8a6d173fec67913e4a7f7eab50036bba96879a35e16abc84d6ef7f8a2b75e`；[负责人输入表](rdinp-v3b0-owner-decision-intake-v2-20260924.json) SHA-256 为 `4e436c2f30b20d173a2641dcaf159675e226136fcef1640bb57ff7fcccb4043a`，其中 D1 尚未选择，D7 标记 `PENDING_D1`。

请研究负责人先选 D1 主张层级：

| 选择 | 对最终协议的含义 | 当前证据可否直接支持 |
| --- | --- | --- |
| A：仅条件式确定性 | 发布清楚列明 B、D、Rmax、资源/时钟前提的条件命题；实际运行域未满足硬界前，不声称主机/无线保证 | 可继续写候选规范，**不能**宣称真实网络已资格 |
| B：仅指定运行域统计资格 | 预注册 p、family-wise confidence、M、独立 block、N、分层、排除项与统计方法；结论限定于该运行域 | 当前参数/样本和独立性未冻结，不能直接发布 |
| C：两条结论分开（建议评审） | 保留条件式协议定理；真实环境若无法给出硬界，只能另报统计性 profile 结果，绝不互相替代 | 与目前证据边界最一致，但**尚需负责人确认** |

若选 A 而暂不做统计路线，D7 本阶段可记为“不适用”，仍需 D2/D3/D6/D9/D10/D11 等适用决定，并在规范中标明主机/无线资格未取得。若选 B 或 C 中的统计路线，才继续 D7；不能先拍定 24 次或 72 次重复，再倒推 p/c/N。

## D7 随后的具体分歧

开放的[D7 日程](rdinp-v3b0-statistical-claim-schedule-v1-20260924.json) SHA-256 为 `7ece2f2641011f17377668f3f3d3f5dd59b9e90e1f729966d46a2edf5c1bf781`，目前 `strata=[]`、`claims=[]`、`approved=false`。若故障层与运行层的笛卡尔组合各自为 claim，需让源层身份与 `faultStratumId` 完整经过 registry、plan、evaluation、builder/ledger/聚合器，并把每个 claim 都计入 M 与完整覆盖分母；[独立候选身份链审计](rdinp-v3b0-d7-registry-v2-candidate/README.md)目前为 29/29 Python/Node 合成测试，不是实际流水线。

另一个选择是把故障层作为一个 claim 下的预注册条件集合。这样不能把不同故障条件的样本直接混池、把弱层的失败平均掉；必须另定“每条件均过门禁”还是联合事件、独立单位、覆盖方式及 M 的统计解释。当前没有这种方案的可执行聚合器。**建议先评审前一种显式分层方案**，因为身份/分母更容易审计；代价是 M 和每 claim 所需 N 可能增加。没有负责人决定前不得把任一方案写成生产 Schema 或资格结论。

### 源 `stratumId` 如何进入身份链

V2 候选的下游身份键含 `(claimId, operationClassId, runtimeStratumId, faultStratumId, claimMetric, independentBlockId)`，未携带源 `stratumId`。若两个不同源 `stratumId` 指向同一 runtime/fault 对，这两个源层会在下游键中合并。候选审计现拒绝这种别名；它由此采用“runtime/fault 对就是源层语义身份”的待选约定。

负责人需在以下方案中决定：

| 方案 | registry→plan→evaluation 字段 | 影响 |
| --- | --- | --- |
| A：runtime/fault 对为唯一身份 | 继续使用 V2 六字段键；每个 pair 在源日程中只能出现一次 | 同 pair 的源层必须合并或改 ID；拒绝别名保护身份唯一性，但不保留原始 `stratumId` |
| B：源 `stratumId` 也属于身份 | 新版本在每层完整键中增加 `stratumId`，并逐层绑定 schedule | 可区分同 pair 的不同源层；身份键和可能的独立 claim 数改变，须重算 M/N 与全部下游 Schema/聚合器 |

建议仅在负责人确认 `stratumId` 是稳定、独立的预注册语义标识时选择 B；否则选择 A 并在 schedule 规则中禁止同 pair 多 ID。不能只靠 SHA pin 决定这个语义问题。

## 请求的最小输入

1. 先确认 D1 选 A、B 或 C，并说明目标运行域是否计划申请统计资格。
2. 若统计路线适用，再确认故障层是独立 claim，还是同一 claim 内的预注册条件；同时给出目标 p、family-wise confidence、独立 block 定义和覆盖/排除原则。M、N 应由完整 claim 清单和已选方法计算，不能以已有重复次数代替。
3. 若 D7 使用独立 claim，请选择源层身份方案 A 或 B；若选 B，确认 `stratumId` 的稳定语义来源。该选择会决定 registry→plan→evaluation 的完整键和 claim 总数。

本卡片只整理既有决策依赖。收到决定后，仍须版本化输入表/日程/Schema、验证批准来源并完成本地门禁；远程部署、sudo 和正式矩阵需要另行明确授权。
