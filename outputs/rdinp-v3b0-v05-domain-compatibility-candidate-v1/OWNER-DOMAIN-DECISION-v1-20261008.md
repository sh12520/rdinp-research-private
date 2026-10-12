# 待决：B0 资格登记与 V0.5 四阶段域的连接方式

2026-10-08；B1 来源桥接前置选择，**未批准、未冻结、未实施正向连接**。
适用 [完整目标](../rdinp-final-goal-v1-20260924.md)；[原批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)保持 false。

## 可复核依据

[固定来源审计](domain-audit-v1-20261008.json) 在两套独立实现中比较完整输出 bytes：B0 的 12 类/24 类型与 V0.5 四阶段类型没有直接匹配。
[本地实际测试](local-run-v2-20261008.json) 显示四阶段改名 raw 的结构身份可合法，实际两个 reducer 仍拒绝 family；这不是缺失证据，不可补个别名绕过。四阶段类型对只有两组，现 raw 未保存 INITIAL/REPLAY 身份。

## 推荐 A：为 V0.5 建立独立、版本化四阶段候选登记

保留 B0 inventory、registry、计划、raw、block、evaluation 与历史证据，不将其资格转给 V0.5。
另建 V0.5 候选 operation inventory / registry / plan / raw / block / evaluation 合同，显式承载 phaseId、negotiationId、phasePlanSha256，四阶段身份先分开；初步 operation class 名称只作候选，不冒充负责人已冻结的统计分组。
每条签名 request/response 与 phase 计划及 raw 的连接都需明确 requestWireSha256 与 requestJcsSha256 的字节域、response binding、唯一 attempt 和版本合同，再做 Python/Node 正负对照。

效果：能继续建立论文可实现的四阶段可追溯证据链；会新增资格主张域和候选接口代际，须独立评审。旧 B0 观测不能填充新计划分母或当作新阶段执行。
本选择不冻结 D7 的统计 M、独立样本单位、分层/多重比较，也不选择 D11 R2+L2、固定真实 D/Rmax 或其它参数。更不授权实验、部署或生产 Schema/枚举修改。

## B：继续并行，暂不桥接

继续保留 B0 的单操作资格候选链及 V0.5 的四阶段合成协议证据，两者各自验证；明确没有端到端统一资格。
效果：不引入新登记面，但不能完成“已签名四阶段→raw→evaluation”的正向来源桥接，也不能宣称 B0 资格支持 V0.5。

## 不推荐且不实施：改名/别名迁移

把 PROBE 替换为 INTENT、COMMIT 或扩充旧 enum 会改变旧 inventory 的主张对象，并可能把 initial/replay 混在同一独立单位；还需要生产兼容与正式迁移授权。现测试只验证这一输入被安全拒绝，不把拒绝解除视为修复。

## 请负责人决定

是否选择 **A：建立独立 V0.5 四阶段候选登记与来源合同，保留全部 B0 证据；不冻结统计参数、不迁移生产接口、不授权实验**？

作出该选择后，下个可验证工作包是固定来源 manifest + 新候选 closed raw 身份 Schema + 正向/错 phase/错 plan/不同 wire-JCS digest 负例。只允许本地有限 unit；先记录新增主张域选择，所有科学资格门禁仍 false。未收到明确选择前，该正向连接分支停止。
