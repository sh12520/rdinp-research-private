# Minimal Comparable Baseline — Design Only
2026-10-09；未实现、未运行、未改 RDINP 已验收版本。本文不是 G1–G6 新决定。B2/B3/B4 是抽象基线编号，**不是 B 运行域资格路线**。

## 1. 公平比较的服务合同
共同要求：严格双边/单逻辑权威；同身份与静态签名授权；相同业务 key、配置绑定、不可变决定/receipt；相同 SQLite 事务、容量 P/Q、不回滚存储；commitPossible write-ahead；相同 lease 不续租与 strict durable tail；相同 boot/cleanup/offline recovery；相同双向损失流/时钟/调度/并发界；相同 deadline equality 和 knowledge/UNKNOWN 语义。

核心服务投影 Π：
1. reserve 成功后有可验证的不可变资源承诺 token，容量已经占用；
2. matching authorized commit 最多生效一次，durable-before-expiry；
3. stable signed receipt/永久 NOT_APPLIED 可重放；
4. timeout/problem 不是拒绝；已经获得 COMMITTED 知识不倒退；
5. 声明条件可行时按时发布；条件失败不得伪称成功。

Π 不含冻结合同特有的“已处理 INTENT_REPLAY 的 DB witness”或“每类决定必须两次观察才算 complete”。这些是额外可观察要求，不得在比较时悄悄删除并称为完整等价。

## 2. 三种抽象参考方案
| 方案 | 交换序列 | 保持/不保持什么 |
|---|---|---|
| B2 最小核心基线 | RESERVE → COMMIT；有需要时离线同 key 查询/重放 | 满足 Π；一次有效 COMMITTED 足以知道效果。不是冻结四阶段 conformance |
| B3 双效果观察基线 | RESERVE → COMMIT → RECEIPT_QUERY/重放 | 保持 Π 并提供第二次效果观察；第一次 receipt 已确定知识，第三步失败不能撤销。没有第二次 reserved decision 观察/处理 witness |
| B4 精确冻结服务 | INTENT_INITIAL → INTENT_REPLAY → COMMIT_INITIAL → COMMIT_REPLAY | 保持全冻结额外政策。它就是当前比较对象，不用修改它制造基线 |

若 Owner 要求完整相同四阶段外部轨迹，B2/B3 不等价；必须比较 B4 或另有明确定义的 trace refinement。若研究核心是不可逆资源效果、知识与截止，Π 是透明且合理的相同功能比较域。论文应同时报告额外政策差异，不能用投影“证明”完全兼容。

## 3. B2 伪代码（仅文档）
客户端：
- 固定 immutable start、身份/配置、deadline，先持久化；
- RESERVE 使用有界非退役 attempts；严格 cutoff 的 private selection 经过验证，持久化后才可消费；
- 将绑定的 reserve decision/token 纳入 COMMIT 请求，先持久 commitPossible；
- COMMIT 使用同等 retry/latch；真实 receipt 先持久保存知识，再处理 winner；
- 发布 COMMITTED/NOT_APPLIED 或带保留知识的 RECOVERY_REQUIRED；HTTP 错误不代替权威结果；不自动换 key。

权威：
- 同一锁/事务做身份校验、attempt/raw/nonce 唯一性和 retained response；
- RESERVE：不存在时按 U+x≤Q 原子预留并保存 decision；存在时稳定重放，不续租；
- COMMIT：要求已有 matching reservation、token/config/epoch 和授权。先返回已存 receipt；否则严格尾段 guard 后原子生效/永久拒绝，效果与 receipt 同事务；
- 不存在的 reserve、token 不匹配、非法首次 query 不能产生资源效果；
- cleanup、boot fencing、confirmed 永不因 lease 回退与冻结方案一致。
- 合法重复请求仍生成有效相关回复；所有范围外 failure/exception 保持 UNKNOWN，不猜测 rollback。

B3 只增加读已有 receipt 的交换；它不能首次 commit，且不续租。假设内恢复仅对已有存储查询，不引入新的在线恢复协议。这里的“可选查询”描述比较方案，不授权加入冻结实现。

