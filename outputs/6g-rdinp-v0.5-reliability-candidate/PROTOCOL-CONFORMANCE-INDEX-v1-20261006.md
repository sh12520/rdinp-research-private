# 当前协议候选：规范—检查—证明义务索引 v1

日期：2026-10-06。总目标见上级 `rdinp-final-goal-v1-20260924.md`。
本文件是可审阅的候选导航，不是已统一冻结的发布规范或 D1–D11 决策记录。
旧 README 中历史测试数保持原样，新结果以版本化报告为准。

| 要求/候选主张 | 规范与接口入口 | 当前可执行检查/证据 | 尚不能由本地通过证明的事项 |
| --- | --- | --- | --- |
| 四阶段消息、操作及可推进输出 | `RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md`、`NEGOTIATION-WIRE-INTERFACE.md`、`negotiation-message.schema.json`、`negotiation.openapi.yaml`、`NEGOTIATION-OPERATION-ERROR-MATRIX.md` | `negotiation_message.py` 及 Schema/pair/transcript 测试 | 一套获批生产版本、实际适配器互操作、信任根和授权主体 |
| 双向连续丢包尝试界与截止守卫 | `roundtrip-reliability-profile.schema.json`、`negotiation-phase-plan.schema.json`、流作用域勘误 | `roundtrip_reliability.py`、`negotiation_phase_plan.py`、Python/Node phase-plan 算术、`loss_stream_scope.py` | 逐操作/阶段/方向实际发送界、无复制/响应政策资格、真实 D/Rmax/C/V 硬界及全协商证明义务 |
| 请求/响应历史绑定与实际发送预算 | `BIDIRECTIONAL-EXCHANGE-LOSS-BINDING-CANDIDATE-v1.md`、发送 slot/因果侧车 | `request_loss_egress_binding.py`、`bidirectional_exchange_loss_binding.py`、trace/transcript/history 测试 | 真实捕获完整性、调用方历史和损失观察的来源、真实发送/生成响应的时间桥 |
| 资源可行性、至多一次及租约 | `RESOURCE-LEDGER-CONTRACT.md`、`NEGOTIATION-STATE-MACHINE.md`、lease clock/scheduler 候选 | `resource_ledger.py`、账本 v2 因果序及 v3 原子读快照测试 | 实际资源控制器效果、持久化硬界、租约跨时钟条件、在线清理和已失效 INTENT 重放选择 |
| 终态一致性与不明提交 | `negotiation-terminal-trace.schema.json`、状态机与 COMMIT 恢复候选 | `negotiation_terminal_trace.py`、`negotiation_trace_transcript.py`、`complete_negotiation_evidence_v1.py` | 不能把 UNKNOWN/RECOVERY_REQUIRED 升级为拒绝；真实跨端知识/效果一致性和在线恢复互操作 |
| 自足证据与跨运行时复算 | 归档 v1 Schema、`LOCAL-EVIDENCE-BUNDLE-CANDIDATE-v1-20261006.md`、跨运行时候选 v1 | Python 完整参考重放；Node 独立字节/身份/manifest 子集；明确接受差异哨兵 | Node 完整语义等价、来源认证、真实网络资格；自摘要不是可信证据 |
| D7 七字段无损链 | `../rdinp-v3b0-d7-registry-v3-candidate/README.md` 和 v3 三个候选 Schema | `d7_identity_chain_v3.py`、独立 Node 校验；原 v7 pins 本轮复核未变，22 项本地测试通过 | registry→真实 builder/ledger/aggregator 集成、block 独立性、统计 p/c/M/N、负责人批准；v2/v3 均不是获批冻结 |
| 两个或多个智能体目标范围 | 总规范的双边范围声明；`../rdinp-v05-multiparty-scope-gap-v1-20260925.md`；V0.6 固定 N/单权威 B 候选 | V0.5 并发独立双边账本；独立 V0.6 N-party 候选应按其自身范围复核 | 多个独立双边不等于同一意图多方共同终态；所选拓扑、参与方故障/租约及统一协议版本待负责人确认 |

最终交付还要求选择进入同一套规范、Schema、状态机、claim registry、计划与双端实现，
建立条件式可靠性/资源/一致性命题，然后在门禁真实满足并获协调后保留正式跨主机原始证据。
上述索引不以各候选的局部测试代替这些要求，也不把 V0.4 单方向 Day60 结果外推到双向连续丢包。

## 当前权威待决记录与停止分支

上级 `rdinp-v3b0-owner-decision-intake-v2-20260924.json` 在本轮仍为 `approved=false`，
D1–D11 的选择/统计参数/批准来源未填；不得根据候选样例值冻结参数。
所有依赖这些选择、真实 D/Rmax、远端端点或正式矩阵的分支保持停止。
V3-B0/V0.5/D7 总资格仍是 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

本轮具体进展及验证数记录于 `local-evidence-cross-runtime-test-report-v1-20261006.json`。
跨运行时子集的 `valid` 不与 Python 完整重放的 `valid` 等义；发布判断必须按
每项 scope/false gate 审阅，不得用总测试数宣称最终目标完成。

## 下一项可安全本地推进

以范围哨兵为起点补独立运行时的资源事件因果序和全局容量/回执不变量重放，
保留原子集版本和负例证据；随后再扩展 phase-plan/trace/丢包语义，
直至覆盖范围足够支撑跨实现 conformance，而不是只比摘要。
遇到 expired-INTENT、timing-contract、多方拓扑或 D1–D11 新语义选择仍提交负责人决定。
