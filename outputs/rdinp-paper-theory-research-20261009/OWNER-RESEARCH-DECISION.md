# Owner Research Decision Package — RDINP
2026-10-09。状态：READ_ONLY_RESEARCH_COMPLETE_WITH_DISCLOSED_GAPS / A_ACCEPTANCE_UNCHANGED / NEXT_OWNER_DECISION_REQUIRED。
本轮只新增五份研究文档；未修改冻结合同、G1–G6、实现、原始证据或 v30；未运行协议、测试、枚举/模型或实验，未访问实验主机，未开启 B/Release。

## 1. Owner 最需要知道的判断
**现有成果有论文素材，但尚未证明具有足够的新理论创新，也未达到 paper-ready。** 推荐协议工件/系统方法论文，而不是新共识算法、强纯理论论文或高性能 6G 系统论文。
最强主线仍是**显式时间—租约—效果知识合同及其可审计实现细化**。本轮已把主线写为可反驳命题，并推导受限模型的紧计数、联合充分域、知识投影和阶段成本；这些推导不能直接命名为文献首创。

新颖性风险比上一轮更清晰：RIFL 已讨论 ambiguous outcome；GRASP 的 ASA 指南已有具体资源事务；PROMPT 和 Timed Atomic Commitment 已研究实时提交/预留。不是空白领域。TAC 全文对应尚未闭合，当前不能签发联合理论的原创性结论。

A 已验收与此无冲突：本轮没有建立一个新的冻结版本 A blocker；本文的反例针对过宽理论推广或明确前提违例，不撤销受限 A 验收。

## 2. 四个候选科学问题：同假设审查
| 科学问题 | 已有工作 / 同条件充分性 | RDINP 实际增量 / 可证伪假设 | 最小证据 / 强度与风险 |
|---|---|---|---|
| Q1 deadline、lease、持久提交、双向丢失的联合约束 | PROMPT/TAC 已直接研究实时提交与预留；RIFL 解决持久重试。尚未核实 TAC 在相同模型的全部等价性，不能称无人解决 | 一套完整事件预算与合同/源码/证据对应；假设：所有公开前提成立时联合不等式保证按时合法完成 | m 阶段归纳、独立 guardability、全文逐项对照及 refinement。**首选主线，组合/工件强于纯理论；创新性中高风险** |
| Q2 I/H/d/V、非退役 retry 与 latch 的一般化理论 | 实时串行组合/重传本身已知；BRP 有直接邻近模型 | 给 K 受限紧下界及充分域，分清 upper/持久/发布；假设：模型内 N<K 存在合法失败，域内全部成本可界定则成功 | 对抗构造和严格事件定义已给；全局最优/必要域没有证明。**解释价值中等，独立强理论偏弱** |
| Q3 效果知识与确认终态分离 | RIFL/BRP 已有未知结果语义；经典持久证据即可保持知识 | 显式 S 集合与确认次数投影；假设：真实持久 COMMITTED 知识不因后续确认失败扩大为未知 | 抽象交集证明 + 既有实现见证；媒体丢失/签名欺骗不在内。**正确且必要，但新知识理论贡献弱** |
| Q4 四阶段提供何种不可替代保证 | 同等 durable reserve→commit 能满足核心安全/知识投影 | 比较构造表明核心不要求四阶段；独有的是额外处理 witness/双观察政策 | 公开Π投影与额外语义、成本公式；若找到不可替代应用需求再强化。**阶段最小性主张应放弃，不能制造弱基线** |

主线选择建议：Q1 为核心，Q2/Q3 为支撑，Q4 作为诚实的设计权衡/反驳检查，不另扩协议。Owner 尚未批准新的论文定位/比较合同。

## 3. 本轮实际完成和交付入口
| 产物 | 实质增量 |
|---|---|
| [RESEARCH-CLAIM-CARD.md](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-paper-theory-research-20261009/RESEARCH-CLAIM-CARD.md) | 一页科学问题、四项可证伪假设、创新性止损条件 |
| [CLOSEST-PRIOR-WORK-MATRIX.md](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-paper-theory-research-20261009/CLOSEST-PRIOR-WORK-MATRIX.md) | 11项近邻来源、阅读深度/版本限制、逐 claim 对照；补 PROMPT 全文与 ASA 资源流程，收紧原创范围 |
| [JOINT-THEOREM-AND-PROOF.md](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-paper-theory-research-20261009/JOINT-THEOREM-AND-PROOF.md) | L1–L5/T_joint、联合充分域、受限 tight count、独立 lease 预算、知识单调投影、不可行性与保守拒绝区别 |
| [MINIMAL-BASELINE-DESIGN.md](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-paper-theory-research-20261009/MINIMAL-BASELINE-DESIGN.md) | 公平 B2/B3/B4 纸面构造、Π/额外政策差异、消息/时间/持久化成本、待批证据设计 |
| 本文件 | 成立/未成立判断、固定来源、三个最高ROI任务及集中待决事项 |