## 4. 构造性性质比较
资源不超售由共同 admission/commit 转移的归纳保证，与交换数无关。
唯一不可逆结果由稳定 key + 原子 effect/receipt + 不回滚存储保证，与第二次 INTENT 是否存在无关。
COMMIT 的 token/digest 绑定证明请求针对已有预留；它不证明共同知识，也不需要额外单独 replay 才能保证 Π。
B2 收到一次真实 receipt 后 S={1}；增加相同 receipt 不增加诚实权威下效果知识。
请求/回复丢失引起 UNKNOWN 的可能性三者都保留；没有有限 ACK 链能在任意丢失下给无条件在线关闭。

因此存在满足 Π 的 B2 构造，足以否定“四阶段是 Π 的逻辑必要条件”。这不是所有实现的机检等价证明，不是基线已运行，也不是对恶意主体/不同故障模型的结论。
B4 的额外 INTENT_REPLAY witness 证明服务器处理过该消息；它**不证明客户端已经收到历史回复**。两次效果确认/两次决定观察是有效政策，但未发现超出Π的新资源安全性质。

## 5. 时间、lease、消息、持久化成本
用相同每交换 H=(K−1)R+C、阶段间 d、初始化 Ibar、最终 V 作符号对齐。只有同等处理负载下的 C/d/V 可比，不声称实测相等。

| 指标 | B2 | B3 | B4 |
|---|---:|---:|---:|
| 无丢失逻辑 request+reply | 4 | 6 | 8 |
| N=K 时全部交换的逻辑消息上界 | 4K | 6K | 8K |
| 一般计划上界 | 2ΣN_i | 2ΣN_i | 2ΣN_i |
| 完成充分预算 | Ibar+2H+d+V | Ibar+3H+2d+V | Ibar+4H+3d+V |
| 首 COMMIT 前 start-based prefix | Ibar+H+d | Ibar+H+d | Ibar+2H+2d |
| 基本业务效果转移 | reserve、commit | reserve、commit | reserve、commit，另有 replay prerequisite 元数据 |
| 客户端选中回复的持久 winner 次数 | 2 | 3 | 4 |

B4 相对 B2 的符号额外预算为 2H+2d，相对 B3 为 H+d；首 COMMIT prefix 比 B2 多 H+d，并通过 clock conversion 影响保守 lease guardability。应重算各自 cutoff/lease，不复用不匹配数字。
这些是上界公式/无丢失序列计数，**不是成功率、平均延迟、吞吐、TCP 包或 fsync 实测值**。replay 的审计/身份日志仍可能写盘；不能凭“只读业务”假定无持久化，精确次数需路径证据。
B2 不是所有协议的全局最少轮数：如果放弃独立 reserve API，单次 allocate/commit 服务可能更少；该服务不属于当前公平比较。

## 6. 最小证据需求（尚未执行）
| 要回答的问题 | 最小证据 | 失败/反驳条件 |
|---|---|---|
| Π 是否真相同 | 共同状态/故障/输入合同；效果及知识投影；原子步骤逐项模拟 | B2 需要更强信任/存储或少处理一种故障，则不公平 |
| four-phase 额外保证是否非平凡 | 找出满足Π而违反真正应用需求的 B2 轨迹，解释 witness 的独立需求 | 只有“规范规定四阶段”循环论证，不构成理论贡献 |
| 时间公式是否实际可用 | 每个事件分界、全部成本预算覆盖和条件失败保留 | 用 RTT代C、漏I/d/V、隐藏 tail 或无限等待 |
| 实现成本差异 | 将来同版、同DB/签名/负载/损失 schedule 的隔离基线；保留所有失败 | 禁用基线鉴权/持久化，或减少基线功能制造优势 |
| UNKNOWN与效果 | request loss、response loss、first receipt后第二失败的匹配轨迹 | timeout算NOT_APPLIED，或丢失既有知识 |

## 7. 待批评价设计与成本
最高 ROI 顺序：先完成纸面 refinement/最近工作核查，再决定是否实现隔离基线。本轮只完成纸面设计。
未来如另批本地基线/有限检查：预计单研究者5–10工作日，可能发现Π定义或映射需修订；不需要服务器，但属于新实现/测试，当前未授权。
最小 B 只有在选定跨主机运行域或性能 claim 时才需要：一个明确域/两端点/一种承载，不扩多方。需要主机/身份/端口/动作/故障注入授权、固定来源/信任/存储/clock/负载、预注册分母及退出规则。预计准备/有限执行5–10工作日仅供规划；取不到可辩护硬界时，不能承诺获得硬实时资格。
不建议先做车辆大仿真、LLM议价、物理控制或多云矩阵；它们不能替代上述功能公平性和新颖性问题。

