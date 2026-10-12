# RDINP — 论文创新性终审

2026-10-09 · Owner D1=A / D2=A / D3=A · 独立研究，非协议修订。

## 1. 结论

**YELLOW：可继续论证 P1 协议工件 / 系统方法论文，尚无足以推荐 P2 的强理论原创。** 有界重传、持久幂等、未知结果、资源预留与实时提交不是 RDINP 首创。当前可以辨识的是把时间—租约—效果知识合同落实到具体事件、持久事务和可追溯工件的方法候选；其跨机制复用价值尚未验证。四阶段在核心投影 Π 下不是安全性必要条件。

独立数学审查发现一个实质性限制：额外 attempt 与回复生成重排使一般的 `N≥K ⇒ H=(K−1)R+C` 推论不成立。完整合法纸面轨迹见同目录 THEOREM-INDEPENDENT-REVIEW.md §1。不能以已验收 A 或52项历史测试掩盖；也不能把发现自身缺陷当成新基础理论。

TAC 1991 正文仍不可得。因此**“首个联合定时资源提交合同”不得宣称**；既不能因未取得全文推定前人缺失，也不能凭摘要断言它与 RDINP 完全等价。

## 2. 核查口径及来源深度

“取得全文”与“逐行检查全部证明”分开。以下是本轮沿已有来源的定向深查，不是穷尽全球文献。网页没有本地字节封存时不伪造哈希；PDF 哈希对应实际读入内存的字节，不冒充出版社最终版。没有下载盗版、登录私库或接触真实实验主机。

### S1 — Timed Atomic Commitment（1991）

