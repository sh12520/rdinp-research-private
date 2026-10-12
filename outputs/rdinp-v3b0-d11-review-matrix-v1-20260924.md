# RDINP V3-B0 D11 评审矩阵（非绑定草案）

状态：供研究负责人评审；不是已批准协议语义、生产 Schema 或端点实现要求。背景证据见 `rdinp-v3b0-freeze-decision-register-v1-20260924.md`、D11 race analysis v1、FINISH visibility analysis v1/v2 与 operation-ledger reducer v2。

## 必须分开的决定

| 决策轴 | 候选 | 协议语义 | 主要取舍 | 实现/证据门槛 |
|---|---|---|---|---|
| RTO 到期后的 attempt 生命周期 | A：不退役旧 attempt | 已发出的任一 attempt，在 operation deadline 前仍可能带来成功响应 | 可利用迟到但有效的回应；必须绑定同一逻辑操作与请求摘要，旧响应不能覆盖已锁存终态 | 对重复请求、响应内容一致性、attempt 身份及双响应竞争做状态机与 endpoint 测试 |
| 同上 | B：RTO 时退役 attempt | 以已注册的操作线性化点判定 `>= sendtoReturnMonoNs + RTO`；该点等于 cutoff 即超时。若选 L1，使用 semantic decision；若选 L2，使用 terminal latch。迟到/在 cutoff 同时刻锁存的响应不能胜出 | 规则清晰、失败关闭；较晚但有效的旧响应会被拒绝 | 同一个已冻结时点必须同时决定退役和竞争响应胜出；测试 RTO 边界相等、锁竞争和接收早/语义判定早但锁存迟 |
| 操作终态线性化 | L1：语义校验完成 | 身份、摘要、业务规则检查完成时决定胜负 | 语义事件直观，但多个 worker 仍须原子化胜者登记；不能以日志顺序推断唯一成功 | 记录 semantic decision 和唯一 winner ordinal；并发执行需验证 CAS/锁与 deadline 检查原子性 |
| 同上 | L2：terminal latch | 唯一终态成功锁存时决定胜负 | 与可观察状态跃迁吻合；锁/事务排队耗时进入终态时延 | 在原子锁存临界区读取本机 monotonic 时钟；只允许一个 winner；幂等终态不被迟到事件改写 |
| Deadline / `Rmax` 的终点 | E1：semantic decision | 校验完成须严格早于 cutoff；另报告锁存耗时 | 与“响应语义有效”的测量吻合；可能存在 decision 早于 deadline、latch 已越界的情况 | ledger 分开记 receive、semantic decision、latch；不能把 logger timestamp 当 latch |
| 同上 | E2：terminal latch | 唯一成功终态必须严格早于 operation deadline；`Rmax` 也可要求覆盖到 latch | 直接约束本地操作何时真正结束；需要将锁争用/排队纳入时序预算 | endpoint 必须在同一原子区域采样与裁决；`AT` 边界的结果预注册为失败 |
| 服务端状态可见性 | S1：权威线性一致存储 | 成功 PROBE 响应只在样本/幂等记录事务提交后发送；FINISH 读取同一权威线性一致状态 | 对已确认样本提供直接 read-your-writes 保证 | 证明事务提交先于 ACK、FINISH 快照读一致、快照结果被唯一终态锁存 |
| 同上 | S2：提交水位/版本令牌 | ACK 携带持久提交版本；FINISH 携带所需水位，服务器在固定截止时间内等待读水位追平 | 可支持副本读取，但增加 wire 字段、版本比较和有界等待 | 需要版本化 Schema、单调水位定义、跨重启持久化、等待预算及超时拒绝规则 |
| 同上 | S3：最终一致读且无水位 | 读到少量或缺失已确认样本时仍无法区分传播延迟与真实缺失 | 不足以支持“确认成功后 FINISH 确定性看全”的主张 | 不作为确定性成功路径；只能明确标记未确认/失败，或先改为 S1/S2 |

## 现有模型能支持什么

- 两个独立 PROBE、commit-before-send、FINISH 线性一致读：70/70 个有限偏序交错在 FINISH 时都能看到两个已确认样本。
- 两个 PROBE、commit-before-send、最终一致副本：6,692 个交错里有 2,492 个在 FINISH 读时少见至少一个已确认样本；这些是拓扑交错数量，不是概率或实测频率。
- 两个 PROBE、响应先发后提交：15,910 个交错里有 9,630 个出现 FINISH 读不全已确认样本的窗口。
- read 与 terminal latch 之间可发生可见状态变化；必须把终态决策点定义为 read snapshot 或 atomic latch，并确保另一阶段不会重新计算/改写结果。

以上只支持合同候选与负例构造，不能证明实际数据库隔离级别、端点线程安全、跨主机时钟上界或网络资格。

## 建议进入评审的单一候选（尚未批准）

为使下一版材料有一个可实现、可测试的收敛目标，机器可读候选 profile 暂选 `B + L2 + S1`：RTO 到期退役 attempt、以本地主机 monotonic 时钟下的 atomic terminal latch 作为唯一胜出点、服务端使用单一权威线性一致状态并在 PROBE 成功 ACK 前先提交记录。对 A 的取舍是：V3 PROBE 每个新 attempt 都生成新锚点和独立样本；退役策略使过期样本不能复活并简化目标成功 attempt 的判定，但在运行时响应界不成立时会更早失败。L2 使竞争结果由一个实际状态转移确定，并把锁存排队纳入 `Rmax`；S1 避免在 V1 中引入尚无版本化 Schema 的复制水位。若后续必须多副本，应升级为有显式提交水位/有界追平的新协议版本，不沿用 S1 假设。

这是设计建议，不是用户或研究负责人批准。机器可读档案 `rdinp-v3b0-qualification-candidate-profile-v1-20260924.json` 与闭合 Schema 明确把 `approved=false`、`qualificationEligible=false`、`formalHostRunAllowed=false` 固定下来；D/Rmax 仍未取得可辩护运行时上界，不能因此启动或宣称正式资格。

## 冻结前最小出口条件

1. 研究负责人明确选择 RTO attempt 生命周期（A/B）及终态线性化点（L1/L2）；组合必须有一句无歧义的规则说明迟到响应和竞争响应。
2. 明确 deadline 与 `Rmax` 分别落在 semantic decision 还是 terminal latch；定义相等边界，并继续同时记录候选时点以便复核。
3. 选择 S1 或 S2；若选 S2，另行批准 wire-schema 变更。任何有限等待都消耗 immutable operation deadline，超时失败关闭。
4. 将选择同步到参考模型、状态机、消息 Schema、ledger event contract、服务器事务/锁实现、Windows 客户端终态 CAS 和负例测试；更新 preregistration hash 与 aggregator snapshot。
5. 在真实 endpoint / 数据库实现经过双端本地并发与重启测试前，不宣称跨端确定性资格，也不运行新的正式矩阵。

当前状态：D11 / storage visibility 均 `OPEN`；没有自动替研究负责人作出语义选择。
