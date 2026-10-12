# 协议候选导航 v21：D7 四层回归与四阶段证明桥接

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)、
[索引 v20](PROTOCOL-CONFORMANCE-INDEX-v20-20261007.md)及历史证据保持原样。

[固定本地入口](../rdinp-v3b0-d7-local-regression-candidate-v1/README.md)
实际依次运行原始身份 11、block 13、独立 Node 17、完整 evaluation 21；
每层 exit 0，无 failure/error/skip，外层 135.666677 s。
[完整运行证据](../rdinp-v3b0-d7-local-regression-candidate-v1/local-run-v1-20261008.json)
保留实际子进程全部 stdout/stderr Base64/SHA、exit、命令、cwd 和 journal。
188 个历史源码/报告 pins +3 个入口来源在全流程前后相同。
Node/evaluation journal 计数独立复算与固定 fixture 覆盖核对。
不合并四套计数，不重跑历史 513/22/executor10，也不把 unit 视为实验或科学样本。

入口控制 14 项 / 7.994 s，四阶段桥接检查 5 项 / 0.190 s，均 exit 0 / OK；
控制替身永远标 CONTROL_NOT_EVIDENCE，无法产生实际运行 valid=true。
开发失败及完整源快照保留；失败/skip/漂移/坏输出/缺 Node 停止，不自动重试或删证据。

[证明边界对照](../rdinp-v3b0-d7-local-regression-candidate-v1/PROOF-BRIDGE-v1-20261008.md)
和 [源绑定审计](../rdinp-v3b0-d7-local-regression-candidate-v1/proof-bridge-audit-v1-20261008.json)
明确区分 D7 单操作 80 ms RTO/720 ms deadline 与 V0.5 每阶段 50/480 ms 合成合同。
42 字段 D7 raw 和 11 字段 block source bindings 尚未要求 V0.5 phase identity/plan。
七字段 sourcePlanSha256 不能当作 V0.5 phase plan SHA；
单操作 semantic PASS 不能推出四阶段按时发布、资源效果或 atomic latch。

八项桥接义务覆盖来源、时间成本、真实响应/丢包流、latch、资源、lease、科学资格和多方。
算术 valid 不证明任何运行域前提，protocolProofComplete/fullProtocolQualified 仍 false。
下一步独立候选的已签名消息→四阶段计划→D7 raw 字节身份连接与负例。
生产 Schema/枚举、R2+L2/D11/其它 D1–D11 科学选择及远端分支不推进。
[批准记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍 false；
[V0.4 单方向勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)继续有效。
无远端、正式实验/部署、sudo/namespace；全目标 active，未宣称完成。