## 4. 哪些结论成立，哪些尚未成立
| 等级 | 当前可说 | 不可升级成 |
|---|---|---|
| PROVEN（手工抽象） | 受限单回复模型 K 上下界；串行事件预算归纳；容量归纳；不可变回执唯一性；证据集合单调性；B2 核心投影的构造性可行 | 新算法最优性、机器检查、全程序证明、独创定理 |
| CONDITIONAL | 联合成功截止、strict durable tail、有效 lease、清理与知识真实性；需所有独立环境/实现假设实际成立 | 普通OS/SQLite硬实时或断电保证 |
| TESTED_ONLY | 既有同版52项=原39+新增13，本地HTTP/签名/SQL/异常样本；本轮没有新增或重跑 | 全状态正确性、B 统计资格 |
| UNRESOLVED | 最近实时事务等价性/完整新颖性、全程序refinement、可辩护实际时间界、公平基线运行价值 | paper-ready、正式Release或完整研究目标完成 |

四阶段不必要性是对Π核心服务的结论；对冻结完整四阶段轨迹不成立。已知效果与“complete”政策不同，不能在基线中改变定义却声称完整等价。
T_joint 的理论强度目前是基础引理组合；相较已有理论的新增价值主要在精确事件覆盖和证据义务，不在发明相加或持久去重。

## 5. 新反例与审查修正
- 双向损失：q=r=1，前三请求 L/D/L、唯一回复丢失，合法却无结果；说明三次不能保证，第四次才有保证。
- RTO 退役：零丢失且 C>R，所有回复都可失去资格；支持既有 G1 非退役选择，不是新语义。
- cutoff：receive/verify 在界前不够；validated upper 恰等号必须拒绝；durable winner 与 trace latch 不能混为同一事件。
- 尾段：guard 通过而真实 tail 超界，已提交效果不能事后抹掉；后监测不证明事前硬界。
- 保守 lease：很长 I 在 reservation anchor 前，实际资源 lease 仍可能充足，但 start-based 检查拒绝；否定“拒绝配置就是物理不可行”。
- 知识：已有真实 COMMITTED 后第二确认失败，不得回退 UNKNOWN；新增同值回执在诚实权威模型内不增加效果知识。
- 手工复核修正了一个拟用反例：D/L/D 且两回复全丢违反 r=1，最终采用 L/D/L。校正 TAC 的1991期刊题名为 Timed Atomic Commitment，不混用1989题名。

这些均为文档中的推导/反例，不是新增测试运行发现。未更改任何已验收安全或活性承诺。

## 6. 最高 ROI 的三个后续任务（本轮结束后不自动执行）
时间均为单研究者集中工作日粗估，不是发表/资格承诺。

| 顺序 | 最小完成条件 | 工作量 / 权限 / 失败风险 |
|---|---|---|
| 1. 关闭最近工作等价性审查 | 获取 TAC 出版全文并固定作者稿对应；补 BRP 证明节和近期动态协议 commit，逐项核对联合域/事件/例外输出 | 2–4日，访问材料可能额外等待；只读、不需服务器。**高风险：核心组合已被覆盖**，则诚实转工件贡献 |
| 2. 独立 proof/refinement 复核 | 对 L1–L5/T_joint 的前提依赖、时钟单位、C(R)/并发及 lease 因果链作逐义务审查；固定代码所有效果/知识路径映射 | 5–8日人工审查，不需服务器；若要运行机检/新有限模型，需另批。**中风险：只有简单组合，不能支撑纯理论** |
| 3. 验证公平最小基线与实际额外政策价值 | Owner批准Π/完整政策比较域；先纸面模拟关系及应用需求，再决定隔离实现/本地匹配证据 | 纸面2–3日；若另批实现/验证加5–10日；当前冻结下不能执行后者。**中高风险：简化方案成本更低且核心保证相同**，需报告而非修饰 |

依赖：1/2可并行研究，但论文主张最后要同时闭合；3的实际比较必须先决定同等功能范围。没有这些证据前不应先投大规模 B。

## 7. B 是否必要
**现在不必要，也没有启动授权。** 条件式规范/工件主线可先论证抽象性质和可追溯本地实现；B 不能证明创新性或补成全程序证明。
只有选择“指定真实域中的符合性/统计/成本收益”claim 时才需要最小 B：一个域、两端点、一种承载、单逻辑资源权威。主机/账户/地址端口、允许操作及故障注入、存储/boot/clock/负载模型、失败保留/分母/退出规则须另批并预注册。测得最大值不是硬界；普通主机若没有可辩护 worst-case 来源，只能报告条件与观测，可能永远不能签发硬实时资格。

