# 协议候选：规范—检查—证明义务索引 v2

日期：2026-10-06。总目标仍为上级 `rdinp-final-goal-v1-20260924.md`。
本文件增量替代导航 v1，不修改其历史记录；不是统一冻结的发布规范或负责人决策。

| 要求 | 规范/合同入口 | 当前本地检查 | 尚未闭合 |
| --- | --- | --- | --- |
| 四阶段消息与操作接口 | `RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md`、`NEGOTIATION-WIRE-INTERFACE.md`、`negotiation.openapi.yaml`、`NEGOTIATION-OPERATION-ERROR-MATRIX.md` | Python 消息/配对/转录；固定消息 Schema 的独立 Node 检查 v1 | 获批统一版本、在线适配器、授权与互操作 |
| 双向重试与截止守卫 | Profile/phase-plan Schema；V0.4 双向主张勘误；完整协商证明义务 | Python 参考检查；`negotiation_semantics_node_v1.js` 的精确算术、声明 trace 及截止检查 | 逐操作/阶段/方向发送假设、真实 D/Rmax/C/V 硬界、发送时间桥 |
| 实际发送和请求/响应绑定 | `BIDIRECTIONAL-EXCHANGE-LOSS-BINDING-CANDIDATE-v1.md`、发送因果侧车 | egress/history 绑定；Node v3 按实际重复发送计算有限损失 | 捕获来源与完整性、未来硬界；有限观测不保证下一次运行 |
| 资源可行性、至多一次与租约 | `RESOURCE-LEDGER-CONTRACT.md`、`NEGOTIATION-STATE-MACHINE.md`、lease clock/scheduler 候选 | Python 账本、因果序 v2、原子读视图 v3；Node v2 容量/回执/事件检查 | 真实控制器效果、持久化时延、跨时钟租约、已失效 INTENT 重放选择 |
| 终态与不明提交 | terminal-trace Schema、状态机、COMMIT 恢复候选 | `complete_negotiation_evidence_v1.py`；Node v3 声明时序及选中消息绑定 | UNKNOWN/RECOVERY_REQUIRED 不能升级为已知拒绝；真实知识/效果一致性 |
| 自足证据与跨运行时复算 | 归档 v1 Schema；`LOCAL-EVIDENCE-CROSS-RUNTIME-CANDIDATE-v4-20261006.md` | Python 完整参考重放；Node v4 顺序要求 v1–v3 并验证全部归档消息的固定 Schema；319 项目录回归 | 全输入等价、密码学验签、可信授权、来源、真实时钟/资源效果和网络资格 |
| 签名、摘要与紧凑编码 | `security/README.md`、`security/digest_contract.js`、JWS/COSE/CBOR 候选 | 已有本地签名/编码向量；本轮 Schema 只检查签名形状 | 归档到安全实现的可审计绑定、信任根/轮换/撤销/来源策略，不能从占位签名推导可信 |
| D7 无损身份链 | `../rdinp-v3b0-d7-registry-v3-candidate/README.md`、registry/plan/evaluation 候选 Schema | 七字段身份链 Python/Node；历史 v7 报告 22 项通过，7 个摘要本轮复核 | 真实 builder/ledger/aggregator 集成、block 独立性、统计参数与负责人批准；v2/v3 均未冻结 |
| 同一意图多智能体范围 | 上级多方范围缺口记录；隔离 V0.6 固定 N/单权威候选 | V0.5 独立双边并发不等于多方共同终态 | 拓扑、参与方故障/租约、统一协议版本选择与证据 |

权威待决表 `../rdinp-v3b0-owner-decision-intake-v2-20260924.json` 仍为未批准、未冻结、
不允许正式跨主机运行，D1–D11 尚未填写选择。所有依赖这些选择、真实硬界或远端协调的分支停止。
总状态继续为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`；最终目标尚未完成。

本轮结果见 `local-evidence-cross-runtime-test-report-v4-20261006.json`。
下一步是审计现有本地签名与归档接口的绑定，不新增未经批准的信任政策、不修改生产枚举，
也不以更多合成测试替代最终决策、真实资格或全输入等价证明。
