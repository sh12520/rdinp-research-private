# Closest Prior Work / Claim-to-Prior-Art Matrix
日期：2026-10-09。有针对性的近邻审查，不是穷尽综述。没有复现实验，也未验证外部实现。本文以 research-ideation 的问题/反驳框架和 citation-verification 的一手来源核验要求收紧主张。

## 1. 来源、读取范围和可比性
下表是全文定位/定向细读记录，不把“取得 PDF”写成“独立证明了其全部结论”。引用定位据正文节号，作者稿不冒充出版版字节。访问日不等于发表日。

| ID / 一手版本 | 已核查模型、算法与保证 | 证明 / 评价及审查限制 |
|---|---|---|
| P1 GRASP，RFC 8990，2021-05，Bormann/Carpenter/Liu。[正式规范](https://www.rfc-editor.org/rfc/rfc8990.html) | §2.8.6–7、§2.10.4：轮数/超时有界；事务完整性、临时保留由 ASA 承担；安全环境并非无鉴权 | 规范条款已读；不是持久资源协议的完整证明/性能评估。不能比较裸承载与完整 RDINP |
| P2 Guidelines for ASA Design，RFC 9222，2022-03，Carpenter/Ciavaglia/Jiang/Peloso。[正文与 Appendix A](https://www.rfc-editor.org/rfc/rfc9222.html#appendix-A) | 资源池、pool lock、暂时 offer、接受/返还流程；要求稳定存储；幂等、恢复、预留 timeout 留给 ASA 设计 | Appendix A 实质流程已读；无完整故障/时限证明。Informational 指南，不是已验证实现 |
| P3 Autonomic IPv6 Edge Prefix Management，RFC 8992，2021-05。[正式规范](https://www.rfc-editor.org/rfc/rfc8992.html) | §4.1–4.2：具体 prefix pool 分配/返还与协商应用 | 定向条款已读；不当作完整事务资格报告 |
| P4 Lee/Park/Kejriwal/Matsushita/Ousterhout，Implementing Linearizability at Large Scale and Low Latency，SOSP 2015，DOI 10.1145/2815400.2815416。[作者全文](https://web.stanford.edu/~ouster/cgi-bin/papers/rifl.pdf) | RIFL：RPC 身份、效果与持久 completion 原子保存、重放、迁移/GC；§3 明确租约过期后结果可能有歧义 | §2–3、§7–10 定向细读；系统评价不等于 RDINP 的硬 deadline。RPC 元数据租约不等于资源预留租约 |
| P5 Haritsa/Ramamritham/Gupta，The PROMPT Real-Time Commit Protocol，TPDS 11(2):160–181，2000，DOI 10.1109/71.841752。[作者全文](https://www.cse.iitb.ac.in/~krithi/papers/prompt.pdf)，[机构元数据](https://repository.ias.ac.in/62910/) | 多节点实时数据库；§III–V：2PC 基础、受控 prepared 数据 lending、active abort/silent kill；master 在截止前强制 commit log，cohort 可稍后得知 | §II–VI、X 已读；有局部 lending 论证及模拟评价。作者稿 VOL XX 占位不当作出版版。不同截止事件，不可简单宣称 RDINP 更强 |
| P6 Davidson/Lee/Wolfe，Timed Atomic Commitment，IEEE TC 40(5):573–583，1991。[作者出版记录 p.28](https://www.cis.upenn.edu/~lee/vitagen-web-seas.pdf)，[相关作者稿入口](https://citeseerx.ist.psu.edu/document?doi=d3f19d0fa13845c86813c0f6287741e4fde7c159&repid=rep1&type=pdf) | 相关作者稿的一手检索页首显示 timed commitment 与 COMMIT/ABORT/EXCEPTION；PROMPT §X 回指 deadline、资源预留及通信界 | **全文未取得，作者稿与出版版的对应亦未闭合**，不能比较定理细节或断言其未覆盖联合域。1989 ICDCS 前身 A protocol for timed atomic commitment 不与1991期刊题名混用；DOI 未经可读出版页核验不作为固定标识 |
| P7 D'Argenio/Katoen/Ruys/Tretmans，Modeling and Verifying a Bounded Retransmission Protocol，CTIT 96-22，1996。[机构全文](https://www-i2.informatik.rwth-aachen.de/i2/pdfs/181.pdf)，[机构记录](https://research.utwente.nl/en/publications/modeling-and-verifying-a-bounded-retransmission-protocol/publications/) | 重传上限、ACK/timeout、I_OK/I_NOK/I_DK；最后 ACK 丢失的“don't know”已经是服务语义 | 14页全文可定位，细读开头/服务§2–3；后续证明节抓取失败，未独立复核全部 timed-automata 证明。不混称 TACAS 1997 的另一题名版本 |
| P8 A2A v1.0.1，固定 tag 对应 commit 3303592588e388e62e0f69f701af531d2f4e3991。[release](https://github.com/a2aproject/A2A/releases/tag/v1.0.1)，[固定规范](https://raw.githubusercontent.com/a2aproject/A2A/3303592588e388e62e0f69f701af531d2f4e3991/docs/specification.md) | §3.3.1：send MAY 按 messageId 幂等，get 自然幂等，cancel 幂等；任务查询/取消及安全机制 | 已核查上述条款与状态相关段。不是资源提交理论论文；应用层可添加同等保证。Agent Card 签名不自动等于效果回执签名 |
| P9 Qing Ye/Jing Tan，Agent Contracts: A Formal Framework for Resource-Bounded Autonomous AI Systems (Full)，arXiv:2601.08815v3，2026-03-25。[版本全文](https://arxiv.org/html/2601.08815v3) | §4/6：资源/时间/lifecycle 与 delegation conservation；§7 明确单调用内部约束与跨调用监测的差异 | §4–8 已读；四项 ADK/LiteLLM 评价不是持久事务/硬时限证明。文中声明 COINE 2026 oral；不把框架的规范性守恒自动视作所有实现无超限证明 |
| P10 MAS-DecStream，arXiv:2608.12371v1，Lajili/Brahmi。[版本全文](https://arxiv.org/html/2608.12371v1)，[元数据](https://arxiv.org/abs/2608.12371) | §III–V：多轮 CFP/proposal 和数值工具校验；任务分配/模拟评价，与持久单权威提交不等同 | 已读相关正文；元数据提交月份与 arXiv ID 月份不一致，优先权日期未解决，列为 PROVISIONAL。没有把未看到的持久性定理断言为绝不存在 |
| P11 A2CN，spec 文件名 v0.2.0，动态 main。[公开规范](https://raw.githubusercontent.com/A2CN-protocol/A2CN/main/spec/a2cn-spec-v0.2.0.md) | 定向读§7.3、8.3–8.6、9/9A：签名 act、轮次/重传、timeout grace、内容寻址协议证据；说明近期协议整合已有近邻 | **未固定 commit**：API rate limit；同 URL 抓取行数变化，不能当同版完整审查。未核查代码/测试自述；不据此排除/证明资源 strict-tail 性质或首创 |

P6 的相关作者材料 [Language Constructs for Distributed Real-Time Programming](https://repository.upenn.edu/bitstreams/981c54ce-fd85-434f-8f7e-f74ed639dc71/download) 在一手检索片段涉及资源保留区间，但全文下载未成功；只作补全文线索。Wong/Mitra 1996 “A nonblocking timed atomic commit protocol for distributed real-time database systems”，DOI 10.1016/0164-1212(95)00068-2，目前仅核验出版摘要，不能以摘要代替证明审查。

## 2. Claim-to-prior-art：按相同假设比较
“未覆盖”仅指已核查条款未建立该保证，不是整个研究领域的不存在证明。

| RDINP 候选 claim | 最邻近覆盖 | 同假设下已有方法是否足够？ | 实际可保留的差异 / 判断 |
|---|---|---|---|
| 有限轮协商 + timeout | P1/P7/P8/P11 | 是，机制本身已有 | 非原创；RDINP 的四次 serial exchange 不是多轮议价创新 |
| 单资源池无超售 | P2/P3；经典串行事务 | 正确 ASA/DB 事务足够 | 具体合同/证据映射，非新容量算法 |
| RPC 重试不重复效果、稳定结果 | P4 | 其核心目标已经解决；假设/GC保留期限须对齐 | 不声称更强 exactly-once；RDINP 保留策略和资源 lease 边界可细化 |
| timeout 不能推断未生效 | P4 §3、P7 服务 I_DK | 已有明确先例 | 本轮知识单调性形式化是本项目增量，不是新发现不确定性 |
| deadline + durable commit + reservation | P5/P6 | 已有直接研究；P6 等价性需全文核查 | 广泛“首次联合”不成立；精确 I/d/V/tail 组合仍待逐项差异判断 |
| q/r 双向损失与 K 请求数 | P7 最近，但流/服务不同 | 不能因符号不同认定新定理 | 本轮给受限模型 tight count；算法/跨模型优先权未建立 |
| latch 观察、winner durable、publication 分离 | 实时系统/事务事件已有；P5 的截止事件不同 | 通用时序方法可表达 | 候选价值是完整事件预算及可审计细化，尚无新的不可能性边界 |
| COMMITTED 知识不随确认失败撤销 | P4/P7 的持久/未知结果语义 | 可用经典知识/状态分离实现 | 正确且实用；不支持强独立知识论贡献 |
| 四阶段必要性 | 同等 durable reserve/commit 构造 | 两阶段满足核心投影；三阶段可加第二效果确认 | 仅冻结的额外阶段见证/双确认政策不同；不宣称核心安全严格优于简化方案 |
| agent resource/time contract | P9/P10/P11 | 框架/协商整合已有 | 应落在不可逆单权威效果、精确事件预算和证据，而非“agent首次签约” |
| I/H/d/V + lease + evidence 的统一交付 | P1–P9 可组合表达多数组件 | **新颖性 UNRESOLVED**，不能证明组合不存在 | 最可信是协议工件/系统方法贡献；需最近实时事务完整对照 |

## 3. 对上一轮判断的明确更新
上一份 PAPER-RESEARCH-GAP-REVIEW.md 原文保留不变。本轮补足 PROMPT 作者全文；找到 RFC 9222 Appendix A 的实际资源事务流程；RIFL §3 和 BRP 服务已经明确 ambiguous/unknown。因此“效果知识分离”与“资源事务闭环”作为独立原创主张进一步减弱。Timed Atomic Commitment 是必须补查的近邻，不能从下载失败推出文献空白。

## 4. 检索与引文完整性边界
公开检索族：GRASP ASA resource transaction；RIFL lease expired ambiguity；PROMPT/TAC real-time commit reservation；BRP bounded retransmission；A2A idempotency；recent agent contract/negotiation。Scholar 定位没有取得可用记录，改查作者/机构/官方来源。未向外部文献库写入，未运行外部仓库。
全文定向阅读不等于所有引用闭合；P6/P7 的证明细节、P10 日期异常、P11 冻结版本仍为缺口。仅用可核验内容作结论，不给“首次、唯一、全面领先”判断。

