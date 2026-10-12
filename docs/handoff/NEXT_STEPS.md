# RDINP — 恢复后的最短路径

2026-10-12；仅建议执行顺序，不是批准。先完成备份确认，再回到Owner研究门禁。

追加Owner备份授权已生效；以下原计划中的根初始化/main/Private名称不需重复审批。
现场状态见[BACKUP_EXECUTION](BACKUP_EXECUTION.md)。当前先解决CLI认证/个人账号确认和独立灾备位置，
不推进D4/D5，不恢复协议测试。

## 1. 本轮/新会话备份MUST-HAVE

`读交接 → 核对身份/缺失文件 → Owner确认仓库与文件范围 → 本地根Git初始化/精确暂存审计 → commit → Owner批准的Private远端创建/推送 → 验证恢复`

1. 读取NEW_SESSION_START、AGENTS、Owner决定。若只有Git clone，先报告raw证据缺失，不自作完整复现宣称。
2. 审查GITHUB_BACKUP_AUDIT、`private-audit/proposed-files.json`及findings；确认拟传目录、排除项、第三方权利与主机配置。清单是提案，不是已暂存。
3. **Owner确认** `owner/rdinp-research-private`（名称建议、Private）、根仓库初始化与main建议、准确范围；不复用ACP的origin/HEAD。没有确认就停止。
4. 只暂存确认的显式文件；对比路径/字节hash、无binary/raw/敏感意外进入，再提交。不得git add -A；不得force-push或改历史。备份commit不回填历史HEAD=null，不沿用旧archiveId。
5. 原始证据、不可变归档与排除资料需另行选择经审查的加密离线/私有灾备；本轮没有上传或复制。确认可恢复性后再称完整灾备。

本轮允许的审计脚本仅遍历/读文件/hash/输出交接审计，不运行原协议/test、模型枚举、仿真或任何远端命令。

## 2. 研究关键路径（与备份许可分离）

| 依赖 | 必须完成 / 为什么 | 门禁 |
|---|---|---|
| P0：D4 | 处理N>K生成重排H反例、失败发布margin归属；否则通用条件活性/可行域不能继续引用 | **Owner选择**A受限域/B重建H/C有序前提，正式语义/候选/新运行均需另批 |
| P1a：限定证明闭合 | 真正有效H、非循环guardability、C负载相关前提、Π模拟方向及I/d/V单计数 | 在D4范围确定后只读推导；触及已验收合同不得擅改 |
| P1b：P1方法价值判定 | 公平B2/B3/B4共同合同/oracle、政策残差、方法迁移及独立边界案例 | **D5需单独授权**隔离实现/本地验证；现仅纸面，无性能证据 |
| P1c：优先性/止损 | 合法取得TAC正文或保留精确缺口；方法无独立收益则RED退为硕士模块 | 不把未取全文当原创证明，不无限续审 |
| P2：B/应用/Release | 若未来明确论文需要指定域资格才定义最小主机/端点/clock/store/loss/统计条件 | 当前冻结；真实主机、正式实验、多方/物理控制绝不自动执行 |

P2是后置选项，不是本轮A或P1必须扩展。完整final goal仍含未取得的真实域证据/发布评审；Owner若最终重定义目标，应另追加正式决定，不能靠改状态标志完成。

## 3. 下一位代理应该做什么

首个动作是只读恢复状态和确认上传范围，不是重跑52项或实现H修复。Owner只批准备份时，只推进备份；Owner明确D4/D5后才按所批范围推进。保持已验收字节、所有失败、source/run/archive区分与UNKNOWN知识边界。

依据：[OWNER_DECISIONS](OWNER_DECISIONS.md)、[最新Owner研究包](../../outputs/rdinp-paper-final-audit-20261009/OWNER-NEXT-DECISION.md)、[最终目标](../../outputs/rdinp-final-goal-v1-20260924.md)。