## 8. 集中 Owner 决策（未替 Owner 选择）
### D1 — 论文主贡献定位
- A：协议工件/系统方法，主打联合合同+细化证据，明确组合贡献；理论新颖性风险较低，但仍需可复用价值。
- B：纯理论，要求新的非平凡必要性/最优性或严格细化结果；当前不足，工作/失败风险高。
- C：指定域系统/性能论文，必须公平基线及后续B；成本较高，B不能修复原创性不足。
- 推荐：A；先补近邻全文，禁止使用“首次 deadline commit/更强 exactly-once/四阶段必要”卖点。

### D2 — 公平比较的等价合同
- A：Π核心服务 + 单列额外政策；比较B2/B3/B4，最能检验四阶段代价。
- B：完整冻结服务，包括双决定/双回执及INTENT_REPLAY见证；B2/B3不等价，不能宣称功能相同。
- C：先给出真实应用为什么需要额外见证的需求，再决定对齐范围；较慢但可揭示实际价值。
- 推荐：A，同时保留B的完整差异声明；若无应用需求，不包装额外阶段为安全创新。

### D3 — 下一阶段执行权限
- A：继续材料/人工证明与纸面基线，保持代码和所有运行冻结；风险最小，不能得到新运行比较。
- B：单独授权隔离抽象机检/基线本地验证，仍不改验收源码、不启动真实B；可强化证据但可能证明简化方案足够。
- C：立即申请真实B；需另列主机动作等完整授权，当前ROI较低。
- 推荐：先A；完成最近工作差异审查后，再按明确义务申请B选项。此处字母B指权限选项，不是自动解除B资格冻结。

可由 Owner 提供 TAC/BRP 合法全文副本以关闭访问缺口；无需为了获取材料改协议或启动实验。

## 9. 固定基线与恢复 checkpoint
本轮分析实际读取冻结 source/CONTRACT.md、CONDITIONAL-PROOF.md、contracts.py、initiator.py、authority.py、events.py，并读取已有验收/运行/review记录；不只依据摘要。关键源码在当前候选根与捕获 source 的字节一致性只读核对。没有重新签发/重算旧验收或补造历史结果。

| 身份 | 固定值 |
|---|---|
| sourceSnapshotId | sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d |
| runArtifactId | sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6 |
| archiveId | sha256:8e7f56aa7c8acb999d0834e1b046493822a7da358c47bd8bbc239fdf6a0acf79 |
| historical deliveryId | sha256:1b7a0e5cd7bb3348271c91c482b920fc5e6037bc694a4486d6242ba97cd7f7b1 |
| gitHead | null；本轮 git rev-parse HEAD 仍返回 not a git repository；未初始化 |
| 本轮新 runArtifactId / archiveId | 不创建；五份文档不是新协议运行或旧archive的组成部分 |

可审计入口：
- [已生效 Owner 验收](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md)
- [原 PAPER-RESEARCH-GAP-REVIEW](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a-local-acceptance-and-paper-review-20261009/PAPER-RESEARCH-GAP-REVIEW.md)
- [冻结 CONTRACT](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONTRACT.md)
- [冻结条件证明](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONDITIONAL-PROOF.md)
- [保存 run receipt](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/run-receipt.json)
- [保存独立 review](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/reviews/full-v1.json)
- [外部 delivery RECEIPT](C:/Users/16043/Documents/Codex/2026-08-07/a2a-acp-adp-json-schema-6g/outputs/rdinp-a1-candidate-2-20261008/delivery-v1/RECEIPT.json)

读取小失误不当作缺失证据：曾尝试 clocking.py/clock.py，实际 Clock 在 events.py；曾尝试 delivery-envelope.json，实际封套为 MANIFEST/RECEIPT/VERIFICATION；均通过列目录/搜索纠正，未新建替代。公开 API rate-limit/全文抓取失败保留为来源限制，不绕过认证或伪造版本。

本轮使用研究问题与引文核验技能，促使贡献分层、反驳条件和全文/摘要/动态版本的严格区分。最终仅交付研究文档；所有后续权限和论文选择保持 OWNER_PENDING。**在此停止，不自动开启新增强、测试、实验或B。**

最终交叉复核补充：明确观测误差必须覆盖所需区间而非误用单端点误差；知识单调性必须由不可逆 COMMITTED/永久 NOT_APPLIED 保持，不能将临时未发生当作永久否定。此前 delivery RECEIPT 中的 PENDING 是历史封套状态，由独立 A-OWNER-ACCEPTANCE.md 追加生效，不能为一致外观重写封套。本轮没有重新验证整个归档，来源身份沿既有接受记录；关键源文件哈希另作只读一致性核对。

最后只读检查已完成（PowerShell exit0）：捕获 source 的27个文件逐一 SHA-256 与既有 identity.json 的 source pins 一致；五份新文档中所有绝对本地 Markdown 链接目标均存在。此检查不运行候选代码，不重新计算 sourceSnapshotId 的整体前像，也不证明任何协议性质或旧归档全链资格。新文档仅以当前目录保存，未嵌入旧归档。