Davidson、Lee、Wolfe，IEEE Transactions on Computers 40(5):573–583。作者履历确认题名及出版记录：[Lee 作者履历，PDF第28页](https://www.cis.upenn.edu/~lee/vitagen-web-seas.pdf)。许可转载入口及可见摘要：[UPenn/CiteSeer 转载入口](https://citeseerx.ist.psu.edu/document?doi=d3f19d0fa13845c86813c0f6287741e4fde7c159&repid=rep1&type=pdf)。

**深度：书目信息和摘要/转载前页，未取得论文全文。** 摘要涉及集中/分散的 timed atomic commitment、功能一致性及时间异常处理；不足以判定其故障模型、资源保留时限或持久提交事件。UPenn legacy `/cis_papers/384/`、转载PDF本轮访问失败，相关报告不能替代该文。1989 ICDCS 前驱与1991期刊文分开，不混用页码或定理。

### S2 — PROMPT

Haritsa、Ramamritham、Gupta，*The PROMPT Real-Time Commit Protocol*，TPDS 11(2):160–181（2000）。[作者全文](https://www.cse.iitb.ac.in/~krithi/papers/prompt.pdf)，[机构出版记录](https://repository.ias.ac.in/62910/)。

**深度：取得23页作者全文；定向检查模型、协议、评价与结论，本轮重读§IV–V。** master 在事务 deadline 前强制写 commit log；cohort 获知/记录可更晚，必须服从已提交决定。prepared 数据借用及优先级处理改善实时事务表现，故障恢复与原子性不被省略。其 deadline 事件不同于 RDINP 客户端发布与服务器 lease-tail，不能用不同事件名称制造优势。仿真 timeliness 不是 OS/fsync 硬界认证。PDF为作者预印版（含期刊占位符），不是认定的出版字节。

PDF：445318 bytes；SHA256 `8ea9d70e43bfa91ac6314b676c15c965a8f9df3771a88d91591ac580476d0075`。

### S3 — GRASP + ASA

[RFC 8990 §2.8、§2.10.4](https://www.rfc-editor.org/rfc/rfc8990.html)与[Informational RFC 9222 Appendix A](https://www.rfc-editor.org/rfc/rfc9222.html#appendix-A)。

**深度：正式规范可得；重读事务警告及ASA资源逻辑流程。** GRASP 有协商计时/轮数限制，但事务完整性属于 ASA 责任。ASA例子已有资源池、锁、预留与稳定存储要求；恢复/稳定存储实现和部分预留流程未完整给出。故 RDINP 是这些义务的具体合同/实现细化，不是首次提出资源事务。公平对手应为 ASA 加持久事务/幂等，而非裸 GRASP。不能把示例代码未完成等同于方法原则上做不到。

### S4 — RIFL

Lee、Park、Kejriwal、Matsushita、Ousterhout，*Implementing Linearizability at Large Scale and Low Latency*，SOSP 2015。[作者全文](https://web.stanford.edu/~ouster/cgi-bin/papers/rifl.pdf)。

**深度：全文可得；定向检查§2–4、lease、事务与恢复段。** 请求身份、效果与完成记录原子持久化、重试定位和GC已有完整设计；客户端lease与过期后的结果歧义也被讨论。其 RPC/记录 lease 不可直接等同于 RDINP 的 tentative 资源 lease，但也不能宣称 RIFL 不考虑租约、事务或恢复。RDINP 的永久记录是简化选择，不是比其更强的可扩展机制。

### S5 — Bounded Retransmission Protocol（BRP）

D'Argenio、Katoen、Ruys、Tretmans，*Modeling and Verifying a Bounded Retransmission Protocol*，CTIT 96-22（1996）。[作者/机构全文](https://www-i2.moves.rwth-aachen.de/i2/pdfs/181.pdf)，[机构书目](https://research.utwente.nl/en/publications/modeling-and-verifying-a-bounded-retransmission-protocol/publications/)。

**深度：取得14页正文；服务/协议以及§6.3–6.4、§7.3–7.4、§8定向核查；不是全部验证文件重现。** 已有有限重试、双向消息/确认损失和末次确认不确定的 don't-know 服务。定时正确性依赖明确的 timeout/同步约束；UPPAAL受限实例、SPIN全服务检查与协议bitstate结果强度不同。它不证明 RDINP 的K式，但足以否定“有限重试仍未知”本身原创。1997 TACAS 另一篇标题不能替换此报告。

PDF：822640 bytes；SHA256 `304cf7722328063c9276668133d84a1f9c89f0d274004d20b4b69a1cd4d064d4`。

### S6 — A2A

[固定commit的官方规范](https://raw.githubusercontent.com/a2aproject/A2A/3303592588e388e62e0f69f701af531d2f4e3991/docs/specification.md)，版本v1.0.1，commit `3303592588e388e62e0f69f701af531d2f4e3991`。

**深度：全文可得；任务、消息、幂等和取消条款定向核查。** SendMessage 的messageId幂等是可选行为；查询/取消语义不自动证明资源未生效。RDINP可提供专用效果合同，但A2A允许应用叠加事务，不是能力上不可能。Agent Card签名不是资源提交回执，二者不同用途。

### S7 — Agent Contracts

Ye、Tan，*Agent Contracts: A Formal Framework for Resource-Bounded Autonomous AI Systems*，[arXiv v3全文](https://arxiv.org/html/2601.08815v3)。

**深度：v3全文可得；资源合同、生命周期、约束、§7限制与§8评价定向核查。** 已覆盖资源/时间预算与合同执行思想；行动间监测不保证消除单次调用的预算超调。其评价不等同于持久提交前的严格租约时限证明。故“智能体资源合同”不可称首创；不同故障/资源模型下的 RDINP 细化仍可研究。按预印本评价，不凭自述认定外部认证。

### S8 — A2CN

[固定commit的官方草案全文](https://raw.githubusercontent.com/A2CN-protocol/A2CN/1ba8f0d4585d53f086195ab20798f1cf42367db5/spec/a2cn-spec-v0.2.0.md)，commit `1ba8f0d4585d53f086195ab20798f1cf42367db5`。

**深度：全文可得；§7.3.1、§8.3–8.6、§9.5/9A.1定向核查。** 已有签名行为、协商状态/序列、重试与证据包，并区分包完整性和行为认证；“可审计智能体协议”不独有。文件名v0.2.0、release/wire 0.3、record 0.4、evidence 0.5是不同标识；9A.1仍含旧版本叙述，解释须保留草案不一致性。未审计其实现或断言它没有未读到的性质；不把草案当成熟合格对照。

## 3. 同假设等价性检查

| 来源 | 原科学问题 / 系统和故障假设 | 保证及研究强度 / 与RDINP关系 |
|---|---|---|
| S1 TAC | 多参与提交与时间要求；精确故障/资源模型未取得正文核实 | 不能归纳其定理细节，也不能断言RDINP新增联合保证 |
| S2 PROMPT | 实时数据事务、master/cohorts、prepared竞争与恢复，不是单逻辑权威 | 原子提交和timeliness算法；评价支持不等于硬WCET。不能用不同deadline事件作优劣比较 |
| S3 GRASP/ASA | 自治网络目标/资源协商，安全基础设施；ASA承担资源事务 | 正式信令与设计义务，不是完整资源算法证明。补齐相同事务后可实现核心服务 |
| S4 RIFL | 可恢复RPC/事务、持久完成记录及客户端lease/GC | durable幂等与线性化机制已有；比RDINP的永久单库更一般。专用lease-tail不是新的exactly-once原则 |
| S5 BRP | sender/receiver分块传送、有限ARQ与定时/同步假设 | 有服务/协议形式验证且工具结果有界；不涉及SQLite资源，但覆盖unknown通信原则 |
| S6 A2A | 智能体任务交互/运输与应用分层 | 规范不是资源事务正确性定理；加成熟持久事务即可比较，不人为剥夺应用扩展能力 |
| S7 Agent Contracts | 受预算约束的agent行动/委派与监测 | 形式合同加实现评价；作用点不同，不能推导与strict durable commit等价或RDINP全面更强 |
| S8 A2CN | 协商行为/承诺与签名证据草案 | 规范层证据保证，未审计全实现；精确资源时限等价性不足，不能以草案缺口证明RDINP原创 |

最近工作分别覆盖不同层。将其在**同样的诚实单权威、存储与时限假设**下组合，是必须面对的强baseline；不是要求拿原分布式系统的全部规模复杂度与本地SQLite作耗时比赛。现有证据不能排除更简单B2/B3已满足核心保证。

## 4. 强制 Claim-to-Prior-Art Matrix

每行一个最终类别；分类是当前证据判断，不是优先权认证。S1–S8详见上文。

| RDINP拟议主张 | 最近工作与等价性判断 | RDINP真实增量 / 剩余证据 | 最终类别 |
|---|---|---|---|
| C01 首次定时提交/资源保留 | S1、S2已有强近邻 | 不允许“首次”说法 | KNOWN |
| C02 精确 I/H/d/V + lease-tail 联合式从未被覆盖 | S1全文缺失；S2事件不同 | 无法判定全相同假设的优先性 | UNRESOLVED |
| C03 持久幂等、一次效果、未知结果 | S4、S5基本覆盖其原则 | 专用key/receipt合同及实现 | KNOWN |
| C04 有限双向损失仍可能don't-know | S5已处理 | RDINP业务效果的解释 | KNOWN |
| C05 单资源池不超售及唯一权威决定 | 原子事务归纳，S3/S4相关机制 | 具体SQLite与签名证据贯通 | KNOWN |
| C06 核心安全/效果知识保证（另审四阶段必要性） | Π下B2可承载同核心，见评价报告 | 保证属已知；“四阶段必需”假设不成立；额外witness/确认属政策 | KNOWN |
| C07 智能体资源/时间/承诺合同 | S3、S6–S8已覆盖多种形式 | 明确失败与持久效果的应用专用细化 | ENGINEERING_INTEGRATION |
| C08 签名、hash封套与可审计证据 | S4、S8及通用内容寻址方法 | 事件/SQLite跨层关联与归档口径 | ENGINEERING_INTEGRATION |
| C09 K计数紧界意味着协议整体时间最优 | S5近邻；本轮反例限制H推论 | 只能证明受限计数；整体最优未成立 | UNRESOLVED |
| C10 组合安全/活性条件本身是新提交理论 | 已有事务/实时/ARQ；T_joint实例化有缺口 | 可作正确性支撑，不能据公式多宣称新理论 | ENGINEERING_INTEGRATION |
| C11 可复用的“义务→事件→持久效果→可审计证据”细化方法 | S3留下ASA义务，S4/S8已有强工程近邻 | **需跨B2/B3/B4展示可迁移、可定位的具体价值** | NEW_CANDIDATE |
| C12 保留已知效果、不因确认失败改UNKNOWN | S4/S5原则已覆盖 | 专用confirmation/knowledge分离与实现检查 | ENGINEERING_INTEGRATION |
| C13 已实现6G车路协同通信—计算联合优化 | 当前只有逻辑配额；无此优化证据 | 不能作为现有贡献，相关应用主张尚未建立 | UNRESOLVED |

没有发现可诚实宣称已确认原创的新核心 Safety 保证。C11是**待证伪的工件方法假设**，不是“没有检索到同名文章”导出的创新。与更简单实现组合成熟方法，本身可以构成工件论文，但必须有可复用、可独立复核的研究效用，而非只发布一套API。

## 5. 等价性和来源缺口如何影响止损

1. **TAC缺口不会阻止报告成熟原则已知，但阻止强联合首创宣言。** 下一次获取应是图书馆/作者合法全文渠道；不再重复无效URL请求，也不要求Owner为了全文许可启动B。
2. **B2/B3纸面反证已消除四阶段必需性包装。** 不要求逐字复制B4非法阶段限制来定义核心同功能，否则Π失去意义；但额外政策须单列，不能悄悄删除后仍声称完整等价。
3. **新H反例使旧条件式活性结论必须暂缓引用。** 数学正确性先于投稿叙述；见独立审查，严禁用真实主机实验替代修复量词。
4. **P1仍YELLOW而非RED**：有真实双端/持久效果/事件工件和已发现跨层边界问题；但尚未证明其方法比认真实现的ASA/RIFL风格基线更易复用或更能定位错误。若公平评价无此价值，则RED，退为硕士系统模块。

## 6. 审计执行与来源身份

读取前轮五份研究文档及其引用，重读冻结捕获源码与条件证明；公开文献定向访问、PDF内存抽取、固定公开commit核查、纸面推导。没有新协议测试、仿真、故障注入、基线实现或B活动。未改任何已验收文件。

本轮只读重算 `runs/20261008T122605Z-5d47e005/identity.json` 列出的27个source文件SHA256及长度：**27/27匹配**。这仅验证字节来源，不证明语义正确；run/archive身份沿既有验收记录，未重新封存旧归档。

同目录 THEOREM-INDEPENDENT-REVIEW.md §8记录sourceSnapshotId/runArtifactId/archiveId和HEAD=null。前轮结论为研究输入，本轮在明确指出的范围内修正其判断，未覆盖旧原文。研究选题与引用核查方法用于收窄主张、区分全文深度及证据缺口，不构成外部认证。
