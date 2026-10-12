# RDINP — Owner决定与审批门禁

2026-10-12交接转录；来源包括本会话Owner原指令及已保存的追加记录。
本文件保存会话中的批准事实，**不是新的Owner签名、批准、release或独立认证**。
历史候选的“推荐/待批”不自动升级；研究建议保持建议。

2026-10-12追加Owner授权：个人GitHub、rdinp-research-private、Private、main，
允许根初始化、安全审计后首次commit/创建/push及原始证据独立灾备。
不得猜用户名；无安全独立位置则只清单/方案。执行状态见[BACKUP_EXECUTION](BACKUP_EXECUTION.md)。
这仅替代下表旧备份待批项，不改变研究决定。

## 1. 决策命名空间

- `LEGACY:D1–D11`：2026-09-24 V3-B0/v0.5历史研究选择。不能凭最新论文D1=A宣称旧全部获批。
  来源：[final goal](../../outputs/rdinp-final-goal-v1-20260924.md)、[v30](../../outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md)。
- `SEMANTICS:G1–G6`：Owner“决策批准与A路线实现推进”批准的新候选语义，后落实C2。
- `PAPER:D1–D6`：论文终审路线与后续选择。D1–D3已批准；**D4–D6仍是建议选项**。
  来源：本会话Owner“论文创新性终审与理论贡献强化”原文及[终审决策包](../../outputs/rdinp-paper-final-audit-20261009/OWNER-NEXT-DECISION.md)。

## 2. 已批准且长期有效

| 决定 | Owner批准内容 | 现存来源 / 边界 |
|---|---|---|
| 研究范围/优先级 | 严格双边、单资源权威；A优先B后置；条件规范与运行域资格分开；多方/实验扩展冻结 | 本会话Owner范围指令；[A接受记录§1/§4](../../outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md) |
| G1 | A+R2/L2，RTO不立即退役旧attempt，合法cutoff内竞争唯一winner；接收/verify/latch/persist/publish分开 | [C2 CONTRACT C4–C5](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/CONTRACT.md)；不表示已批准D4新解释 |
| G2 | C：RESERVED稳定不续租；EXPIRED非权威problem；CONFIRMED/REJECTED历史稳定；HTTP错非拒绝证明 | CONTRACT C2 |
| G3 | B：版本化、精确定义、双端可复算、无环digest前像 | [SIGNING-AND-PREIMAGES](../../outputs/rdinp-a1-candidate-2-20261008/runs/20261008T122605Z-5d47e005/source/SIGNING-AND-PREIMAGES.md) |
| G4 | A：不承诺在线闭合UNKNOWN；允许离线恢复；已确认COMMITTED不能因再确认失败变未知 | CONTRACT C4、Proof K1 |
| G5a / G5b | A/A：SQLite唯一逻辑池；strict durable-before-lease-expiry；whole-tail/boot/cleanup/restart及条件预算；不可能时安全拒绝 | CONTRACT C3/C5；无真实物理控制或硬界资格 |
| G6 | A+服务端阶段守卫；单HTTP/JSON/ES256、静态非生产信任、内容寻址；合法历史重放幂等 | CONTRACT C1/C2/C6；不是release批准 |
| C2修复 | 仅A-B01/A-B02、必要定向与原39+13同版回归，当时授权并已完成 | [C2修复包](../../outputs/rdinp-a1-candidate-2-20261008/OWNER-DECISION-PACKAGE.md)、[追加验收记录](../../outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md)；不是长期自动测试许可 |
| A接受 | 固定C2本地受限Implementation-Complete | 追加记录已生效；旧包PENDING保留原文 |
| PAPER:D1=A | P1工件/系统方法定位 | Owner终审原指令；不等于论文新颖性或发表批准 |
| PAPER:D2=A | 核心Π、公平B2/B3/B4；额外政策和成本单列 | [纸面评价](../../outputs/rdinp-paper-final-audit-20261009/PAPER-VIABILITY-ASSESSMENT.md)；无baseline运行许可 |
| PAPER:D3=A | 公开文献、独立数学、静态源码、纸面baseline | 同会话原指令；已完成终审并要求停在决策点 |
| 本轮迁移/备份 | 新交接/AGENTS、文件审计、提交准备；确认远端/范围后才创建或推送 | 2026-10-12本会话最新Owner指令；不恢复研究、不自动作版本管理重大决定 |

来源说明：旧overnight `DECISION-REGISTER.md`记载的是**批准前**候选，不可独立用其DRAFT状态否定后续Owner指令；C2规范记载实施语义，验收补充记载接受事实。本转录不伪造历史邮件/签名时间。

## 3. 当前PENDING：D4为首要研究门禁

发现与选项精确来源：[THEOREM-INDEPENDENT-REVIEW §1/§4](../../outputs/rdinp-paper-final-audit-20261009/THEOREM-INDEPENDENT-REVIEW.md)、[OWNER-NEXT-DECISION D4](../../outputs/rdinp-paper-final-audit-20261009/OWNER-NEXT-DECISION.md)。

| Decision | 选项A/B/C | 影响 / 现有推荐（不是批准） |
|---|---|---|
| D4 H重排告警/正式引用范围 | A：N=K受限证明域；B：(N−1)R+C重建保守界；C：新增回复顺序约束 | 推荐最小A；必须支持N>K则B。A也需Owner明确通用合同/验收范围处置。不能静默改源码、loss排序、H或G1 |
| D4关联：margin/失败发布 | 明确严格目标事件及余量归属；是否独立勘误/新候选/定向运行另批 | 不把零margin合法配置导致等号问题归作普通B前提失败，不重扣margin制造证明 |
| D5 P1一次最小评价 | A：D4后隔离B2/B3/B4+共同oracle；B：只读整理；C：退为硕士模块 | 推荐有退出标准的A；新实现/本地test仍需单独授权，无价值则C |
| D6 B/应用 | A：继续冻结；B：P1价值成立后指定域资格；C：新P3应用研究 | 推荐A；禁止借B修补数学/新颖性；已有冻结继续有效，选项并非新的许可 |
| 备份身份/远端门禁 | main/根初始化/审计后commit及Private仓库创建push已批准；个人账号认证尚缺 | gh不可用；新会话Owner明确确认API连接器账号WzH1learner不正确，停止远端操作；不使用ACP remote |
| 敏感原始证据如何备份 | 保持本机；或单独经审查的加密离线副本；或明确授权的审查后private备份 | 当前仅本机保留；未删除、未脱敏覆盖、未上传；完整灾备尚未闭合 |

## 4. 仍冻结的行动

已接受A字节、G1–G6、旧runs/archives/v30；正式Release；B、真实主机/服务器、故障注入/抓包；新协议实现、test、仿真；多方、在线恢复、物理资源扩展。没有任何后续heartbeat或“恢复上下文”可自动解除这些限制。
若Owner只确认GitHub备份，不得解释为D4/D5批准；将新的决定追加记录，不回写旧包。
本轮D4、D5明确维持WAITING_OWNER_DECISION；账号认证和灾备目标不是新的研究许可。
