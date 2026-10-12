# 第19天：Profile撤销与在途COMMIT无线对照实验

第19天已经完成四机制、36个条件、57,600个方法级运行的配对实验。正式实验复盘采用可检索的结果报告命名：

- `2026-09-09--profile-commit-race--r01--mechanism-comparison.md`

核心结论：`REVOKE_PENDING`不增加终止率，而是在保持零超卖的同时保全合法在途COMMIT。焦点条件下，完整RDINP的安全截止成功率为97.75%，无待决消融为52.00%；合法竞态安全保全率分别为100%和0%。

全部原始数据、配对统计、三张科学图、严格分析包和复现脚本位于：

- `6g-rdinp-v0.4-draft/experiments/day19/`
