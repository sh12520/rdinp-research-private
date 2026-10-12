# RDINP — 新会话入口

快照日期：2026-10-12（Asia/Shanghai）。本轮是迁移/备份，不是研究继续授权。

Owner已追加批准根Git初始化、main、审计后本地提交及个人Private仓库备份。
当前执行结果和后续阻塞以 [BACKUP_EXECUTION.md](BACKUP_EXECUTION.md) 为准，
不能再把下述历史审计的“待批准初始化”当作当前状态。

最新备份状态：GitHub CLI已通过浏览器认证为Owner明确指定的sh12520；
[GitHub仓库](https://github.com/sh12520/rdinp-research-private)已创建为Private并完成main推送。
原始证据独立灾备仍等待安全目标位置，不因GitHub成功标为完成。

## 先读（按顺序）

1. 根目录 [AGENTS.md](../../AGENTS.md)。
2. [PROJECT_STATE.md](PROJECT_STATE.md)：身份、阶段及目标差距。
3. [OWNER_DECISIONS.md](OWNER_DECISIONS.md)：已批准与待批，特别是D4。
4. [NEXT_STEPS.md](NEXT_STEPS.md)：备份确认优先、研究门禁。
5. 按需 [PROTOCOL_DESIGN.md](PROTOCOL_DESIGN.md)、[EVIDENCE_INDEX.md](EVIDENCE_INDEX.md)。
6. 提交前读 [GITHUB_BACKUP_AUDIT.md](GITHUB_BACKUP_AUDIT.md) 和本地
   `docs/handoff/private-audit/proposed-files.json`、`findings.json`。

## 不得丢失的状态

- 最终目标仍是 [final goal](../../outputs/rdinp-final-goal-v1-20260924.md)；
  其中2026-09-24“当前状态”是历史，不是今日审批状态。
- RDINP-A1-CANDIDATE-2 已受限本地A接受；Release=false、B=false、最终目标=false。
  [追加Owner记录](../../outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md)
  优先于旧包PENDING，但不覆盖旧文件。
- 最新研究结论YELLOW/P1候选。**D4尚未批准**：N>K、回复生成重排使原H普遍界失效；
  还有零margin失败发布等号缺口。样例N=K没有被该反例推翻，不等于通用合同无问题。
  详见 [最新决策包](../../outputs/rdinp-paper-final-audit-20261009/OWNER-NEXT-DECISION.md)。
- 冻结源码/协议/G1–G6、新协议测试/仿真/实验、B、多方和物理控制；不按旧heartbeat自动恢复。
- 根目录已获批并初始化独立main仓库；当前HEAD用 `git rev-parse HEAD` 现场读取，
  提交状态见BACKUP_EXECUTION。嵌套 `work/acp_repo` 是ACP第三方仓库，不能冒用。
- CLI账号sh12520已认证，GitHub Private/main备份已完成；不得使用连接器WzH1learner操作此仓库。
  后续恢复只核对已有远端/HEAD，不重复创建仓库。原始证据独立目标位置尚未指定。

## 新会话第一条工作指令（可直接粘贴）

> 请先只读上述交接文件，核对固定源码27文件的hash和Owner记录，报告恢复状态。
> 根Git/main及GitHub Private备份已经完成；先核对BACKUP_EXECUTION与当前git HEAD，
> 再核对sh12520/rdinp-research-private可见性及远端main，不重复创建、强推或重写历史。
> 若认证过期，仅通过CLI浏览器恢复sh12520，不用其他连接器账号；不得执行实现、测试或B。
> D4/D5仍WAITING_OWNER_DECISION；若只带Git克隆而没有本地原始证据，
> 明确报告无法重算的路径，不能重跑原实验补造历史。确认备份后再由我决定研究路线。

Git克隆不等于完整原始证据灾备：二进制DB/归档、第三方资料和敏感结果暂留本机。
旧报告含原机器绝对路径；跨机器恢复用此入口的相对链接和manifest，勿改原始报告。
